#pragma once
#include <Arduino.h>
#include "../vario_config.h"

struct MavlinkData {
    bool armed;
    uint32_t last_heartbeat_ms;
    
    int32_t lat;
    int32_t lon;
    int32_t relative_alt_cm;
    uint32_t last_gps_ms;
    
    float groundspeed_m_s;
    uint32_t last_vfr_ms;
    
    uint16_t current_distance_cm;
    uint32_t last_distance_ms;
    
    float rate_dist;
    float rate_gps;
    float rate_vfr;
    float rate_hb;
    float rate_bytes;
};

extern MavlinkData mavData;

void mavlink_init();
void mavlink_update();
void mavlink_print_rates();
void mavlink_send_statustext(uint8_t severity, const char* text);
