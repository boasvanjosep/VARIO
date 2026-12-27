#pragma once
#include <Arduino.h>
#include "../vario_config.h"
#include "../mavlink/mavlink_receiver.h"
#include "../storage/sd_logger.h"

extern bool system_fault;

bool safety_check_can_spray(bool prescription_lookup_valid);
