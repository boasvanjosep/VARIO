import numpy as np

def gradient_variance(distances_cm: np.ndarray) -> float:
    if len(distances_cm) < 2:
        return 0.0
    return float(np.var(np.diff(distances_cm)))

def extract_window_features(window) -> dict:
    distance = np.asarray(window['distance_cm'], dtype=float)
    flow_x = np.asarray(window['flow_x'], dtype=float)
    flow_y = np.asarray(window['flow_y'], dtype=float)
    flow_mag = np.sqrt(flow_x**2 + flow_y**2)
    canopy_h = np.asarray(window['canopy_height_cm'], dtype=float)
    # A LiDAR hit is vegetation only when its height is above the ground
    # reference.  Coverage is therefore a direct observable of canopy fill.
    valid_h = canopy_h[np.isfinite(canopy_h) & (canopy_h >= 0.0)]
    canopy_threshold_cm = 5.0
    canopy_coverage_pct = (float(np.mean(valid_h >= canopy_threshold_cm)) * 100.0
                           if len(valid_h) else 0.0)
    return {
        'distance_mean_cm': float(np.mean(distance)),
        'distance_std_cm': float(np.std(distance)),
        'gradient_variance_cm2': gradient_variance(distance),
        'flow_var_x': float(np.var(flow_x)),
        'flow_var_y': float(np.var(flow_y)),
        'flow_variance': float(np.var(flow_mag)),
        'flow_quality_mean': float(np.mean(window['flow_quality'])),
        'canopy_height_mean_cm': float(np.mean(valid_h)) if len(valid_h) else float('nan'),
        'canopy_height_p90_cm': float(np.percentile(valid_h, 90)) if len(valid_h) else float('nan'),
        'canopy_coverage_pct': canopy_coverage_pct,
    }
