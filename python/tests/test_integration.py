import pandas as pd

import simulate_sensor
import vario_process
from config import CONFIG
from prescription import nearest_point


def test_full_integration(tmp_path):
    sim_out = tmp_path / "sensor_samples.csv"
    pres_out = tmp_path / "prescription_map.csv"

    # 1. Generate simulated sensor data (4 classes * 25 windows * 10 samples = 1000)
    rows = []
    for i, name in enumerate(simulate_sensor.PROFILES):
        rows += simulate_sensor.make_class(name, class_index=i, n_windows=25, samples_per_window=10)

    pd.DataFrame(rows).to_csv(sim_out, index=False)
    assert sim_out.exists()

    # 2. Process into ESP32-compatible prescription map
    vario_process.process(str(sim_out), str(pres_out))

    assert pres_out.exists()
    df_pres = pd.read_csv(pres_out)

    assert len(df_pres) == 100

    # Integer density codes (for ESP32) and string names (for analytics)
    assert set(df_pres["density_class"].unique()) == {0, 1, 2, 3}
    valid_names = {"NONE", "SPARSE", "MEDIUM", "DENSE"}
    assert set(df_pres["density_name"].unique()) == valid_names

    # PWM values strictly follow CONFIG
    valid_pwms = {CONFIG.pwm_none, CONFIG.pwm_sparse, CONFIG.pwm_medium, CONFIG.pwm_dense}
    assert set(df_pres["duty_pwm"].unique()).issubset(valid_pwms)

    # VCS bounds and non-negative canopy height
    assert df_pres["vcs"].min() >= 0.0
    assert df_pres["vcs"].max() <= 1.0
    assert df_pres["canopy_height_cm"].min() >= 0.0

    # 3. GPS lookup validation (handles MAVLink lat/lon * 1e7)
    queries = [
        (-7.950000, "NONE", CONFIG.pwm_none),
        (-7.940000, "SPARSE", CONFIG.pwm_sparse),
        (-7.930000, "MEDIUM", CONFIG.pwm_medium),
        (-7.920000, "DENSE", CONFIG.pwm_dense),
    ]

    for lat, expected_class, expected_pwm in queries:
        found, dist = nearest_point(df_pres, lat, 112.610000)
        assert found.density_name == expected_class
        assert found.duty_pwm == expected_pwm
        assert dist < 5.0
