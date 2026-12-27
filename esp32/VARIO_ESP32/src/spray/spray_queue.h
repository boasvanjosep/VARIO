#pragma once
#include <Arduino.h>
#include "../vario_config.h"

struct SprayDecision {
    uint8_t duty_pwm;
    uint32_t created_at_ms;
    uint32_t execute_at_ms;
    uint8_t density_class;
    bool prescription_valid;
};

extern SprayDecision sprayQueue[SPRAY_QUEUE_SIZE];
extern int queueHead;
extern int queueTail;
extern int queueCount;

void spray_queue_init();
void spray_queue_enqueue(uint8_t duty, uint32_t delay_ms, uint8_t density, bool p_valid);
bool spray_queue_has_ready();
SprayDecision spray_queue_peek();
void spray_queue_pop();
