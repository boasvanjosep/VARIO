#include <Arduino.h>
#include "vario_config.h"
#include "src/mavlink/mavlink_receiver.h"
#include "src/algorithm/vcs_engine.h"
#include "src/spray/spray_queue.h"
#include "src/spray/pump_controller.h"
#include "src/storage/sd_logger.h"
#include "src/safety/safety.h"

WindowSamples currentWindow;
int windowCount = 0;
uint32_t last_processed_dist_ms = 0;
uint32_t last_rate_print_ms = 0;

// Returns the surveyed bare-soil elevation for the current GPS cell.  Without
// it, relative_alt - LiDAR range is only surface elevation, not plant height.
static bool ground_surface_at_current_gps(float* ground_surface_rel_cm) {
    if (!mapLoaded) {
        if (currentMode == MODE_REALTIME) {
            *ground_surface_rel_cm = 0.0f;
            return false;
        }
        *ground_surface_rel_cm = 0.0f;
        return true;
    }
    float min_dist = 9999999.0f;
    int best_idx = -1;
    float lat_deg = mavData.lat / 10000000.0f;
    float lon_deg = mavData.lon / 10000000.0f;
    for (int i = 0; i < rxMapCount; i++) {
        float ref_lat = rxMap[i].lat / 10000000.0f;
        float ref_lon = rxMap[i].lon / 10000000.0f;
        float north = (lat_deg - ref_lat) * 111320.0f;
        float east = (lon_deg - ref_lon) * 111320.0f * cosf(ref_lat * PI / 180.0f);
        float d = sqrtf(north * north + east * east);
        if (d < min_dist) { min_dist = d; best_idx = i; }
    }
    if (best_idx < 0 || min_dist > MAX_LOOKUP_DISTANCE_M) {
        if (currentMode == MODE_REALTIME) {
            *ground_surface_rel_cm = 0.0f;
            return false;
        }
        *ground_surface_rel_cm = 0.0f;
        return true;
    }
    *ground_surface_rel_cm = rxMap[best_idx].ground_surface_rel_cm;
    return true;
}

// =============================================================================
// setup()
// =============================================================================
void setup() {
    Serial.begin(SERIAL_MONITOR_BAUD);
    delay(1000);

    Serial.println("========================================");
    Serial.println("  VARIO ESP32 — READY FOR BENCH TEST");
    Serial.println("========================================");

    // VERIFICATION REQUIRED (hardware):
    // - TELEM2 wiring Cube -> GPIO13/14/GND
    // - DISTANCE_SENSOR orientation=25 (ke bawah)
    // - GPS lock Cube M6N aktif
    // - SD Card FAT32 terpasang
    // - MOSFET gate, drain, source wiring benar
    // - Pompa, nozzle, selang tersambung

    mavlink_init();
    spray_queue_init();
    pump_init();
    sd_init();

    sd_read_mode();
    if (currentMode == MODE_REALTIME || currentMode == MODE_WALK_TEST) {
        sd_load_prescription(); // Opsional: muat kontur jika tersedia
    }

    if (!sdValid) {
        if (!DEMO_MODE) {
            system_fault = true;
            Serial.println("SYSTEM FAULT: SD Card Initialization Failed.");
        } else {
            Serial.println("[DEMO] SD Card not detected — Running in standalone benchmark/demo mode.");
        }
    }

    Serial.printf("System fault: %s\n", system_fault ? "YES" : "NO");
    Serial.printf("Mode Aktif: %s\n",
        currentMode == MODE_REALTIME  ? "REALTIME (Semprot Cerdas 25Hz)" :
        currentMode == MODE_MAPPING   ? "MAPPING (Survei Kanopi, Pompa OFF)" :
        currentMode == MODE_TEST_PUMP ? "TEST_PUMP (Uji Siklus 5s ON / 5s OFF)" :
        currentMode == MODE_WALK_TEST ? "WALK_TEST (Uji VCS Jalan Kaki 150cm)" : "UNKNOWN");
        
    if (sdValid) {
        if (currentMode == MODE_TEST_PUMP) {
            mavlink_send_statustext(6, "[VARIO] MODE: TEST POMPA (5s ON / 5s OFF)");
        } else if (currentMode == MODE_REALTIME) {
            mavlink_send_statustext(6, "[VARIO] MODE: REALTIME (Semprot Cerdas 25Hz)");
        } else if (currentMode == MODE_WALK_TEST) {
            mavlink_send_statustext(6, "[VARIO] MODE: WALK_TEST (VCS Jalan Kaki 150cm)");
        } else {
            mavlink_send_statustext(6, "[VARIO] MODE: MAPPING (Survei Kanopi, Pompa OFF)");
        }
    } else {
        mavlink_send_statustext(2, "[VARIO] ERROR: SD Card Mount Failed!");
    }
}

// =============================================================================
// Enqueue keputusan semprot setelah hitung delay kompensasi
// =============================================================================
static void enqueue_spray_decision(uint8_t duty, uint8_t density, bool p_valid) {
    float groundspeed = mavData.groundspeed_m_s;
    uint32_t delay_ms = FALLBACK_SPRAY_DELAY_MS;
    bool vfr_timeout = (millis() - mavData.last_vfr_ms > VFR_HUD_TIMEOUT_MS);

    if (currentMode == MODE_WALK_TEST) {
        // Saat jalan kaki, jika kecepatan GPS rendah/belum stabil (< 0.2 m/s),
        // gunakan kecepatan jalan santai default agar antrean semprot tidak di-skip.
        if (groundspeed < 0.20f) {
            groundspeed = WALK_TEST_DEFAULT_SPEED_M_S;
        }
    }

    if (vfr_timeout && currentMode != MODE_WALK_TEST) {
        Serial.printf("[SPRAY] WARNING — VFR_HUD TIMEOUT, pakai fallback delay=%dms\n", FALLBACK_SPRAY_DELAY_MS);
    } else if (groundspeed < MIN_GROUNDSPEED_M_S && currentMode != MODE_WALK_TEST) {
        Serial.printf("[SPRAY] SKIP — GROUNDSPEED TERLALU RENDAH (%.2f m/s < %.2f m/s)\n",
                      groundspeed, MIN_GROUNDSPEED_M_S);
        // Jangan enqueue jika terlalu lambat / hover (hanya berlaku di mode terbang REALTIME)
        return;
    } else {
        // Hitung delay berdasarkan kecepatan aktual
        // CALIBRATION REQUIRED: ukur SENSOR_TO_NOZZLE_DISTANCE_M di airframe nyata
        delay_ms = (uint32_t)((SENSOR_TO_NOZZLE_DISTANCE_M / groundspeed) * 1000.0f);
    }

    if (delay_ms < MIN_SPRAY_DELAY_MS) delay_ms = MIN_SPRAY_DELAY_MS;
    if (delay_ms > MAX_SPRAY_DELAY_MS) delay_ms = MAX_SPRAY_DELAY_MS;

    spray_queue_enqueue(duty, delay_ms, density, p_valid);
}

// =============================================================================
// send_scan_telemetry_to_gcs()
// Mengirimkan telemetri pemindaian ke Mission Planner:
// 1. Jarak & Ketinggian Sensor -> Severity 4 (Tampil KUNING di Mission Planner)
// 2. Keputusan DENSE/MEDIUM/SPARSE/NONE -> Severity 3 (Tampil MERAH & UPPERCASE di Mission Planner)
// =============================================================================
static void send_scan_telemetry_to_gcs(float canopy_h, uint16_t dist_cm, DensityClass density, uint8_t pwm, const char* mode_tag, bool celah_tanah) {
    char msg_dist[50];
    char msg_decision[50];

    // 1. Pesan Jarak Sensor -> SEVERITY 4 (Tampil KUNING di Mission Planner)
    snprintf(msg_dist, sizeof(msg_dist), "[%s] JARAK: %ucm | TINGGI: %.0fcm", mode_tag, dist_cm, canopy_h);
    mavlink_send_statustext(4, msg_dist); // 4 = MAV_SEVERITY_WARNING (Kuning)

    // 2. Pesan Keputusan Vegetasi (UPPERCASE) -> SEVERITY 3 (Tampil MERAH di Mission Planner)
    if (celah_tanah) {
        snprintf(msg_decision, sizeof(msg_decision), "[%s] KEPUTUSAN: NONE (CELAH TANAH) | PWM: 0", mode_tag);
    } else {
        const char* dName = densityName(density); // "NONE", "SPARSE", "MEDIUM", "DENSE" (selalu UPPERCASE)
        snprintf(msg_decision, sizeof(msg_decision), "[%s] KEPUTUSAN: %s | PWM: %u", mode_tag, dName, pwm);
    }
    mavlink_send_statustext(3, msg_decision); // 3 = MAV_SEVERITY_ERROR (Merah)

    // Log ke Serial Monitor
    Serial.printf("  [GCS-KUNING] %s\n", msg_dist);
    Serial.printf("  [GCS-MERAH]  %s\n", msg_decision);
}

// =============================================================================
// process_distance_sensor() — dipanggil setiap loop
// =============================================================================
void process_distance_sensor() {
    // Hanya proses jika ada sampel baru dari MAVLink / DEMO (25 Hz = tiap ~40 ms)
    if (mavData.last_distance_ms <= last_processed_dist_ms) return;
    last_processed_dist_ms = mavData.last_distance_ms;

    float ground_surface_rel_cm = 0.0f;
    bool ground_valid = ground_surface_at_current_gps(&ground_surface_rel_cm);
    
    // --- Ground Reference Adaptif untuk WALK_TEST (Dinamis < 200 cm) ---
    static float walk_ground_ref_cm = WALK_TEST_DEFAULT_HEIGHT_CM;
    static bool was_armed = false;
    static uint32_t below_ground_start_ms = 0;

    // 1. AUTO-TARE SAAT ARMING:
    // Saat transisi DISARMED -> ARMED, otomatis kalibrasi acuan tanah dari jarak awal sensor
    if (!was_armed && mavData.armed) {
        was_armed = true;
        if (mavData.current_distance_cm > 20 && mavData.current_distance_cm <= (uint16_t)WALK_TEST_MAX_VALID_RANGE_CM) {
            walk_ground_ref_cm = (float)mavData.current_distance_cm;
            Serial.printf("[WALK_TEST] AUTO-TARE! Acuan Dasar Tanah Dikalibrasi: %.1f cm\n", walk_ground_ref_cm);
            char msg[50];
            snprintf(msg, sizeof(msg), "[WALK] TARE Dasar: %.0f cm", walk_ground_ref_cm);
            mavlink_send_statustext(6, msg);
        }
    } else if (was_armed && !mavData.armed) {
        was_armed = false;
    }

    float surface_rel_cm;
    if (currentMode == MODE_WALK_TEST) {
        float raw_dist = (float)mavData.current_distance_cm;

        // Validasi batas jangkauan ToF VL53L0X (< 200 cm)
        if (raw_dist > 10.0f && raw_dist <= WALK_TEST_MAX_VALID_RANGE_CM) {
            // 2. DYNAMIC PEAK TRACKING:
            // Jika tangan sedikit terangkat atau tanah melandai lebih dalam,
            // acuan tanah langsung mengikuti titik terdalam (level tanah terbaru).
            if (raw_dist > walk_ground_ref_cm) {
                walk_ground_ref_cm = raw_dist;
            }

            // 3. ADAPTIVE LOWERING:
            // Jika tangan sengaja diturunkan permanen (> 4 detik konsisten rendah),
            // acuan tanah perlahan beradaptasi turun (soft decay).
            if (raw_dist < walk_ground_ref_cm - 15.0f) {
                if (below_ground_start_ms == 0) below_ground_start_ms = millis();
                else if (millis() - below_ground_start_ms > 4000) {
                    walk_ground_ref_cm -= 0.5f;
                }
            } else {
                below_ground_start_ms = 0;
            }

            // Tinggi kanopi = selisih antara acuan tanah dan jarak pantul objek
            surface_rel_cm = max(0.0f, walk_ground_ref_cm - raw_dist);
        } else {
            // Out-of-range (> 200 cm atau 0) diabaikan agar tidak menimbulkan semprotan palsu
            surface_rel_cm = 0.0f;
        }
    } else {
        // Mode Penerbangan: Acuan tinggi dari barometer FC
        surface_rel_cm = (float)mavData.relative_alt_cm - (float)mavData.current_distance_cm;
    }
    float current_canopy_h = ground_valid ? max(0.0f, surface_rel_cm - ground_surface_rel_cm) : 0.0f;

    // --- TRUE SLIDING WINDOW (FIFO) ---
    if (windowCount < WINDOW_SIZE) {
        // Pengisian awal buffer saat boot
        currentWindow.distance_cm[windowCount] = mavData.current_distance_cm;
        currentWindow.canopy_height_cm[windowCount] = current_canopy_h;
        windowCount++;
        if (windowCount < WINDOW_SIZE) return; // Tunggu 10 sampel pertama terisi (0.4 detik pada 25Hz)
    } else {
        // Geser buffer ke kiri (FIFO) setiap 1 titik baru masuk
        for (int i = 0; i < WINDOW_SIZE - 1; i++) {
            currentWindow.distance_cm[i] = currentWindow.distance_cm[i + 1];
            currentWindow.canopy_height_cm[i] = currentWindow.canopy_height_cm[i + 1];
        }
        currentWindow.distance_cm[WINDOW_SIZE - 1] = mavData.current_distance_cm;
        currentWindow.canopy_height_cm[WINDOW_SIZE - 1] = current_canopy_h;
    }

    // --- DETEKSI CELAH TANAH (3 Titik Berturut-turut < 7 cm) ---
    static int consecutive_ground_hits = 0;
    if (current_canopy_h < CANOPY_MIN_HEIGHT_CM) {
        consecutive_ground_hits++;
    } else {
        consecutive_ground_hits = 0;
    }

    // --- Hitung VCS ---
    WindowFeatures f   = extractFeatures(currentWindow);
    VCSResult      res;

    // Logika Celah Tanah: Jika terdeteksi minimal 3 titik tanah berturut-turut -> Pompa MATI TOTAL (PWM 0)
    if (consecutive_ground_hits >= CONSECUTIVE_GROUND_HITS_THRESHOLD) {
        res.vcs     = 0.0f;
        res.density = DENSITY_NONE;
        res.dutyPwm = PWM_NONE;
    } else {
        res = classifyVCS(calculateVCS(f), f.canopy_height_p90_cm, f.canopy_coverage_pct);
    }

    // Cetak log telemetri ke Serial Monitor
    Serial.printf("[25Hz] H=%.1fcm | P90=%.1fcm | VCS=%.3f -> %s (PWM %d) | GndHits=%d\n",
                  current_canopy_h, f.canopy_height_p90_cm,
                  res.vcs, densityName(res.density), res.dutyPwm, consecutive_ground_hits);

    // =========================================================================
    // MODE 1: MAPPING — selalu rekam ke CSV, pompa selalu OFF
    // =========================================================================
    if (DEMO_MODE || currentMode == MODE_MAPPING) {
        sd_log_scan(millis(), mavData.lat, mavData.lon, mavData.relative_alt_cm,
                    mavData.current_distance_cm, f.canopy_height_mean_cm,
                    f.distance_std_cm, f.gradient_variance_cm2, res.vcs, res.density);
                    
        static uint32_t last_map_status_ms = 0;
        if (millis() - last_map_status_ms >= 3000) { // Kirim status ke Mission Planner tiap 3 detik
            last_map_status_ms = millis();
            bool celah = (consecutive_ground_hits >= CONSECUTIVE_GROUND_HITS_THRESHOLD);
            send_scan_telemetry_to_gcs(f.canopy_height_mean_cm, mavData.current_distance_cm, res.density, 0, "MAPPING", celah);
        }
    }

    // =========================================================================
    // MODE 2 & 4: REALTIME / WALK_TEST — semprot adaptif real-time (mati di celah tanah)
    // =========================================================================
    if (DEMO_MODE || currentMode == MODE_REALTIME || currentMode == MODE_WALK_TEST) {
        uint8_t duty = res.dutyPwm;
        enqueue_spray_decision(duty, res.density, ground_valid);

        // Rekam data scan saat misi semprot
        sd_log_scan(millis(), mavData.lat, mavData.lon, mavData.relative_alt_cm,
                    mavData.current_distance_cm, f.canopy_height_mean_cm,
                    f.distance_std_cm, f.gradient_variance_cm2, res.vcs, res.density);

        static uint32_t last_rt_status_ms = 0;
        if (millis() - last_rt_status_ms >= 2500) { // Kirim status ke Mission Planner tiap 2.5 detik
            last_rt_status_ms = millis();
            bool celah = (consecutive_ground_hits >= CONSECUTIVE_GROUND_HITS_THRESHOLD);
            const char* tag = (currentMode == MODE_WALK_TEST) ? "WALK" : "REALTIME";
            send_scan_telemetry_to_gcs(f.canopy_height_p90_cm, mavData.current_distance_cm, res.density, duty, tag, celah);
        }
    }
}

// =============================================================================
// processSprayQueue() — dipanggil setiap loop, cek waktu eksekusi
// =============================================================================
void processSprayQueue() {
    if (!spray_queue_has_ready()) return;

    SprayDecision dec = spray_queue_peek();
    spray_queue_pop();

    // FINAL SAFETY CHECK — dilakukan tepat sebelum PWM ke pompa
    bool safe = DEMO_MODE ? true : safety_check_can_spray(dec.prescription_valid);
    uint8_t applied_duty = safe ? dec.duty_pwm : 0;

    pump_set_pwm(applied_duty);

    uint32_t actual_delay = millis() - dec.created_at_ms;
    uint32_t plan_delay   = dec.execute_at_ms - dec.created_at_ms;

    const char* source = DEMO_MODE ? "DEMO" :
                         (currentMode == MODE_REALTIME ? "REALTIME" :
                          currentMode == MODE_WALK_TEST ? "WALK_TEST" : "MAPPING");

    Serial.printf("  [EXEC] PWM=%d/255 | plan=%ums actual=%ums | safe=%s | source=%s\n",
                  applied_duty, plan_delay, actual_delay,
                  safe ? "YES" : "NO", source);

    // Kirim notifikasi ke GCS saat pompa aktual menyemprot atau diblokir safety
    if (!safe && dec.duty_pwm > 0) {
        static uint32_t last_block_ms = 0;
        if (millis() - last_block_ms >= 5000) {
            last_block_ms = millis();
            mavlink_send_statustext(3, "[SAFETY] Semprot DIBLOKIR! Cek GPS/HB");
        }
    }

    sd_log_spray(millis(), mavData.lat, mavData.lon, mavData.groundspeed_m_s,
                 plan_delay, actual_delay,
                 dec.duty_pwm, applied_duty, dec.density_class,
                 applied_duty > 0, source);
}

// =============================================================================
// demo_mode_update() — sinyal buatan untuk test tanpa hardware sensor
// =============================================================================
void demo_mode_update() {
    static uint32_t last_demo_ms = 0;
    if (millis() - last_demo_ms < 100) return; // 10 Hz
    last_demo_ms = millis();

    mavData.armed             = true;
    mavData.last_heartbeat_ms = millis();
    mavData.last_gps_ms       = millis();
    mavData.last_vfr_ms       = millis();
    mavData.groundspeed_m_s   = 2.5f;
    mavData.lat               = -62000000;  // -6.2 deg (Java)
    mavData.lon               = 106000000;  //  106 deg (Java)
    mavData.relative_alt_cm   = 200;        // 2 meter AGL

    static int demo_step = 0;
    demo_step = (demo_step + 1) % 400;

    // Deterministik: NONE -> SPARSE -> MEDIUM -> DENSE (masing-masing 10 detik)
    int   base_dist     = 190;
    float variance_amp  = 1.0f;
    if      (demo_step < 100) { base_dist = 190; variance_amp = 1.0f;  }  // NONE
    else if (demo_step < 200) { base_dist = 150; variance_amp = 4.0f;  }  // SPARSE
    else if (demo_step < 300) { base_dist = 120; variance_amp = 8.0f;  }  // MEDIUM
    else                      { base_dist =  80; variance_amp = 15.0f; }  // DENSE

    mavData.current_distance_cm = (uint16_t)(base_dist + sinf(demo_step) * variance_amp);
    mavData.last_distance_ms    = millis();
}

// =============================================================================
// handle_pump_test_mode() — Uji getaran pompa saat penerbangan (In-Flight Test)
// Siklus periodik: 5 detik NYALA (PWM 255) -> 5 detik MATI (PWM 0)
// Mengirim pesan real-time ke Mission Planner (GCS) pada setiap transisi fase.
// =============================================================================
void handle_pump_test_mode() {
    static uint32_t last_status_ms = 0;
    static uint32_t last_log_ms = 0;
    static uint32_t cycle_start_ms = 0;
    static uint32_t cycle_num = 0;
    static bool pump_phase_on = false;
    static bool in_flight_latched = false;
    static bool was_running = false;

    bool can_run = true;
#if PUMP_TEST_REQUIRE_ARMED
    // Drone dianggap aktif terbang jika:
    // 1. FC mengirim sinyal ARMED (mavData.armed == true)
    // ATAU
    // 2. Drone sudah di udara / hovering (relative_alt_cm > 30 cm)
    if (mavData.armed || (mavData.relative_alt_cm > 30)) {
        in_flight_latched = true;
    } else if (!mavData.armed && mavData.relative_alt_cm <= 20) {
        // Hanya matikan siklus jika drone benar-benar DISARMED dan sudah mendarat di tanah (alt <= 20cm)
        in_flight_latched = false;
    }

    can_run = in_flight_latched && !system_fault;
#else
    can_run = !system_fault;
#endif

    const uint32_t on_duration = PUMP_TEST_ON_DURATION_MS;
    const uint32_t off_duration = PUMP_TEST_OFF_DURATION_MS;
    const uint32_t total_cycle = on_duration + off_duration;

    if (can_run) {
        uint32_t now = millis();

        // Baru mulai aktif (misal baru di-ARM / take-off)
        if (!was_running) {
            was_running = true;
            cycle_start_ms = now;
            cycle_num = 1;
            pump_phase_on = true;
            pump_set_pwm(PUMP_TEST_PWM);

            char msg[50];
            snprintf(msg, sizeof(msg), "[TEST #1] POMPA ON (PWM %u) %us", PUMP_TEST_PWM, (unsigned)(on_duration / 1000));
            mavlink_send_statustext(6, msg);
            Serial.printf("[TEST POMPA] %s | Alt=%dcm\n", msg, mavData.relative_alt_cm);
        } else {
            uint32_t elapsed_cycle = now - cycle_start_ms;

            // Siklus selesai, mulai siklus berikutnya
            if (elapsed_cycle >= total_cycle) {
                cycle_start_ms = now;
                elapsed_cycle = 0;
                cycle_num++;
            }

            bool should_be_on = (elapsed_cycle < on_duration);

            // Deteksi pergantian fase ON <-> OFF
            if (should_be_on && !pump_phase_on) {
                pump_phase_on = true;
                pump_set_pwm(PUMP_TEST_PWM);

                char msg_dist[50];
                snprintf(msg_dist, sizeof(msg_dist), "[TEST] JARAK: %ucm | ALT: %dcm", mavData.current_distance_cm, mavData.relative_alt_cm);
                mavlink_send_statustext(4, msg_dist); // 4 = KUNING

                char msg_on[50];
                snprintf(msg_on, sizeof(msg_on), "[TEST #%u] POMPA ON (PWM %u) %us", (unsigned)cycle_num, PUMP_TEST_PWM, (unsigned)(on_duration / 1000));
                mavlink_send_statustext(3, msg_on); // 3 = MERAH
                Serial.printf("[TEST POMPA] %s | Alt=%dcm\n", msg_on, mavData.relative_alt_cm);
            } else if (!should_be_on && pump_phase_on) {
                pump_phase_on = false;
                pump_set_pwm(0);

                char msg_dist[50];
                snprintf(msg_dist, sizeof(msg_dist), "[TEST] JARAK: %ucm | ALT: %dcm", mavData.current_distance_cm, mavData.relative_alt_cm);
                mavlink_send_statustext(4, msg_dist); // 4 = KUNING

                char msg_off[50];
                snprintf(msg_off, sizeof(msg_off), "[TEST #%u] POMPA OFF (Jeda) %us", (unsigned)cycle_num, (unsigned)(off_duration / 1000));
                mavlink_send_statustext(3, msg_off); // 3 = MERAH
                Serial.printf("[TEST POMPA] %s | Alt=%dcm\n", msg_off, mavData.relative_alt_cm);
            }
        }

        uint8_t duty = pump_phase_on ? PUMP_TEST_PWM : 0;

        // Logging data telemetri penerbangan ke SD Card setiap 500 ms
        if (millis() - last_log_ms >= 500) {
            last_log_ms = millis();
            sd_log_spray(millis(), mavData.lat, mavData.lon, mavData.groundspeed_m_s,
                         0, 0, duty, duty,
                         duty > 0 ? 4 : 0, duty > 0,
                         pump_phase_on ? "TEST_5S_ON" : "TEST_5S_OFF");
        }
    } else {
        // Standby / Disarmed di darat
        if (was_running) {
            was_running = false;
            pump_phase_on = false;
            pump_set_pwm(0);
            mavlink_send_statustext(4, "[TEST] STOP: Drone Disarmed di Darat");
            Serial.println("[TEST POMPA] Stop — drone disarmed di darat.");
        } else {
            pump_set_pwm(0);
        }

        // Kirim pesan standby ke GCS setiap 3 detik
        if (millis() - last_status_ms >= 3000) {
            last_status_ms = millis();
            mavlink_send_statustext(4, "[TEST] STANDBY: Menunggu drone ARMED");
            Serial.printf("[TEST POMPA] Standby — Menunggu drone ARMED (Armed=%s)\n",
                          mavData.armed ? "YES" : "NO");
        }
    }
}

// =============================================================================
// loop()
// =============================================================================
void loop() {
    if (DEMO_MODE) {
        demo_mode_update();
    } else {
        mavlink_update();
    }

    if (currentMode == MODE_TEST_PUMP) {
        handle_pump_test_mode();
    } else {
        process_distance_sensor();
        processSprayQueue();
    }

    // Cetak statistik rate MAVLink setiap 5 detik (hanya mode nyata)
    if (!DEMO_MODE && millis() - last_rate_print_ms >= 5000) {
        last_rate_print_ms = millis();
        mavlink_print_rates();
    }
}
