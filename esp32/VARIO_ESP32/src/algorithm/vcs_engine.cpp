// =============================================================================
// vcs_engine.cpp
// Port of: python/vcs.py
//
// Score and class use physical canopy height and coverage.  Range variance is
// intentionally diagnostic-only: a flat dense canopy must not be rated NONE.
// =============================================================================

#include "vcs_engine.h"
#include <math.h>

// --- Internal helpers ---------------------------------------------------------

// NaN-safe clamp to [0, 1]. Mirrors python vcs.py :: _norm()
// If value is NaN or negative, returns 0.0. If > maximum, returns 1.0.
float vcsNorm(float value, float maximum) {
    if (isnan(value) || maximum <= 0.0f) return 0.0f;
    if (value <= 0.0f) return 0.0f;
    if (value >= maximum) return 1.0f;
    return value / maximum;
}

// --- VCS Calculation ----------------------------------------------------------

float calculateVCS(const WindowFeatures& f) {
    float height_n = vcsNorm(f.canopy_height_p90_cm, CANOPY_TALL_HEIGHT_CM);
    float coverage_n = vcsNorm(f.canopy_coverage_pct, 100.0f);
    float vcs = VCS_W_HEIGHT * height_n + VCS_W_COVERAGE * coverage_n;

    // Safety clamp: result must be in [0, 1]
    if (isnan(vcs)) return 0.0f;
    if (vcs < 0.0f) return 0.0f;
    if (vcs > 1.0f) return 1.0f;
    return vcs;
}

// --- Classification -----------------------------------------------------------

VCSResult classifyVCS(float vcs, float canopy_height_mean_cm, float coverage_pct) {
    VCSResult r;

    // NaN VCS -> forced NONE (mirrors python vcs.py line 26-27)
    if (isnan(vcs)) {
        r.vcs     = 0.0f;
        r.density = DENSITY_NONE;
        r.dutyPwm = PWM_NONE;
        return r;
    }

    r.vcs = vcs;

    // `canopy_height_mean_cm` is the P90 height supplied by the caller.
    // The score encodes coverage, therefore do not classify from noise alone.
    if (isnan(canopy_height_mean_cm) || isnan(coverage_pct)
            || canopy_height_mean_cm < CANOPY_MIN_HEIGHT_CM
            || coverage_pct < CANOPY_SPARSE_COVERAGE_PCT) {
        r.density = DENSITY_NONE;
        r.dutyPwm = PWM_NONE;
        return r;
    }

    if (canopy_height_mean_cm >= CANOPY_TALL_HEIGHT_CM
            && coverage_pct >= CANOPY_DENSE_COVERAGE_PCT) {
        r.density = DENSITY_DENSE;
        r.dutyPwm = PWM_DENSE;
    } else if (canopy_height_mean_cm >= CANOPY_MEDIUM_HEIGHT_CM
            || coverage_pct >= CANOPY_MEDIUM_COVERAGE_PCT) {
        r.density = DENSITY_MEDIUM;
        r.dutyPwm = PWM_MEDIUM;
    } else {
        r.density = DENSITY_SPARSE;
        r.dutyPwm = PWM_SPARSE;
    }

    return r;
}

VCSResult classifyVCS(float vcs, float canopy_height_mean_cm) {
    // Old diagnostic API cannot know coverage. It must never be used for spray.
    return classifyVCS(vcs, canopy_height_mean_cm, 0.0f);
}

// --- Combined Pipeline -------------------------------------------------------

VCSResult processWindow(const WindowSamples& w) {
    WindowFeatures f  = extractFeatures(w);
    float vcs         = calculateVCS(f);
    return classifyVCS(vcs, f.canopy_height_p90_cm, f.canopy_coverage_pct);
}

// --- Utility -----------------------------------------------------------------

const char* densityName(DensityClass d) {
    switch (d) {
        case DENSITY_NONE:   return "NONE";
        case DENSITY_SPARSE: return "SPARSE";
        case DENSITY_MEDIUM: return "MEDIUM";
        case DENSITY_DENSE:  return "DENSE";
        default:             return "UNKNOWN";
    }
}
