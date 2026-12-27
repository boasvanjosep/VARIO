import math
import numpy as np
import pytest

from config import CONFIG
from vcs import calculate_vcs, classify


def test_canopy_score_uses_height_and_coverage():
    mid_height = CONFIG.tall_canopy_height_cm * 0.5
    score = calculate_vcs(
        {'canopy_height_p90_cm': mid_height, 'canopy_coverage_pct': 50.0},
        CONFIG,
    )
    assert math.isclose(score, 0.50, abs_tol=1e-5)


def test_canopy_score_clips_and_rejects_nan():
    assert calculate_vcs({'canopy_height_p90_cm': -5.0, 'canopy_coverage_pct': -1.0}) == 0.0
    assert calculate_vcs({'canopy_height_p90_cm': 100.0, 'canopy_coverage_pct': 200.0}) == 1.0
    assert calculate_vcs({'canopy_height_p90_cm': np.nan, 'canopy_coverage_pct': 50.0}) == 0.0


@pytest.mark.parametrize('height,coverage,expected', [
    (0.0, 100.0, 'NONE'),
    (6.9, 50.0, 'NONE'),
    (7.0, 19.9, 'NONE'),
    (7.0, 20.0, 'SPARSE'),
    (24.9, 49.9, 'SPARSE'),
    (25.0, 20.0, 'MEDIUM'),
    (10.0, 50.0, 'MEDIUM'),
    (55.0, 69.9, 'MEDIUM'),
    (55.0, 70.0, 'DENSE'),
])
def test_height_and_coverage_classification(height, coverage, expected):
    result = classify(0.5, canopy_height_cm=height, canopy_coverage_pct=coverage)
    assert result.density_class == expected


@pytest.mark.parametrize('density,height,coverage,pwm', [
    ('NONE', 0.0, 0.0, CONFIG.pwm_none),
    ('SPARSE', 10.0, 30.0, CONFIG.pwm_sparse),
    ('MEDIUM', 30.0, 40.0, CONFIG.pwm_medium),
    ('DENSE', 60.0, 80.0, CONFIG.pwm_dense),
])
def test_pwm_mapping(density, height, coverage, pwm):
    result = classify(0.5, canopy_height_cm=height, canopy_coverage_pct=coverage)
    assert result.density_class == density
    assert result.duty_pwm == pwm
