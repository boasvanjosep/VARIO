#pragma once
// =============================================================================
// vcs_engine.h
// Port of: python/vcs.py :: calculate_vcs() + classify()
//
// VCS (Variable Canopy Score) engine takes pre-computed WindowFeatures
// and produces a normalized score in [0.0, 1.0], then classifies it.
//
// This module is intentionally STATELESS. It does not know where canopy_height
// comes from (simulation, lidar+altitude, other sensors). That abstraction is
// the responsibility of CanopyHeightProvider (future M6).
// =============================================================================

#include <Arduino.h>
#include "feature_extractor.h"
#include "../vario_config.h"

// --- Types -------------------------------------------------------------------

enum DensityClass {
    DENSITY_NONE   = 0,
    DENSITY_SPARSE = 1,
    DENSITY_MEDIUM = 2,
    DENSITY_DENSE  = 3
};

struct VCSResult {
    float        vcs;          // Normalized score in [0.0, 1.0]
    DensityClass density;      // Classified density
    uint8_t      dutyPwm;      // PWM duty cycle output (0, 90, 170, 255)
};

// --- Functions ---------------------------------------------------------------

// Normalize a feature value against its maximum. Returns [0.0, 1.0].
// Mirrors python vcs.py :: _norm()
float vcsNorm(float value, float maximum);

// Calculate VCS score from extracted features.
// Mirrors python vcs.py :: calculate_vcs()
float calculateVCS(const WindowFeatures& f);

// Classify a VCS score and canopy height into a density class + PWM.
// Mirrors python vcs.py :: classify()
VCSResult classifyVCS(float vcs, float canopy_height_p90_cm, float canopy_coverage_pct);
// Compatibility wrapper for diagnostics only. Live code must pass coverage.
VCSResult classifyVCS(float vcs, float canopy_height_p90_cm);

// Combined: feature extraction -> VCS -> classification.
// This is the main entry point for the algorithm pipeline.
VCSResult processWindow(const WindowSamples& w);

// Utility
const char* densityName(DensityClass d);
