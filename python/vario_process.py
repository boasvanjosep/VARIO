import argparse
from pathlib import Path
import pandas as pd
from config import CONFIG
from features import extract_window_features
from vcs import calculate_vcs, classify

WINDOW=10

def process(input_path, output_path):
    df=pd.read_csv(input_path)
    required={'timestamp_s','distance_cm','flow_x','flow_y','flow_quality','lat','lon','ground_surface_rel_cm'}
    missing=required-set(df.columns)
    if missing: raise ValueError(f'Missing columns: {sorted(missing)}')
    if 'surface_rel_cm' in df.columns:
        df['canopy_height_cm'] = (df['surface_rel_cm'] - df['ground_surface_rel_cm']).clip(lower=0.0)
    elif {'alt_cm', 'dist_cm'} <= set(df.columns):
        df['canopy_height_cm'] = (df['alt_cm'] - df['dist_cm'] - df['ground_surface_rel_cm']).clip(lower=0.0)
    elif 'canopy_height_cm' not in df.columns:
        raise ValueError('Need surface_rel_cm (altitude - LiDAR range) or calibrated canopy_height_cm')
    results=[]
    for start in range(0,len(df),WINDOW):
        w=df.iloc[start:start+WINDOW]
        if len(w)<WINDOW: continue
        f=extract_window_features(w)
        vcs=calculate_vcs(f,CONFIG)
        r=classify(vcs, f['canopy_height_p90_cm'], f['canopy_coverage_pct'], CONFIG)
        results.append({
            # ESP32 consumes MAVLink coordinates, i.e. degrees scaled by 1e7.
            'lat':round(float(w.lat.mean()) * 1e7),'lon':round(float(w.lon.mean()) * 1e7),
            'duty_pwm':r.duty_pwm,'density_class':{'NONE':0,'SPARSE':1,'MEDIUM':2,'DENSE':3}[r.density_class],
            'canopy_h_cm':f['canopy_height_p90_cm'],'vcs':r.score,
            'ground_surface_rel_cm':float(w.ground_surface_rel_cm.mean()),
            'timestamp_s':float(w.timestamp_s.iloc[-1]),
            'distance_mean_cm':f['distance_mean_cm'],'distance_std_cm':f['distance_std_cm'],
            'gradient_variance_cm2':f['gradient_variance_cm2'],'flow_variance':f['flow_variance'],
            'flow_quality_mean':f['flow_quality_mean'],'canopy_height_cm':f['canopy_height_mean_cm'],
            'canopy_coverage_pct':f['canopy_coverage_pct'], 'density_name':r.density_class,
        })
    out=Path(output_path); out.parent.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(results).to_csv(out,index=False)
    print(f'Wrote {len(results)} prescription points to {out}')
    print(pd.DataFrame(results).density_class.value_counts().to_string())

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--input',required=True); ap.add_argument('--output',required=True)
    a=ap.parse_args(); process(a.input,a.output)
