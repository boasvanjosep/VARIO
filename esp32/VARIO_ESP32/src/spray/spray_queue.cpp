#include "spray_queue.h"

SprayDecision sprayQueue[SPRAY_QUEUE_SIZE];
int queueHead = 0;
int queueTail = 0;
int queueCount = 0;

void spray_queue_init() {
    queueHead = 0;
    queueTail = 0;
    queueCount = 0;
}

void spray_queue_enqueue(uint8_t duty, uint32_t delay_ms, uint8_t density, bool p_valid) {
    if (queueCount >= SPRAY_QUEUE_SIZE) {
        Serial.println("[SPRAY] WARNING — SPRAY QUEUE FULL decision dropped");
        return;
    }
    
    SprayDecision dec;
    dec.duty_pwm = duty;
    dec.created_at_ms = millis();
    dec.execute_at_ms = dec.created_at_ms + delay_ms;
    dec.density_class = density;
    dec.prescription_valid = p_valid;
    
    sprayQueue[queueTail] = dec;
    queueTail = (queueTail + 1) % SPRAY_QUEUE_SIZE;
    queueCount++;
}

bool spray_queue_has_ready() {
    if (queueCount == 0) return false;
    
    SprayDecision dec = sprayQueue[queueHead];
    return ((int32_t)(millis() - dec.execute_at_ms) >= 0);
}

SprayDecision spray_queue_peek() {
    return sprayQueue[queueHead];
}

void spray_queue_pop() {
    if (queueCount > 0) {
        queueHead = (queueHead + 1) % SPRAY_QUEUE_SIZE;
        queueCount--;
    }
}
