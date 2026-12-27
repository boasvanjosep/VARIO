#pragma once
#include <Arduino.h>
#include "../vario_config.h"

void pump_init();
void pump_set_pwm(uint8_t duty);
