import math
import pandas as pd
import pytest

from config import CONFIG
from prescription import haversine_m, nearest_point


def test_haversine_distance():
    # Identical coordinates -> 0 m
    assert haversine_m(-7.95, 112.61, -7.95, 112.61) == 0.0

    # 1 degree of latitude is approx 111.32 km
    dist_lat = haversine_m(0.0, 0.0, 1.0, 0.0)
    assert math.isclose(dist_lat, 111195.0, rel_tol=0.01)

    # Small offset: 0.00001 deg is approx 1.1 m
    dist_small = haversine_m(-7.95000, 112.61000, -7.95001, 112.61000)
    assert math.isclose(dist_small, 1.1, rel_tol=0.1)


@pytest.fixture
def mock_prescription_df():
    data = [
        {'lat': -7.95, 'lon': 112.61, 'density_class': 'NONE', 'duty_pwm': CONFIG.pwm_none},
        {'lat': -7.94, 'lon': 112.61, 'density_class': 'SPARSE', 'duty_pwm': CONFIG.pwm_sparse},
        {'lat': -7.93, 'lon': 112.61, 'density_class': 'MEDIUM', 'duty_pwm': CONFIG.pwm_medium},
        {'lat': -7.92, 'lon': 112.61, 'density_class': 'DENSE', 'duty_pwm': CONFIG.pwm_dense},
    ]
    return pd.DataFrame(data)


@pytest.mark.parametrize(
    "query_lat,expected_density,expected_pwm",
    [
        (-7.95000, "NONE", CONFIG.pwm_none),
        (-7.94000, "SPARSE", CONFIG.pwm_sparse),
        (-7.93000, "MEDIUM", CONFIG.pwm_medium),
        (-7.92000, "DENSE", CONFIG.pwm_dense),
    ],
)
def test_prescription_lookup_exact(mock_prescription_df, query_lat, expected_density, expected_pwm):
    found, dist = nearest_point(mock_prescription_df, query_lat, 112.61)
    assert found.density_class == expected_density
    assert found.duty_pwm == expected_pwm
    assert dist == 0.0


def test_prescription_lookup_offset(mock_prescription_df):
    # Slightly offset from SPARSE
    found, dist = nearest_point(mock_prescription_df, -7.94001, 112.61000)
    assert found.density_class == 'SPARSE'
    assert found.duty_pwm == CONFIG.pwm_sparse
    assert 0.0 < dist < 2.0


def test_prescription_empty_dataframe():
    df = pd.DataFrame(columns=['lat', 'lon', 'density_class', 'duty_pwm'])
    with pytest.raises(ValueError):
        nearest_point(df, -7.95, 112.61)


def test_invalid_prescription_handling():
    # Duplicate coordinates: picks the first entry deterministically
    data = [
        {'lat': -7.95, 'lon': 112.61, 'density_class': 'NONE', 'duty_pwm': CONFIG.pwm_none},
        {'lat': -7.95, 'lon': 112.61, 'density_class': 'DENSE', 'duty_pwm': CONFIG.pwm_dense},
    ]
    df = pd.DataFrame(data)
    found, dist = nearest_point(df, -7.95, 112.61)
    assert found.density_class == 'NONE'
    assert dist == 0.0
