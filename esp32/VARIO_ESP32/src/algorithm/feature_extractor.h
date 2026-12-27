#pragma once
// =============================================================================
// feature_extractor.h
// Port of: python/features.py :: extract_window_features()
//
// Takes a fixed-size window of raw sensor samples and computes statistical
// features used by the VCS engine.
//
// Python reference (float64/numpy):
//   distance_std_cm        = np.std(distance_cm)
//   gradient_variance_cm2  = np.var(np.diff(distance_cm))
//   flow_variance          = np.var(np.sqrt(flow_x**2 + flow_y**2))
//   canopy_height_mean_cm  = np.mean(canopy_height_cm)
//
// ESP32 implementation (float32):
//   Uses population std/var (divide by N, not N-1), matching numpy defaults.
//   Numerical tolerance vs Python: expected < 1e-4 due to float32 vs float64.
// =============================================================================

#include <Arduino.h>
#include "../vario_config.h"

struct WindowSamples {
    float distance_cm[WINDOW_SIZE];       // Raw Lidar distance, cm
    float canopy_height_cm[WINDOW_SIZE];  // Provided by CanopyHeightProvider (see M6)
};

struct WindowFeatures {
    float distance_std_cm;        // Population std deviation of distance
    float gradient_variance_cm2;  // Variance of first-order differences of distance
    float canopy_height_mean_cm;  // Mean canopy height in this window
    float canopy_height_p90_cm;   // Robust height used for dose classification
    float canopy_coverage_pct;    // LiDAR vegetation hits / valid samples * 100
    bool  valid;                  // True if window has enough data to be processed
};

// Extract all features from a completed window.
// Input:  WindowSamples with exactly WINDOW_SIZE entries
// Output: WindowFeatures
WindowFeatures extractFeatures(const WindowSamples& w);
