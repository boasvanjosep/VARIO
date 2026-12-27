import math
from dataclasses import dataclass
from config import CONFIG, VarioConfig

@dataclass
class VCSResult:
    score: float
    density_class: str
    duty_pwm: int

def _norm(value, maximum):
    if value is None or math.isnan(value):
        return 0.0
    return max(0.0, min(1.0, value / maximum)) if maximum > 0 else 0.0

def calculate_vcs(features, config: VarioConfig = CONFIG):
    """Canopy score from physical height and canopy coverage.

    Distance/optical-flow variance is deliberately excluded: it measures sensor
    texture and vehicle movement, not how much crop is present below the nozzle.
    """
    height = features.get('canopy_height_p90_cm', features.get('canopy_height_mean_cm'))
    coverage = features.get('canopy_coverage_pct')
    if height is None or coverage is None or not math.isfinite(height) or not math.isfinite(coverage):
        return 0.0
    height_n = _norm(height, config.tall_canopy_height_cm)
    coverage_n = _norm(coverage, 100.0)
    return config.height_score_weight * height_n + config.coverage_score_weight * coverage_n

def classify(vcs, canopy_height_cm=None, canopy_coverage_pct=None, config: VarioConfig = CONFIG):
    """Classify using measured canopy height and coverage, with fail-safe NONE."""
    if (vcs is None or not math.isfinite(vcs) or canopy_height_cm is None
            or canopy_coverage_pct is None or not math.isfinite(canopy_height_cm)
            or not math.isfinite(canopy_coverage_pct)):
        return VCSResult(0.0, 'NONE', config.pwm_none)
    if canopy_height_cm < config.min_canopy_height_cm or canopy_coverage_pct < config.sparse_coverage_pct:
        return VCSResult(vcs, 'NONE', config.pwm_none)
    # Dense is intentionally an AND rule: tall isolated plants must not receive
    # a full-rate dose, nor may short ground clutter be marked DENSE.
    if (canopy_height_cm >= config.tall_canopy_height_cm
            and canopy_coverage_pct >= config.dense_coverage_pct):
        return VCSResult(vcs, 'DENSE', config.pwm_dense)
    if (canopy_height_cm >= config.medium_canopy_height_cm
            or canopy_coverage_pct >= config.medium_coverage_pct):
        return VCSResult(vcs, 'MEDIUM', config.pwm_medium)
    return VCSResult(vcs, 'SPARSE', config.pwm_sparse)
