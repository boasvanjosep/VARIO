#ifndef VARIO_CONFIG_H
#define VARIO_CONFIG_H
// =============================================================================
// VARIO ESP32 Configuration
// =============================================================================

#define DEMO_MODE false

// --- Physical canopy classification (Padi / Rice Crop) ---
// Height is measured against a surveyed ground-surface map, while coverage is
// the percentage of valid LiDAR samples in one window that hit vegetation.
// CALIBRATION: Disesuaikan untuk padi (rumpun 15-25cm, celah tanah 10-15cm).
#define CANOPY_MIN_HEIGHT_CM       7.0f   // < 7 cm = tanah/lumpur celah tanam (pompa mati)
#define CANOPY_MEDIUM_HEIGHT_CM    25.0f  // 7 - 25 cm = padi vegetatif awal / bibit muda
#define CANOPY_TALL_HEIGHT_CM      55.0f  // > 55 cm = padi rimbun / generatif
#define CANOPY_SPARSE_COVERAGE_PCT 20.0f
#define CANOPY_MEDIUM_COVERAGE_PCT 50.0f
#define CANOPY_DENSE_COVERAGE_PCT  70.0f
#define VCS_W_HEIGHT               0.45f
#define VCS_W_COVERAGE             0.55f

// --- Deteksi Celah Tanah Antar-Tanaman ---
// Jumlah sampel < 7 cm berurutan untuk memastikan celah tanah nyata (bukan sela daun rumpun)
#define CONSECUTIVE_GROUND_HITS_THRESHOLD 3 // 3 titik berturut-turut (6 cm @ 0.5 m/s) -> Pompa MATI

// --- PWM Mapping (Pompa Taffware 12V 70 PSI, Dibatasi Maksimal 20 ml/detik) ---
#define PWM_NONE    0     // 0 ml/detik (Pompa Mati di celah tanah)
#define PWM_SPARSE  65    // ~8 ml/detik (Padi muda / bibit)
#define PWM_MEDIUM  85    // ~14 ml/detik (Padi anakan aktif)
#define PWM_DENSE   110   // ~20 ml/detik (Maksimal untuk padi rimbun)

// --- Sliding Window Size ---
#define WINDOW_SIZE 10
#define BENCHMARK_ITERATIONS 1000

// --- Hardware Pins ---
#define SERIAL_MONITOR_BAUD       115200
#define MAVLINK_BAUD              115200
#define MAVLINK_SERIAL_RX_PIN     16   // Cube GPS1 Pin 2 (TX) -> ESP32 GPIO16 (RX2)
#define MAVLINK_SERIAL_TX_PIN     17   // Cube GPS1 Pin 3 (RX) <- ESP32 GPIO17 (TX2)
#define PUMP_PWM_PIN              25   // Gate MOSFET

// --- SD Card SPI Pins ---
#define SD_CS_PIN                 5
#define SD_MOSI_PIN               23
#define SD_MISO_PIN               19
#define SD_SCK_PIN                18

// --- PWM Settings ---
#define PWM_FREQUENCY             1000
#define PWM_RESOLUTION            8

// --- Timeouts ---
#define MAVLINK_HEARTBEAT_TIMEOUT_MS  3000
#define MAVLINK_GPS_TIMEOUT_MS        2000
#define VFR_HUD_TIMEOUT_MS            1000

// --- MAVLink Filter ---
#define FILTER_DOWNWARD_ORIENTATION true
#define DOWNWARD_ORIENTATION 25

// --- Delay Compensation ---
// Jarak horizontal sensor LiDAR di depan stik nozzle semprot
#define SENSOR_TO_NOZZLE_DISTANCE_M   0.30f
#define MIN_GROUNDSPEED_M_S           0.30f  // Kecepatan minimum agar pompa aktif
#define FALLBACK_SPRAY_DELAY_MS       150
#define MIN_SPRAY_DELAY_MS            20
#define MAX_SPRAY_DELAY_MS            1000

// --- Spray Queue (32 slot untuk menampung delay 600ms pada rate 25 Hz) ---
#define SPRAY_QUEUE_SIZE 32

// --- Prescription Map (Referensi Tanah) ---
#define MAX_MAP_POINTS 2000
#define MAX_LOOKUP_DISTANCE_M 3.0f

// --- Mode Uji Pompa (TEST_PUMP) ---
#define PUMP_TEST_FORCE_ENABLE        false 
#define PUMP_TEST_REQUIRE_ARMED       true  // true: Hanya aktif saat drone ARMED di udara
#define PUMP_TEST_PWM                 110   // PWM saat siklus ON (~20 ml/detik)
#define PUMP_TEST_ON_DURATION_MS      5000  // Durasi pompa NYALA dalam ms (5 detik)
#define PUMP_TEST_OFF_DURATION_MS     5000  // Durasi pompa MATI dalam ms (5 detik)

// --- Mode Uji Walk Test (WALK_TEST Dinamis < 2 Meter) ---
#define WALK_TEST_FORCE_ENABLE        false  // true: Paksa mode WALK_TEST tanpa baca SD
#define WALK_TEST_DEFAULT_HEIGHT_CM   150.0f // Estimasi awal acuan tanah sebelum auto-tare (cm)
#define WALK_TEST_MAX_VALID_RANGE_CM  200.0f // Batas maksimum validasi ToF VL53L0X (< 2 meter)
#define WALK_TEST_BYPASS_GPS          true   // true: Bolehkan semprot saat tes indoor/outdoor tanpa kunci GPS
#define WALK_TEST_DEFAULT_SPEED_M_S   0.80f  // Kecepatan jalan santai fallback jika groundspeed GPS < 0.2 m/s

// --- 4 Mode Utama Sistem VARIO ---
// 1. REALTIME  : Drone terbang menyemprot real-time adaptif kanopi (pompa mati di celah tanah)
// 2. MAPPING   : Drone terbang survei kanopi padi tanpa menyemprot (pompa selalu OFF)
// 3. TEST_PUMP : Uji pompa in-flight / ground (siklus 5s ON PWM 110 / 5s OFF saat armed)
// 4. WALK_TEST : Uji semprot VCS jalan kaki dinamis < 2m (pompa adaptif saat armed, auto-tare tanah)
enum SystemMode {
    MODE_REALTIME,
    MODE_MAPPING,
    MODE_TEST_PUMP,
    MODE_WALK_TEST
};
#define MODE_SCAN MODE_MAPPING // Alias kompatibilitas

#endif // VARIO_CONFIG_H
