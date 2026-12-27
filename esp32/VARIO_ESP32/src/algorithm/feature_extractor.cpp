// =============================================================================
// feature_extractor.cpp
// Port of: python/features.py :: extract_window_features() + gradient_variance()
//
// All statistics use POPULATION formulas (divide by N), matching numpy defaults:
//   np.std()  divides by N
//   np.var()  divides by N
// =============================================================================

#include "feature_extractor.h"
#include <math.h>

// --- Internal helpers ---------------------------------------------------------

// Population mean of an array.
static float _mean(const float* arr, int n) {
    if (n <= 0) return 0.0f;
    float sum = 0.0f;
    for (int i = 0; i < n; i++) sum += arr[i];
    return sum / (float)n;
}

// Population variance: E[(X - mean(X))^2]  (divide by N)
// Equivalent to numpy np.var(arr)
static float _var(const float* arr, int n) {
    if (n <= 0) return 0.0f;
    float mu = _mean(arr, n);
    float acc = 0.0f;
    for (int i = 0; i < n; i++) {
        float d = arr[i] - mu;
        acc += d * d;
    }
    return acc / (float)n;
}

// Population std deviation: sqrt(var)
// Equivalent to numpy np.std(arr)
static float _std(const float* arr, int n) {
    return sqrtf(_var(arr, n));
}

// Gradient variance:  var(diff(arr))
// Python: np.var(np.diff(distances_cm))
// diff produces (n-1) values: diff[i] = arr[i+1] - arr[i]
// var of those (n-1) values uses population formula divide by (n-1)
static float _gradient_variance(const float* arr, int n) {
    if (n < 2) return 0.0f;
    int nd = n - 1;
    float diff[WINDOW_SIZE];  // WINDOW_SIZE - 1 diffs max
    for (int i = 0; i < nd; i++) {
        diff[i] = arr[i + 1] - arr[i];
    }
    return _var(diff, nd);
}

static float _p90(const float* arr, int n) {
    float copy[WINDOW_SIZE];
    for (int i = 0; i < n; i++) copy[i] = arr[i];
    for (int i = 0; i < n - 1; i++) {
        for (int j = i + 1; j < n; j++) {
            if (copy[j] < copy[i]) { float t = copy[i]; copy[i] = copy[j]; copy[j] = t; }
        }
    }
    // Linear interpolation, equivalent to numpy percentile(..., 90).
    float pos = 0.90f * (n - 1);
    int lo = (int)pos;
    int hi = lo + 1 < n ? lo + 1 : lo;
    return copy[lo] + (copy[hi] - copy[lo]) * (pos - lo);
}



// --- Public API ---------------------------------------------------------------

WindowFeatures extractFeatures(const WindowSamples& w) {
    WindowFeatures f;
    f.valid = true;  // Caller is responsible for ensuring the window is full

    f.distance_std_cm       = _std(w.distance_cm, WINDOW_SIZE);
    f.gradient_variance_cm2 = _gradient_variance(w.distance_cm, WINDOW_SIZE);
    f.canopy_height_mean_cm = _mean(w.canopy_height_cm, WINDOW_SIZE);
    f.canopy_height_p90_cm  = _p90(w.canopy_height_cm, WINDOW_SIZE);
    int canopy_hits = 0;
    for (int i = 0; i < WINDOW_SIZE; i++) {
        if (!isnan(w.canopy_height_cm[i]) && w.canopy_height_cm[i] >= CANOPY_MIN_HEIGHT_CM) canopy_hits++;
    }
    f.canopy_coverage_pct = 100.0f * canopy_hits / WINDOW_SIZE;

    return f;
}
