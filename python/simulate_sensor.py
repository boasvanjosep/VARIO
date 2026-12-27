import argparse
from pathlib import Path
import numpy as np
import pandas as pd

rng = np.random.default_rng(42)

# SIMULATION ASSUMPTION:
# The drone is assumed to fly at a constant simulated altitude of 200 cm (DRONE_ALTITUDE_CM).
# The VL53L0X LiDAR measures the vertical distance to the surface (distance_cm).
# Therefore, canopy_height_cm = DRONE_ALTITUDE_CM - distance_cm.
# This is a synthetic simulation constraint, not experimentally validated on hardware.

DRONE_ALTITUDE_CM = 200.0

# PROFILES: (mean_canopy_height, std_d, flow_std, canopy_coverage)
# Coverage is included so the simulator verifies the physical classifier rather
# than treating every window as a fully closed canopy.
PROFILES = {
    'NONE':   (0.0, 0.15, 1.0,  0.0),
    'SPARSE': (20.0, 2.5, 15.0, 0.3),
    'MEDIUM': (50.0, 5.0, 40.0, 0.6),
    'DENSE':  (100.0, 8.0, 80.0, 0.9),
}

def make_class(name, class_index, n_windows=25, samples_per_window=10):
    mean_height, std_d, flow_std, coverage = PROFILES[name]
    mean_d = DRONE_ALTITUDE_CM - mean_height
    rows = []
    # Base coordinate shifted by class_index to make them geographically distinct
    base_lat = -7.950000 + (class_index * 0.01)
    for w in range(n_windows):
        for s in range(samples_per_window):
            # Simulate the raw distance reading
            # Fixed hit count per window makes the expected class deterministic.
            is_canopy = s < int(round(coverage * samples_per_window))
            target_distance = mean_d if is_canopy else DRONE_ALTITUDE_CM
            sim_distance = max(1.0, target_distance + rng.normal(0, std_d))
            # Derive the canopy height based on the physical assumption
            sim_height = max(0.0, DRONE_ALTITUDE_CM - sim_distance)
            
            rows.append({
                'scenario': name,
                'timestamp_s': (w*samples_per_window+s)*0.02,
                'distance_cm': sim_distance,
                'flow_x': rng.normal(0, flow_std),
                'flow_y': rng.normal(0, flow_std),
                'flow_quality': int(np.clip(rng.normal(200 if name!='NONE' else 150, 20), 0, 255)),
                'canopy_height_cm': sim_height,
                # Surveyed bare-soil elevation in the local takeoff frame.
                'ground_surface_rel_cm': 0.0,
                'lat': base_lat + w * 0.00001,
                'lon': 112.610000 + w * 0.00001,
            })
    return rows

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--output', default='../data/simulated/sensor_samples.csv')
    args=ap.parse_args()
    rows=[]
    for i, name in enumerate(PROFILES):
        rows += make_class(name, class_index=i)
    out=Path(args.output); out.parent.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(rows).to_csv(out,index=False)
    print(f'Wrote {len(rows)} samples to {out}')

if __name__=='__main__': main()
