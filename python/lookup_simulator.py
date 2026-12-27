import argparse
import pandas as pd
from prescription import nearest_point

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--map',required=True)
    a=ap.parse_args()
    df=pd.read_csv(a.map)
    print('Loaded prescription points:',len(df))
    
    # These base coordinates correspond to the shifted classes in simulate_sensor.py
    queries = [
        (-7.950000, 112.610000), # NONE (class_index=0)
        (-7.940000, 112.610000), # SPARSE (class_index=1)
        (-7.930000, 112.610000), # MEDIUM (class_index=2)
        (-7.920000, 112.610000), # DENSE (class_index=3)
    ]
    
    for lat, lon in queries:
        found, d = nearest_point(df, lat, lon)
        print(f'GPS=({lat:.8f},{lon:.8f}) -> {found.density_class} PWM={int(found.duty_pwm)} distance={d:.3f}m')

if __name__ == '__main__':
    main()
