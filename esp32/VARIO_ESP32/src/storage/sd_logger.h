#pragma once
#include <Arduino.h>
#include "../vario_config.h"

struct MapPoint {
    int32_t lat;
    int32_t lon;
    uint8_t duty_pwm;
    uint8_t density_class;
    float canopy_h_cm;
    float vcs;
    float ground_surface_rel_cm; // surveyed bare-soil elevation in takeoff frame
};

extern MapPoint rxMap[MAX_MAP_POINTS];
extern int rxMapCount;
extern SystemMode currentMode;
extern bool sdValid;
extern bool mapLoaded;

void sd_init();
void sd_log_scan(uint32_t ts, int32_t lat, int32_t lon, int32_t alt, uint16_t dist, float canopy, float sigma, float grad_var, float vcs, uint8_t density);
void sd_log_spray(uint32_t ts, int32_t lat, int32_t lon, float speed, uint32_t delay, uint32_t actual_delay, uint8_t req, uint8_t applied, uint8_t density, bool sprayed, const char* source);
void sd_read_mode();
void sd_load_prescription();
