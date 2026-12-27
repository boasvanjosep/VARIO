#include "pump_controller.h"

void pump_init() {
    ledcAttach(PUMP_PWM_PIN, PWM_FREQUENCY, PWM_RESOLUTION);
    ledcWrite(PUMP_PWM_PIN, 0); // Default OFF
}

void pump_set_pwm(uint8_t duty) {
    ledcWrite(PUMP_PWM_PIN, duty);
}
