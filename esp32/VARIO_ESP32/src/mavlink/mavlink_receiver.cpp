#include "mavlink_receiver.h"
#include <HardwareSerial.h>

MavlinkData mavData;
HardwareSerial MavSerial(2);

// CRC accumulator
static void crc_accumulate(uint8_t data, uint16_t *crcAccum) {
    uint8_t tmp;
    tmp = data ^ (uint8_t)(*crcAccum & 0xff);
    tmp ^= (tmp << 4);
    *crcAccum = (*crcAccum >> 8) ^ (tmp << 8) ^ (tmp << 3) ^ (tmp >> 4);
}

static void crc_init(uint16_t *crcAccum) {
    *crcAccum = 0xFFFF;
}

enum ParseState {
    STATE_IDLE,
    STATE_LEN,
    STATE_INC_FLAGS,
    STATE_CMP_FLAGS,
    STATE_SEQ,
    STATE_SYS,
    STATE_COMP,
    STATE_MSGID1,
    STATE_MSGID2,
    STATE_MSGID3,
    STATE_PAYLOAD,
    STATE_CRC1,
    STATE_CRC2,
    STATE_SIGNATURE
};

static ParseState state = STATE_IDLE;
static uint8_t is_mavlink2 = 0;
static uint8_t msg_len = 0;
static uint32_t msg_id = 0;
static uint8_t payload[255];
static uint8_t payload_idx = 0;
static uint16_t crc_calc = 0;
static uint16_t crc_rec = 0;
static uint8_t sig_len = 0;
static uint8_t inc_flags = 0;
static uint8_t msg_sys = 0;
static uint8_t msg_comp = 0;

static uint32_t count_dist = 0;
static uint32_t count_gps = 0;
static uint32_t count_vfr = 0;
static uint32_t count_hb = 0;
static uint32_t count_bytes = 0;
static uint32_t last_rate_calc = 0;

void mavlink_send_msg_interval(uint32_t message_id, uint32_t interval_us) {
    // MAVLink 1/2 COMMAND_LONG (MAV_CMD_SET_MESSAGE_INTERVAL = 511)
    // payload: param1=message_id, param2=interval_us
    uint8_t buf[41];
    buf[0] = 0xFE; // MAVLink 1 header
    buf[1] = 33;   // payload len
    buf[2] = 0;    // seq
    buf[3] = 1;    // sysid
    buf[4] = 199;  // compid
    buf[5] = 76;   // msgid: COMMAND_LONG

    // payload (33 bytes)
    float p1 = (float)message_id;
    float p2 = (float)interval_us;
    float p3 = 0, p4 = 0, p5 = 0, p6 = 0, p7 = 0;
    uint16_t cmd = 511; // MAV_CMD_SET_MESSAGE_INTERVAL
    uint8_t target_sys = 1;
    uint8_t target_comp = 1;
    uint8_t conf = 0;

    memcpy(&buf[6], &p1, 4);
    memcpy(&buf[10], &p2, 4);
    memcpy(&buf[14], &p3, 4);
    memcpy(&buf[18], &p4, 4);
    memcpy(&buf[22], &p5, 4);
    memcpy(&buf[26], &p6, 4);
    memcpy(&buf[30], &p7, 4);
    memcpy(&buf[34], &cmd, 2);
    buf[36] = target_sys;
    buf[37] = target_comp;
    buf[38] = conf;

    uint16_t crc;
    crc_init(&crc);
    for (int i = 1; i <= 38; i++) {
        crc_accumulate(buf[i], &crc);
    }
    crc_accumulate(152, &crc); // CRC_EXTRA for COMMAND_LONG (#76) is 152

    buf[39] = (uint8_t)(crc & 0xFF);
    buf[40] = (uint8_t)(crc >> 8);

    MavSerial.write(buf, 41);
}

void mavlink_send_statustext(uint8_t severity, const char* text) {
    // MAVLink 1 STATUSTEXT (#253)
    // payload (51 bytes): severity(1) + text(50)
    uint8_t buf[59];
    buf[0] = 0xFE; // header
    buf[1] = 51;   // len
    buf[2] = 0;    // seq
    buf[3] = 1;    // sysid
    buf[4] = 199;  // compid
    buf[5] = 253;  // msgid: STATUSTEXT

    buf[6] = severity; // e.g. 6 = INFO
    memset(&buf[7], 0, 50);
    strncpy((char*)&buf[7], text, 50);

    uint16_t crc;
    crc_init(&crc);
    for (int i = 1; i <= 56; i++) {
        crc_accumulate(buf[i], &crc);
    }
    crc_accumulate(83, &crc); // CRC_EXTRA for STATUSTEXT (#253) is 83

    buf[57] = (uint8_t)(crc & 0xFF);
    buf[58] = (uint8_t)(crc >> 8);

    MavSerial.write(buf, 59);
}

void mavlink_send_request_data_stream(uint8_t stream_id, uint16_t rate_hz) {
    // MAVLink 1 REQUEST_DATA_STREAM (#66)
    // payload (6 bytes): req_message_rate(2) + target_system(1) + target_component(1) + req_stream_id(1) + start_stop(1)
    uint8_t buf[14];
    buf[0] = 0xFE; // header
    buf[1] = 6;    // len
    buf[2] = 0;    // seq
    buf[3] = 1;    // sysid
    buf[4] = 199;  // compid
    buf[5] = 66;   // msgid: REQUEST_DATA_STREAM

    buf[6] = (uint8_t)(rate_hz & 0xFF);
    buf[7] = (uint8_t)(rate_hz >> 8);
    buf[8] = 1;         // target_system
    buf[9] = 1;         // target_component
    buf[10] = stream_id;// e.g. 0 = MAV_DATA_STREAM_ALL, 11 = MAV_DATA_STREAM_EXTRA3
    buf[11] = 1;        // start_stop (1 = start)

    uint16_t crc;
    crc_init(&crc);
    for (int i = 1; i <= 11; i++) {
        crc_accumulate(buf[i], &crc);
    }
    crc_accumulate(148, &crc); // CRC_EXTRA for REQUEST_DATA_STREAM (#66) is 148

    buf[12] = (uint8_t)(crc & 0xFF);
    buf[13] = (uint8_t)(crc >> 8);

    MavSerial.write(buf, 14);
}

void mavlink_request_streams() {
    // 1. Classic ArduPilot Stream Request (Works on all firmware)
    mavlink_send_request_data_stream(0,  10); // MAV_DATA_STREAM_ALL @ 10Hz
    mavlink_send_request_data_stream(11, 25); // MAV_DATA_STREAM_EXTRA3 (Distance Sensor) @ 25Hz
    mavlink_send_request_data_stream(6,  10); // MAV_DATA_STREAM_POSITION @ 10Hz
    mavlink_send_request_data_stream(10, 10); // MAV_DATA_STREAM_EXTRA2 (VFR_HUD) @ 10Hz

    // 2. Modern Message Interval Request
    mavlink_send_msg_interval(132, 40000);  // DISTANCE_SENSOR @ 25Hz (40,000 µs / tiap 40ms)
    mavlink_send_msg_interval(33,  100000); // GLOBAL_POSITION_INT @ 10Hz
    mavlink_send_msg_interval(74,  100000); // VFR_HUD @ 10Hz
}

void mavlink_init() {
    MavSerial.begin(MAVLINK_BAUD, SERIAL_8N1, MAVLINK_SERIAL_RX_PIN, MAVLINK_SERIAL_TX_PIN);
    memset(&mavData, 0, sizeof(mavData));
}

static uint8_t get_crc_extra(uint32_t id) {
    switch (id) {
        case 0: return 50;   // HEARTBEAT
        case 33: return 104; // GLOBAL_POSITION_INT
        case 74: return 20;  // VFR_HUD
        case 132: return 85; // DISTANCE_SENSOR
        default: return 0;
    }
}

static void parse_message() {
    if (msg_id == 0) { // HEARTBEAT
        if (msg_len >= 5) {
            uint8_t type = (msg_len >= 5) ? payload[4] : 0;
            uint8_t autopilot = (msg_len >= 6) ? payload[5] : 0;
            uint8_t base_mode = (msg_len >= 7) ? payload[6] : 0;

            // FILTER: Hanya terima status ARMED dari Flight Controller (Cube Orange+ / ArduPilot).
            // Abaikan heartbeat dari Mission Planner / GCS (type == 6 MAV_TYPE_GCS) dan komponen lain
            // agar tidak menimpa status armed menjadi false saat hover/terbang!
            if (type != 6 && (msg_comp == 1 || autopilot == 3 || autopilot != 0)) {
                mavData.armed = (base_mode & 128) != 0; // MAV_MODE_FLAG_SAFETY_ARMED = 128
                mavData.last_heartbeat_ms = millis();
                count_hb++;
            }
        }
    } else if (msg_id == 33) { // GLOBAL_POSITION_INT
        if (msg_len >= 20) { // relative_alt ends at byte 20, trailing speed may be zero-trimmed
            int32_t lat = 0, lon = 0, relative_alt = 0;
            memcpy(&lat, &payload[4], 4);
            memcpy(&lon, &payload[8], 4);
            memcpy(&relative_alt, &payload[16], 4);
            mavData.lat = lat;
            mavData.lon = lon;
            mavData.relative_alt_cm = relative_alt / 10;
            mavData.last_gps_ms = millis();
            count_gps++;
        }
    } else if (msg_id == 74) { // VFR_HUD
        if (msg_len >= 8) { // groundspeed is at bytes 4..7
            float groundspeed = 0;
            memcpy(&groundspeed, &payload[4], 4);
            mavData.groundspeed_m_s = groundspeed;
            mavData.last_vfr_ms = millis();
            count_vfr++;
        }
    } else if (msg_id == 132) { // DISTANCE_SENSOR
        if (msg_len >= 10) { // current_distance is at bytes 8..9
            uint16_t current_distance = 0;
            uint8_t orientation = (msg_len >= 13) ? payload[12] : 25;
            memcpy(&current_distance, &payload[8], 2);
            if (!FILTER_DOWNWARD_ORIENTATION || orientation == DOWNWARD_ORIENTATION || orientation == 0) {
                mavData.current_distance_cm = current_distance;
                mavData.last_distance_ms = millis();
                count_dist++;
            }
        }
    }
}

void mavlink_update() {
    while (MavSerial.available()) {
        uint8_t c = MavSerial.read();
        count_bytes++;
        
        switch (state) {
            case STATE_IDLE:
                if (c == 0xFE) { is_mavlink2 = 0; state = STATE_LEN; }
                else if (c == 0xFD) { is_mavlink2 = 1; state = STATE_LEN; }
                break;
            case STATE_LEN:
                msg_len = c;
                crc_init(&crc_calc);
                crc_accumulate(c, &crc_calc);
                if (is_mavlink2) state = STATE_INC_FLAGS;
                else state = STATE_SEQ;
                break;
            case STATE_INC_FLAGS:
                inc_flags = c;
                crc_accumulate(c, &crc_calc);
                state = STATE_CMP_FLAGS;
                break;
            case STATE_CMP_FLAGS:
                crc_accumulate(c, &crc_calc);
                state = STATE_SEQ;
                break;
            case STATE_SEQ:
                crc_accumulate(c, &crc_calc);
                state = STATE_SYS;
                break;
            case STATE_SYS:
                msg_sys = c;
                crc_accumulate(c, &crc_calc);
                state = STATE_COMP;
                break;
            case STATE_COMP:
                msg_comp = c;
                crc_accumulate(c, &crc_calc);
                state = STATE_MSGID1;
                break;
            case STATE_MSGID1:
                msg_id = c;
                crc_accumulate(c, &crc_calc);
                if (is_mavlink2) state = STATE_MSGID2;
                else { payload_idx = 0; state = (msg_len > 0) ? STATE_PAYLOAD : STATE_CRC1; }
                break;
            case STATE_MSGID2:
                msg_id |= (uint32_t)c << 8;
                crc_accumulate(c, &crc_calc);
                state = STATE_MSGID3;
                break;
            case STATE_MSGID3:
                msg_id |= (uint32_t)c << 16;
                crc_accumulate(c, &crc_calc);
                payload_idx = 0;
                state = (msg_len > 0) ? STATE_PAYLOAD : STATE_CRC1;
                break;
            case STATE_PAYLOAD:
                payload[payload_idx++] = c;
                crc_accumulate(c, &crc_calc);
                if (payload_idx == msg_len) state = STATE_CRC1;
                break;
            case STATE_CRC1:
                crc_rec = c;
                state = STATE_CRC2;
                break;
            case STATE_CRC2: {
                crc_rec |= (uint16_t)c << 8;
                uint8_t extra = get_crc_extra(msg_id);
                crc_accumulate(extra, &crc_calc);
                
                if (crc_calc == crc_rec) {
                    parse_message();
                }
                
                if (is_mavlink2 && (inc_flags & 0x01)) {
                    sig_len = 13;
                    state = STATE_SIGNATURE;
                } else {
                    state = STATE_IDLE;
                }
                break;
            }
            case STATE_SIGNATURE:
                sig_len--;
                if (sig_len == 0) state = STATE_IDLE;
                break;
        }
    }
    
    uint32_t now = millis();
    static uint32_t last_req_ms = 0;
    if (now - last_req_ms >= 2000) { // Kirim request stream setiap 2 detik sampai data mengalir
        last_req_ms = now;
        if (mavData.rate_dist < 1.0f) {
            mavlink_request_streams();
        }
    }

    if (now - last_rate_calc >= 1000) {
        float dt = (now - last_rate_calc) / 1000.0f;
        mavData.rate_dist  = count_dist / dt;
        mavData.rate_gps   = count_gps / dt;
        mavData.rate_vfr   = count_vfr / dt;
        mavData.rate_hb    = count_hb / dt;
        mavData.rate_bytes = count_bytes / dt;
        count_dist = count_gps = count_vfr = count_hb = count_bytes = 0;
        last_rate_calc = now;
    }
}

void mavlink_print_rates() {
    Serial.println("----------------------------------------");
    Serial.println("[MAVLINK DIAGNOSTICS]");
    Serial.printf("  Hardware Pin RX: GPIO %d\n", MAVLINK_SERIAL_RX_PIN);
    Serial.printf("  Raw Data Masuk : %.0f bytes/detik\n", mavData.rate_bytes);
    Serial.printf("  LiDAR Distance : %.1f Hz\n", mavData.rate_dist);
    Serial.printf("  GPS Position   : %.1f Hz\n", mavData.rate_gps);
    Serial.printf("  Speed (VFR_HUD): %.1f Hz\n", mavData.rate_vfr);
    Serial.printf("  Heartbeat      : %.1f Hz\n", mavData.rate_hb);
    Serial.println("----------------------------------------");
}
