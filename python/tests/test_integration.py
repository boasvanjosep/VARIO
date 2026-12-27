import pytest
from pathlib import Path
import pandas as pd
import simulate_sensor
import vario_process
from prescription import nearest_point

def test_full_integration(tmp_path):
    sim_out = tmp_path / "sensor_samples.csv"
    pres_out = tmp_path / "prescription_map.csv"
    
    # 1. Generate Simulated Sensor Data
    rows = []
    for i, name in enumerate(simulate_sensor.PROFILES):
        # Generates 25 windows * 10 samples = 250 samples per class
        # Total = 4 * 250 = 1000 samples
        rows += simulate_sensor.make_class(name, class_index=i, n_windows=25, samples_per_window=10)
    
    pd.DataFrame(rows).to_csv(sim_out, index=False)
    assert sim_out.exists()
    
    # 2. Process into Prescription Map
    vario_process.process(str(sim_out), str(pres_out))
    
    assert pres_out.exists()
    df_pres = pd.read_csv(pres_out)
    
    # Assert semantics
    # We expect 25 windows per class = 100 total prescription points
    assert len(df_pres) == 100
    
    # All density classes should be valid
    valid_classes = {"NONE", "SPARSE", "MEDIUM", "DENSE"}
    assert set(df_pres["density_class"].unique()).issubset(valid_classes)
    # Since we explicitly generated all 4, we expect all 4 to be present
    assert set(df_pres["density_class"].unique()) == valid_classes
    
    # PWM values should be strictly from the allowed set
    valid_pwms = {0, 90, 170, 255}
    assert set(df_pres["duty_pwm"].unique()).issubset(valid_pwms)
    
    # VCS values must remain within [0, 1]
    assert df_pres["vcs"].min() >= 0.0
    assert df_pres["vcs"].max() <= 1.0
    
    # Check that Canopy Height is correctly populated and non-negative
    assert df_pres["canopy_height_cm"].min() >= 0.0
    
    # 3. GPS Lookup Validation
    queries = [
        (-7.950000, "NONE", 0),
        (-7.940000, "SPARSE", 90),
        (-7.930000, "MEDIUM", 170),
        (-7.920000, "DENSE", 255),
    ]
    
    for lat, expected_class, expected_pwm in queries:
        found, dist = nearest_point(df_pres, lat, 112.610000)
        assert found.density_name == expected_class
        assert found.duty_pwm == expected_pwm
        # Ensure the distance is very close to 0
        assert dist < 5.0
