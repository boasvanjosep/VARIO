// =============================================================================
// benchmark.cpp
// Measures per-stage and total latency of the current VARIO algorithm pipeline
// (P90 canopy height + canopy coverage %) and verifies C++ matches Python CONFIG.
// Uses micros() for timing resolution.
// =============================================================================

#include "benchmark.h"
#include "../src/algorithm/feature_extractor.h"
#include "../src/algorithm/vcs_engine.h"
#include <math.h>
#include <stdlib.h>

// --- Comparison function for qsort -------------------------------------------
static int _cmpUint32(const void* a, const void* b) {
    uint32_t ua = *(const uint32_t*)a;
    uint32_t ub = *(const uint32_t*)b;
    if (ua < ub) return -1;
    if (ua > ub) return  1;
    return 0;
}

// --- Stats helper -------------------------------------------------------------
struct Stats {
    uint32_t minUs;
    uint32_t maxUs;
    uint32_t avgUs;
    uint32_t p95Us;
    uint32_t p99Us;
};

static Stats _computeStats(uint32_t* samples, int n) {
    qsort(samples, n, sizeof(uint32_t), _cmpUint32);
    uint64_t sum = 0;
    for (int i = 0; i < n; i++) sum += samples[i];
    Stats s;
    s.minUs = samples[0];
    s.maxUs = samples[n - 1];
    s.avgUs = (uint32_t)(sum / (uint64_t)n);
    s.p95Us = samples[(int)(n * 0.95f)];
    s.p99Us = samples[(int)(n * 0.99f)];
    return s;
}

static void _printStats(const char* label, const Stats& s) {
    Serial.printf("  %-18s  min=%4lu  max=%4lu  avg=%4lu  P95=%4lu  P99=%4lu  [us]\n",
                  label, (unsigned long)s.minUs, (unsigned long)s.maxUs,
                  (unsigned long)s.avgUs, (unsigned long)s.p95Us, (unsigned long)s.p99Us);
}

// --- Representative 10-sample window (SPARSE rice canopy: 3/10 hits >= 7cm) --
static const WindowSamples TEST_WINDOW_SPARSE = {
    // distance_cm (at 200 cm AGL)
    {185.0f, 182.0f, 180.0f, 198.0f, 199.0f,
     197.0f, 200.0f, 198.5f, 199.5f, 198.0f},
    // canopy_height_cm (3 hits >= 7 cm => 30% coverage)
    {15.0f, 18.0f, 20.0f, 2.0f, 1.0f,
     3.0f, 0.0f, 1.5f, 0.5f, 2.0f}
};

// --- Unit tests aligned with python/config.py & python/tests/test_vcs.py -----
static void _runUnitTests() {
    Serial.println("\n=== VARIO ALGORITHM UNIT TESTS (current P90 + coverage model) ===\n");
    int pass = 0, fail = 0;

    auto CHECK_F = [&](const char* name, float got, float expected, float tol) {
        bool ok = fabsf(got - expected) <= tol;
        Serial.printf("  [%s] %-36s  got=%.7f  expected=%.7f  diff=%.2e\n",
                      ok ? "PASS" : "FAIL", name, got, expected, fabsf(got - expected));
        ok ? pass++ : fail++;
    };
    auto CHECK_I = [&](const char* name, int got, int expected) {
        bool ok = (got == expected);
        Serial.printf("  [%s] %-36s  got=%d  expected=%d\n",
                      ok ? "PASS" : "FAIL", name, got, expected);
        ok ? pass++ : fail++;
    };

    // T1: vcsNorm bounds & NaN safety
    CHECK_F("T1a vcsNorm(5, 10)",   vcsNorm(5.0f, 10.0f),  0.5f, 1e-6f);
    CHECK_F("T1b vcsNorm(0, 10)",   vcsNorm(0.0f, 10.0f),  0.0f, 1e-6f);
    CHECK_F("T1c vcsNorm(10, 10)",  vcsNorm(10.0f, 10.0f), 1.0f, 1e-6f);
    CHECK_F("T1d vcsNorm(-5, 10)",  vcsNorm(-5.0f, 10.0f), 0.0f, 1e-6f);
    CHECK_F("T1e vcsNorm(15, 10)",  vcsNorm(15.0f, 10.0f), 1.0f, 1e-6f);
    CHECK_F("T1f vcsNorm(nan, 10)", vcsNorm(NAN, 10.0f),   0.0f, 1e-6f);

    // T2: VCS midpoint (P90 = 50% of CANOPY_TALL_HEIGHT_CM, coverage = 50%)
    WindowFeatures f_mid = {};
    f_mid.canopy_height_p90_cm = CANOPY_TALL_HEIGHT_CM * 0.5f;
    f_mid.canopy_coverage_pct  = 50.0f;
    f_mid.valid = true;
    CHECK_F("T2 VCS midpoint", calculateVCS(f_mid), 0.5f, 1e-5f);

    // T3: VCS clamping
    WindowFeatures f_low = {};
    f_low.canopy_height_p90_cm = -5.0f;
    f_low.canopy_coverage_pct  = -1.0f;
    CHECK_F("T3a VCS clamp low", calculateVCS(f_low), 0.0f, 1e-6f);

    WindowFeatures f_high = {};
    f_high.canopy_height_p90_cm = 100.0f;
    f_high.canopy_coverage_pct  = 200.0f;
    CHECK_F("T3b VCS clamp high", calculateVCS(f_high), 1.0f, 1e-6f);

    // T4: Classification boundaries (height & coverage rules)
    CHECK_I("T4a (0, 100%) -> NONE",       (int)classifyVCS(0.5f, 0.0f,  100.0f).density, (int)DENSITY_NONE);
    CHECK_I("T4b (6.9, 50%) -> NONE",      (int)classifyVCS(0.5f, 6.9f,   50.0f).density, (int)DENSITY_NONE);
    CHECK_I("T4c (7.0, 19.9%) -> NONE",    (int)classifyVCS(0.5f, 7.0f,   19.9f).density, (int)DENSITY_NONE);
    CHECK_I("T4d (7.0, 20.0%) -> SPARSE",  (int)classifyVCS(0.5f, 7.0f,   20.0f).density, (int)DENSITY_SPARSE);
    CHECK_I("T4e (24.9, 49.9%) -> SPARSE", (int)classifyVCS(0.5f, 24.9f,  49.9f).density, (int)DENSITY_SPARSE);
    CHECK_I("T4f (25.0, 20.0%) -> MEDIUM", (int)classifyVCS(0.5f, 25.0f,  20.0f).density, (int)DENSITY_MEDIUM);
    CHECK_I("T4g (10.0, 50.0%) -> MEDIUM", (int)classifyVCS(0.5f, 10.0f,  50.0f).density, (int)DENSITY_MEDIUM);
    CHECK_I("T4h (55.0, 69.9%) -> MEDIUM", (int)classifyVCS(0.5f, 55.0f,  69.9f).density, (int)DENSITY_MEDIUM);
    CHECK_I("T4i (55.0, 70.0%) -> DENSE",  (int)classifyVCS(0.5f, 55.0f,  70.0f).density, (int)DENSITY_DENSE);

    // T5: PWM mapping synced to rice-crop / Taffware pump calibration
    CHECK_I("T5a PWM NONE",   (int)classifyVCS(0.5f,  0.0f,  0.0f).dutyPwm, PWM_NONE);
    CHECK_I("T5b PWM SPARSE", (int)classifyVCS(0.5f, 10.0f, 30.0f).dutyPwm, PWM_SPARSE);
    CHECK_I("T5c PWM MEDIUM", (int)classifyVCS(0.5f, 30.0f, 40.0f).dutyPwm, PWM_MEDIUM);
    CHECK_I("T5d PWM DENSE",  (int)classifyVCS(0.5f, 60.0f, 80.0f).dutyPwm, PWM_DENSE);

    // T6: Safety check — 2-arg legacy overload forces NONE (0 coverage)
    CHECK_I("T6 2-arg legacy -> NONE", (int)classifyVCS(0.9f, 60.0f).density, (int)DENSITY_NONE);

    // T7: Full pipeline on TEST_WINDOW_SPARSE (P90 = 18.2 cm, coverage = 30%)
    WindowFeatures f7 = extractFeatures(TEST_WINDOW_SPARSE);
    CHECK_F("T7a coverage_pct",        f7.canopy_coverage_pct,   30.0f, 1e-4f);
    CHECK_F("T7b canopy_height_p90",   f7.canopy_height_p90_cm,  18.2f, 1e-3f);
    VCSResult r7 = processWindow(TEST_WINDOW_SPARSE);
    CHECK_I("T7c density (SPARSE)",    (int)r7.density, (int)DENSITY_SPARSE);
    CHECK_I("T7d PWM (SPARSE)",        (int)r7.dutyPwm, PWM_SPARSE);

    Serial.printf("\n  Result: %d PASS, %d FAIL\n", pass, fail);
}

// --- Timing Benchmark --------------------------------------------------------
static uint32_t _feat_us[BENCHMARK_ITERATIONS];
static uint32_t _vcs_us[BENCHMARK_ITERATIONS];
static uint32_t _cls_us[BENCHMARK_ITERATIONS];
static uint32_t _total_us[BENCHMARK_ITERATIONS];

static void _runTimingBenchmark() {
    Serial.printf("\n=== LATENCY BENCHMARK (%d iterations) ===\n\n", BENCHMARK_ITERATIONS);

    for (int i = 0; i < BENCHMARK_ITERATIONS; i++) {
        WindowSamples w = TEST_WINDOW_SPARSE;
        w.distance_cm[0] += (float)(i % 5) * 0.001f;

        uint32_t t0 = micros();
        WindowFeatures f = extractFeatures(w);
        uint32_t t1 = micros();
        float vcs = calculateVCS(f);
        uint32_t t2 = micros();
        VCSResult r = classifyVCS(vcs, f.canopy_height_p90_cm, f.canopy_coverage_pct);
        uint32_t t3 = micros();

        _feat_us[i]  = t1 - t0;
        _vcs_us[i]   = t2 - t1;
        _cls_us[i]   = t3 - t2;
        _total_us[i] = t3 - t0;

        (void)r;
    }

    Stats sf = _computeStats(_feat_us,  BENCHMARK_ITERATIONS);
    Stats sv = _computeStats(_vcs_us,   BENCHMARK_ITERATIONS);
    Stats sc = _computeStats(_cls_us,   BENCHMARK_ITERATIONS);
    Stats st = _computeStats(_total_us, BENCHMARK_ITERATIONS);

    _printStats("Feature Extraction", sf);
    _printStats("VCS Calculation",    sv);
    _printStats("Classification",     sc);
    Serial.println("  ----------------------------------------------------------");
    _printStats("TOTAL PIPELINE",     st);

    Serial.printf("\n  P99 total algorithm latency: %lu us (%.3f ms)\n",
                  (unsigned long)st.p99Us, st.p99Us / 1000.0f);
}

void runBenchmark() {
    _runUnitTests();
    _runTimingBenchmark();
}
