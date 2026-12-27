#include "safety.h"

bool system_fault = false;

bool safety_check_can_spray(bool prescription_lookup_valid) {
    if (system_fault) return false;
    if (!mavData.armed) return false;

    uint32_t now = millis();

    // Heartbeat fresh <= 3000 ms (Koneksi FC wajib aktif)
    if (now - mavData.last_heartbeat_ms > MAVLINK_HEARTBEAT_TIMEOUT_MS) return false;

    // Cek mode-specific requirements
    if (currentMode == MODE_WALK_TEST) {
        // Mode WALK_TEST: Tetap wajib status ARMED dari remote & Heartbeat FC.
#if !WALK_TEST_BYPASS_GPS
        // Jika bypass GPS dinonaktifkan, wajib GPS fresh dan lock valid
        if (now - mavData.last_gps_ms > MAVLINK_GPS_TIMEOUT_MS) return false;
        if (mavData.lat == 0 || mavData.lon == 0) return false;
#endif
        return true;
    } else if (currentMode == MODE_REALTIME) {
        // Ground-reference prescription must be valid in MODE_REALTIME
        if (!prescription_lookup_valid) return false;

        // GPS fresh <= 2000 ms
        if (now - mavData.last_gps_ms > MAVLINK_GPS_TIMEOUT_MS) return false;

        // GPS nilai valid (bukan 0,0)
        if (mavData.lat == 0 || mavData.lon == 0) return false;

        // Mode REALTIME: butuh VFR_HUD fresh (kecepatan gerak drone)
        if (now - mavData.last_vfr_ms > VFR_HUD_TIMEOUT_MS) return false;
    } else if (currentMode == MODE_TEST_PUMP) {
        // Mode TEST_PUMP: bypass sensor tanaman, hanya butuh status armed & heartbeat
        return true;
    } else {
        // MODE_MAPPING / MODE_SCAN: pompa selalu diblokir (OFF)
        return false;
    }

    return true;
}
