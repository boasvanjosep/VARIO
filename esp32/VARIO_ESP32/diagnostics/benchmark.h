#pragma once
// =============================================================================
// benchmark.h
// M1/M2: Measures actual execution latency of the VARIO algorithm pipeline
// on the ESP32 hardware.
//
// Outputs to Serial:
//   min, max, avg, P95, P99 for each stage and total pipeline.
// =============================================================================

#include <Arduino.h>
#include "../vario_config.h"

// Run the full benchmark suite and print results to Serial.
// Blocks for BENCHMARK_ITERATIONS loop iterations.
void runBenchmark();
