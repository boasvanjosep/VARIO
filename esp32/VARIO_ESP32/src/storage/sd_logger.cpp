#include "sd_logger.h"
#include <SPI.h>
#include <SD.h>

MapPoint rxMap[MAX_MAP_POINTS];
int rxMapCount = 0;
SystemMode currentMode = MODE_SCAN;
bool sdValid = false;
bool mapLoaded = false;

void sd_init() {
    SPI.begin(SD_SCK_PIN, SD_MISO_PIN, SD_MOSI_PIN, SD_CS_PIN);
    if (!SD.begin(SD_CS_PIN)) {
        Serial.println("Card Mount Failed");
        sdValid = false;
        return;
    }
    sdValid = true;
    Serial.println("SD Card initialized.");
}

void sd_read_mode() {
    if (WALK_TEST_FORCE_ENABLE) {
        currentMode = MODE_WALK_TEST;
        Serial.println("Mode: WALK_TEST (FORCED via vario_config.h)");
        return;
    }
    if (PUMP_TEST_FORCE_ENABLE) {
        currentMode = MODE_TEST_PUMP;
        Serial.println("Mode: TEST_PUMP (FORCED via vario_config.h)");
        return;
    }

    if (!sdValid) return;
    File file = SD.open("/mode.txt");
    if (!file) {
        Serial.println("Tidak ada /mode.txt, default ke mode MAPPING (Pompa OFF).");
        currentMode = MODE_MAPPING;
        return;
    }
    
    String modeStr = file.readStringUntil('\n');
    modeStr.trim();
    modeStr.toUpperCase();
    if (modeStr == "REALTIME") {
        currentMode = MODE_REALTIME;
        Serial.println("Mode: REALTIME (Semprot Cerdas Real-time 25Hz)");
    } else if (modeStr == "TEST" || modeStr == "TEST_PUMP" || modeStr == "VIBRATION") {
        currentMode = MODE_TEST_PUMP;
        Serial.println("Mode: TEST_PUMP (Uji Pompa 5s ON / 5s OFF)");
    } else if (modeStr == "WALK" || modeStr == "WALK_TEST" || modeStr == "BENCH" || modeStr == "HANDHELD") {
        currentMode = MODE_WALK_TEST;
        Serial.println("Mode: WALK_TEST (Uji VCS Jalan Kaki @ 150cm, Pompa Adaptif saat Armed)");
    } else { // MAPPING, SCAN, atau lainnya
        currentMode = MODE_MAPPING;
        Serial.println("Mode: MAPPING (Survei Kanopi Padi, Pompa OFF)");
    }
    file.close();
}

void sd_load_prescription() {
    if (!sdValid) return;
    mapLoaded = false;
    rxMapCount = 0;
    
    File file = SD.open("/prescription_map.csv");
    if (!file) {
        Serial.println("Failed to open /prescription_map.csv");
        return;
    }
    
    // Skip header
    if (file.available()) {
        file.readStringUntil('\n');
    }
    
    while (file.available() && rxMapCount < MAX_MAP_POINTS) {
        String line = file.readStringUntil('\n');
        line.trim();
        if (line.length() == 0) continue;
        
        // Format: lat,lon,duty_pwm,density_class,canopy_h_cm,vcs,ground_surface_rel_cm
        int comma1 = line.indexOf(',');
        int comma2 = line.indexOf(',', comma1 + 1);
        int comma3 = line.indexOf(',', comma2 + 1);
        int comma4 = line.indexOf(',', comma3 + 1);
        int comma5 = line.indexOf(',', comma4 + 1);
        int comma6 = line.indexOf(',', comma5 + 1);
        
        if (comma1 > 0 && comma2 > 0 && comma3 > 0 && comma4 > 0 && comma5 > 0 && comma6 > 0) {
            rxMap[rxMapCount].lat = line.substring(0, comma1).toInt();
            rxMap[rxMapCount].lon = line.substring(comma1 + 1, comma2).toInt();
            rxMap[rxMapCount].duty_pwm = line.substring(comma2 + 1, comma3).toInt();
            rxMap[rxMapCount].density_class = line.substring(comma3 + 1, comma4).toInt();
            rxMap[rxMapCount].canopy_h_cm = line.substring(comma4 + 1, comma5).toFloat();
            rxMap[rxMapCount].vcs = line.substring(comma5 + 1, comma6).toFloat();
            rxMap[rxMapCount].ground_surface_rel_cm = line.substring(comma6 + 1).toFloat();
            rxMapCount++;
        }
    }
    file.close();
    mapLoaded = (rxMapCount > 0);
    Serial.printf("Loaded %d prescription points.\n", rxMapCount);
}

void sd_log_scan(uint32_t ts, int32_t lat, int32_t lon, int32_t alt, uint16_t dist, float canopy, float sigma, float grad_var, float vcs, uint8_t density) {
    if (!sdValid) return;
    File file = SD.open("/scan_001.csv", FILE_APPEND);
    if (!file) return;
    
    if (file.size() == 0) {
        file.println("timestamp_ms,lat,lon,alt_cm,dist_cm,canopy_h_cm,sigma,grad_var,vcs,density_class");
    }
    
    file.printf("%u,%d,%d,%d,%u,%.2f,%.2f,%.2f,%.2f,%u\n",
        ts, lat, lon, alt, dist, canopy, sigma, grad_var, vcs, density);
    
    file.close();
}

void sd_log_spray(uint32_t ts, int32_t lat, int32_t lon, float speed, uint32_t delay, uint32_t actual_delay, uint8_t req, uint8_t applied, uint8_t density, bool sprayed, const char* source) {
    if (!sdValid) return;
    File file = SD.open("/spray_log.csv", FILE_APPEND);
    if (!file) return;
    
    if (file.size() == 0) {
        file.println("timestamp_ms,lat,lon,groundspeed_m_s,delay_ms,actual_delay_ms,duty_requested,duty_applied,density_class,sprayed,source");
    }
    
    file.printf("%u,%d,%d,%.2f,%u,%u,%u,%u,%u,%d,%s\n",
        ts, lat, lon, speed, delay, actual_delay, req, applied, density, sprayed ? 1 : 0, source);
    
    file.close();
}
