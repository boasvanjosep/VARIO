#!/usr/bin/env python3
"""
=============================================================================
VARIO Heatmap & Canopy Analysis Generator
=============================================================================
Generates visual heatmaps, satellite GIS maps, and analytical dashboards
from VARIO ESP32 scan_001.csv logs.

Supports:
  1. Real GPS outdoor flight data -> Interactive Satellite Map (.html) 
     + 2D Spatial Scatter & Contour (.png) + Prescription Grid (.csv)
  2. Bench-test / Indoor data (lat/lon = 0) -> Time-Series Profile Heatmap (.png + .html)
=============================================================================
"""

import argparse
import math
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import folium
from folium.plugins import HeatMap
from config import CONFIG


def load_and_preprocess(csv_path):
    """Load and preprocess scan log CSV with automatic coordinate normalization."""
    df = pd.read_csv(csv_path)
    
    # Support column aliases
    col_rename = {
        'distance_cm': 'dist_cm',
        'canopy_height_cm': 'canopy_h_cm',
        'timestamp_s': 'timestamp_ms'
    }
    df = df.rename(columns={k: v for k, v in col_rename.items() if k in df.columns and v not in df.columns})
    if 'timestamp_ms' in df.columns and df['timestamp_ms'].max() < 100000 and df['timestamp_ms'].dtype == float:
        df['timestamp_ms'] = (df['timestamp_ms'] * 1000).astype(int)

    required = {'timestamp_ms', 'lat', 'lon', 'alt_cm', 'dist_cm', 'canopy_h_cm', 'sigma', 'grad_var', 'vcs', 'density_class'}
    if not required.issubset(set(df.columns)):
        raise ValueError(f"CSV missing required columns: {required - set(df.columns)}")
    
    # Normalize GPS: MAVLink sends lat/lon * 1e7
    # If values are large integers (e.g. -79500000), divide by 1e7 to get decimal degrees
    if df['lat'].abs().max() > 1000:
        df['lat_deg'] = df['lat'] / 1e7
        df['lon_deg'] = df['lon'] / 1e7
    else:
        df['lat_deg'] = df['lat']
        df['lon_deg'] = df['lon']
        
    df['time_sec'] = (df['timestamp_ms'] - df['timestamp_ms'].iloc[0]) / 1000.0
    
    # Density label mapping & PWM
    density_map = {0: 'NONE', 1: 'SPARSE', 2: 'MEDIUM', 3: 'DENSE'}
    pwm_map = {0: CONFIG.pwm_none, 1: CONFIG.pwm_sparse, 2: CONFIG.pwm_medium, 3: CONFIG.pwm_dense}
    
    df['density_name'] = df['density_class'].map(density_map).fillna('UNKNOWN')
    df['pwm_duty'] = df['density_class'].map(pwm_map).fillna(0).astype(int)
    
    return df


def generate_bench_profile_heatmap(df, output_png):
    """Generates a detailed profile & timeline heatmap for flight or bench test data."""
    fig, axes = plt.subplots(3, 1, figsize=(14, 10), sharex=True, gridspec_kw={'height_ratios': [2.2, 2.2, 1.2]})
    fig.suptitle('VARIO Canopy Scan Profile & Timeline Heatmap', fontsize=15, fontweight='bold')

    time = df['time_sec']

    # 1. Altitude, LiDAR Distance & Canopy Height
    ax1 = axes[0]
    ax1.plot(time, df['alt_cm'], label='Drone Alt (cm)', color='#9c27b0', lw=1.5, alpha=0.7)
    ax1.plot(time, df['dist_cm'], label='LiDAR Dist (cm)', color='#1f77b4', lw=1.8)
    ax1.plot(time, df['canopy_h_cm'], label='Canopy Height (cm)', color='#2ca02c', lw=2, linestyle='--')
    ax1.set_ylabel('Distance / Altitude (cm)', fontsize=11)
    ax1.set_title('Sensor Distance, Drone Altitude & Computed Canopy Height', fontsize=11, fontweight='bold')
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc='upper right', framealpha=0.9)

    # 2. VCS Score & Sigma
    ax2 = axes[1]
    ax2.plot(time, df['vcs'], label='VCS Score (0.0 - 1.0)', color='#d62728', lw=2)
    ax2.plot(time, df['sigma'] / 10.0, label=r'Normalized Texture $\sigma / 10$', color='#ff7f0e', lw=1.5, linestyle=':')
    ax2.axhline(0.25, color='gray', linestyle='--', alpha=0.6, label='SPARSE Threshold (0.25)')
    ax2.axhline(0.50, color='blue', linestyle='--', alpha=0.6, label='MEDIUM Threshold (0.50)')
    ax2.axhline(0.75, color='green', linestyle='--', alpha=0.6, label='DENSE Threshold (0.75)')
    ax2.set_ylabel('VCS Metric (0 - 1)', fontsize=11)
    ax2.set_ylim(-0.05, 1.05)
    ax2.set_title('Variable Canopy Score (VCS) & Texture Variance', fontsize=11, fontweight='bold')
    ax2.grid(True, alpha=0.3)
    ax2.legend(loc='upper right', framealpha=0.9)

    # 3. Density Class Strip Heatmap
    ax3 = axes[2]
    heatmap_data = df['vcs'].values.reshape(1, -1)
    extent = [time.iloc[0], time.iloc[-1], 0, 1]
    
    cmap = plt.get_cmap('turbo')
    im = ax3.imshow(heatmap_data, aspect='auto', cmap=cmap, extent=extent, vmin=0, vmax=1)
    ax3.set_yticks([])
    ax3.set_xlabel('Flight Elapsed Time (seconds)', fontsize=11)
    ax3.set_title('VCS Canopy Intensity Heatmap Strip', fontsize=11, fontweight='bold')
    
    # Add colorbar
    cbar = fig.colorbar(im, ax=ax3, orientation='horizontal', pad=0.5, shrink=0.6)
    cbar.set_label('Canopy Density (0: None -> 1: Dense)', fontsize=10)

    plt.tight_layout()
    plt.savefig(output_png, dpi=300)
    plt.close()
    print(f" Saved Profile Heatmap PNG -> {output_png}")


def compute_prescription_grid_data(valid_df, grid_res=0.000025):
    """Computes spatial grid prescription data with adaptive PWM classification."""
    df = valid_df.copy()
    df['grid_lat'] = (df['lat_deg'] / grid_res).round() * grid_res
    df['grid_lon'] = (df['lon_deg'] / grid_res).round() * grid_res

    def aggregate_zone(g):
        total = len(g)
        canopy_count = int((g['density_class'] > 0).sum())
        dense_count = int((g['density_class'] == 3).sum())
        med_count = int((g['density_class'] == 2).sum())
        sparse_count = int((g['density_class'] == 1).sum())
        canopy_pct = (canopy_count / total * 100.0) if total > 0 else 0.0
        avg_vcs = float(g['vcs'].mean())
        max_vcs = float(g['vcs'].max())
        avg_h = float(g['canopy_h_cm'].mean())
        avg_alt = float(g['alt_cm'].mean())

        # Prescribe PWM based on canopy presence & maximum severity in zone
        if dense_count >= 2 or max_vcs >= 0.75 or canopy_pct >= 25.0:
            prescribed_class = 'DENSE'
            pwm = CONFIG.pwm_dense
            color = '#ef4444'
        elif med_count >= 1 or max_vcs >= 0.50 or canopy_pct >= 12.0:
            prescribed_class = 'MEDIUM'
            pwm = CONFIG.pwm_medium
            color = '#f59e0b'
        elif sparse_count >= 1 or max_vcs >= 0.20 or canopy_pct > 0.0:
            prescribed_class = 'SPARSE'
            pwm = CONFIG.pwm_sparse
            color = '#22c55e'
        else:
            prescribed_class = 'NONE'
            pwm = CONFIG.pwm_none
            color = '#38bdf8'

        dosage = (pwm / CONFIG.pwm_dense) * 250.0  # L/Ha relative to calibrated dense rate

        return pd.Series({
            'total_samples': total,
            'canopy_samples': canopy_count,
            'dense_samples': dense_count,
            'canopy_coverage_pct': round(canopy_pct, 1),
            'avg_vcs': round(avg_vcs, 3),
            'max_vcs': round(max_vcs, 3),
            'avg_canopy_h_cm': round(avg_h, 1),
            'avg_alt_cm': round(avg_alt, 1),
            'prescribed_class': prescribed_class,
            'recommended_pwm': pwm,
            'color': color,
            'estimated_dosage_l_ha': round(dosage, 1)
        })

    grid_summary = df.groupby(['grid_lat', 'grid_lon']).apply(aggregate_zone, include_groups=False).reset_index()
    return grid_summary


def generate_geographic_heatmap(df, output_html, output_png):
    """Generates interactive satellite heatmap, prescription grid layer & 2D spatial scatter."""
    # Filter only valid GPS points (ignoring initial 0,0 warmup/lock phase)
    valid_gps = df[(df['lat_deg'].abs() > 0.001) & (df['lon_deg'].abs() > 0.001)].copy()
    
    is_indoor_projected = False
    if len(valid_gps) == 0:
        is_indoor_projected = True
        print("[INFO] GPS lat/lon bernilai 0 (Indoor/Meja). Memproyeksikan data ke koordinat kebun contoh (-7.95, 112.61) untuk demonstrasi...")
        valid_gps = df.copy()
        base_lat, base_lon = -7.956550, 112.611000
        valid_gps['lat_deg'] = base_lat + (valid_gps['time_sec'] * 0.000005) + np.sin(valid_gps['time_sec'] * 0.05) * 0.00003
        valid_gps['lon_deg'] = base_lon + (valid_gps['time_sec'] * 0.000004) + np.cos(valid_gps['time_sec'] * 0.05) * 0.00002
    else:
        print(f"[INFO] Terdeteksi {len(valid_gps)} titik koordinat GPS riil (outdoor survey). Mengabaikan {len(df) - len(valid_gps)} titik awal (warmup/0,0).")

    min_lat, max_lat = valid_gps['lat_deg'].min(), valid_gps['lat_deg'].max()
    min_lon, max_lon = valid_gps['lon_deg'].min(), valid_gps['lon_deg'].max()
    center_lat = (min_lat + max_lat) / 2.0
    center_lon = (min_lon + max_lon) / 2.0

    # 1. Create Folium Map with Multiple High-Res Layers
    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=19,
        tiles=None,
        control_scale=True
    )

    # Add Google Satellite Hybrid (Foto Udara + Label Jalan)
    folium.TileLayer(
        tiles='https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}',
        attr='Google Satellite Hybrid',
        name='Google Satellite Hybrid (Rekomendasi)'
    ).add_to(m)

    # Add Google Satellite Pure
    folium.TileLayer(
        tiles='https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}',
        attr='Google Satellite Pure',
        name='Google Satellite (Foto Polos)'
    ).add_to(m)

    # Add Esri World Imagery
    folium.TileLayer(
        tiles='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
        attr='Esri World Imagery',
        name='Esri Satellite Imagery'
    ).add_to(m)

    # Add OpenStreetMap
    folium.TileLayer(
        tiles='OpenStreetMap',
        name='OpenStreetMap (Peta Jalan)'
    ).add_to(m)

    # 2. Add Flight Trajectory PolyLine (Track)
    track_coords = valid_gps[['lat_deg', 'lon_deg']].values.tolist()
    folium.PolyLine(
        locations=track_coords,
        color='#38bdf8',
        weight=2.5,
        opacity=0.7,
        dash_array='5, 5',
        tooltip='Lintasan Penerbangan Drone / Sensor'
    ).add_to(m)

    # Start and End Markers
    start_pt = valid_gps.iloc[0]
    end_pt = valid_gps.iloc[-1]
    
    folium.Marker(
        location=[start_pt['lat_deg'], start_pt['lon_deg']],
        popup=f"<b>🚀 START SURVEY</b><br>Waktu: Detik ke-{start_pt['time_sec']:.1f}<br>Alt: {start_pt['alt_cm']} cm",
        tooltip="Titik Mulai Survey (Start)",
        icon=folium.Icon(color="green", icon="play", prefix="fa")
    ).add_to(m)

    folium.Marker(
        location=[end_pt['lat_deg'], end_pt['lon_deg']],
        popup=f"<b>🏁 END SURVEY</b><br>Waktu: Detik ke-{end_pt['time_sec']:.1f}<br>Alt: {end_pt['alt_cm']} cm",
        tooltip="Titik Akhir Survey (Finish)",
        icon=folium.Icon(color="red", icon="flag-checkered", prefix="fa")
    ).add_to(m)

    # 3. Add HeatMap Layer (Canopy Density Gradient: Blue -> Cyan -> Lime -> Orange -> Red)
    heat_data = [[row['lat_deg'], row['lon_deg'], max(0.05, float(row['vcs']))] for _, row in valid_gps.iterrows()]
    gradient = {0.2: '#0055ff', 0.4: '#00e5ff', 0.6: '#00ff66', 0.8: '#ffbb00', 1.0: '#ff0033'}
    HeatMap(
        heat_data,
        radius=18,
        blur=12,
        min_opacity=0.35,
        gradient=gradient,
        name='🔥 Heatmap Kerapatan Kanopi (VCS Layer)'
    ).add_to(m)

    # 4. Add Prescription Grid Overlay Layer
    grid_res = 0.000025
    half_grid = grid_res / 2.0
    grid_data = compute_prescription_grid_data(valid_gps, grid_res)
    grid_group = folium.FeatureGroup(name='🗺️ Zona Preskripsi Semprot (Variable Rate Grid)').add_to(m)

    for _, g in grid_data.iterrows():
        b_south = g['grid_lat'] - half_grid
        b_north = g['grid_lat'] + half_grid
        b_west = g['grid_lon'] - half_grid
        b_east = g['grid_lon'] + half_grid
        
        fill_op = 0.55 if g['recommended_pwm'] > 0 else 0.15
        
        popup_grid = f"""
        <div style="font-family: 'Segoe UI', Arial, sans-serif; min-width: 220px; font-size: 13px; color: #1e293b;">
            <div style="background-color: {g['color']}; color: white; padding: 6px 10px; border-radius: 4px; margin-bottom: 8px; font-weight: bold;">
                🎯 ZONA PREKRIPSI: {g['prescribed_class']}
            </div>
            <table style="width: 100%; border-collapse: collapse; font-size: 12px;">
                <tr><td style="color: #64748b; padding: 2px 0;">Nozzle Spray:</td><td><b>PWM {g['recommended_pwm']} / 255</b></td></tr>
                <tr><td style="color: #64748b; padding: 2px 0;">Dosis Estimasi:</td><td><b>{g['estimated_dosage_l_ha']} L/Ha</b></td></tr>
                <tr><td style="color: #64748b; padding: 2px 0;">Skor VCS Rata2:</td><td><b>{g['avg_vcs']:.3f}</b></td></tr>
                <tr><td style="color: #64748b; padding: 2px 0;">Skor VCS Maks:</td><td><b>{g['max_vcs']:.3f}</b></td></tr>
                <tr><td style="color: #64748b; padding: 2px 0;">Cakupan Kanopi:</td><td><b>{g['canopy_coverage_pct']}%</b> ({int(g['canopy_samples'])}/{int(g['total_samples'])} pts)</td></tr>
                <tr><td style="color: #64748b; padding: 2px 0;">Pusat Grid:</td><td><code>{g['grid_lat']:.6f}, {g['grid_lon']:.6f}</code></td></tr>
            </table>
        </div>
        """
        folium.Rectangle(
            bounds=[[b_south, b_west], [b_north, b_east]],
            color=g['color'],
            weight=1.5,
            fill=True,
            fill_color=g['color'],
            fill_opacity=fill_op,
            tooltip=f"Zona {g['prescribed_class']} (PWM {g['recommended_pwm']})",
            popup=folium.Popup(popup_grid, max_width=300)
        ).add_to(grid_group)

    # 5. Add Color-Coded Point Markers for Detected Canopy (VCS > 0 or Density >= 1)
    color_map = {0: '#38bdf8', 1: '#22c55e', 2: '#f59e0b', 3: '#ef4444'} # None, Sparse, Med, Dense
    canopy_group = folium.FeatureGroup(name='🌿 Titik Deteksi Kanopi (VCS > 0 & Density >= 1)').add_to(m)
    
    canopy_detected = valid_gps[(valid_gps['density_class'] > 0) | (valid_gps['vcs'] > 0.15)]
    
    for _, row in canopy_detected.iterrows():
        d_class = int(row['density_class'])
        color = color_map.get(d_class, '#ef4444')
        popup_html = f"""
        <div style="font-family: 'Segoe UI', Arial, sans-serif; min-width: 220px; font-size: 13px; color: #1e293b;">
            <div style="background-color: {color}; color: white; padding: 6px 10px; border-radius: 4px; margin-bottom: 8px; font-weight: bold;">
                🌿 KELAS: {row['density_name']} (PWM: {row['pwm_duty']})
            </div>
            <table style="width: 100%; border-collapse: collapse; font-size: 12px;">
                <tr><td style="color: #64748b; padding: 2px 0;">Skor VCS:</td><td><b>{row['vcs']:.3f}</b> / 1.000</td></tr>
                <tr><td style="color: #64748b; padding: 2px 0;">Tinggi Kanopi:</td><td><b>{row['canopy_h_cm']:.1f} cm</b></td></tr>
                <tr><td style="color: #64748b; padding: 2px 0;">Jarak LiDAR:</td><td><b>{row['dist_cm']} cm</b></td></tr>
                <tr><td style="color: #64748b; padding: 2px 0;">Alt Drone:</td><td><b>{row['alt_cm']} cm</b></td></tr>
                <tr><td style="color: #64748b; padding: 2px 0;">Tekstur (Sigma):</td><td><b>{row['sigma']:.2f}</b></td></tr>
                <tr><td style="color: #64748b; padding: 2px 0;">Waktu:</td><td>Detik ke-<b>{row['time_sec']:.1f}</b></td></tr>
                <tr><td style="color: #64748b; padding: 2px 0;">GPS:</td><td><code>{row['lat_deg']:.6f}, {row['lon_deg']:.6f}</code></td></tr>
            </table>
        </div>
        """
        folium.CircleMarker(
            location=[row['lat_deg'], row['lon_deg']],
            radius=6.5,
            color='#ffffff',
            weight=1.5,
            fill=True,
            fill_color=color,
            fill_opacity=0.95,
            tooltip=f"{row['density_name']} (VCS {row['vcs']:.2f})",
            popup=folium.Popup(popup_html, max_width=300)
        ).add_to(canopy_group)

    # 6. Add All Survey Sample Trail (Sampled every 5 points to keep DOM smooth)
    trail_group = folium.FeatureGroup(name='📍 Semua Titik Lintasan Survey (Downsampled)', show=False).add_to(m)
    step = max(1, len(valid_gps) // 500)
    for _, row in valid_gps.iloc[::step].iterrows():
        folium.CircleMarker(
            location=[row['lat_deg'], row['lon_deg']],
            radius=3,
            color='#64748b',
            weight=0.5,
            fill=True,
            fill_color='#94a3b8',
            fill_opacity=0.6,
            tooltip=f"T={row['time_sec']:.0f}s | Alt={row['alt_cm']}cm | VCS={row['vcs']:.2f}"
        ).add_to(trail_group)

    # Fit bounds
    m.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]], padding=(30, 30))

    # Add Layer Control
    folium.LayerControl(position='topright', collapsed=False).add_to(m)

    # 7. Add Glassmorphism HUD Legend & Statistics Box
    total_pts = len(valid_gps)
    canopy_pts = len(canopy_detected)
    duration_min = valid_gps['time_sec'].max() / 60.0
    
    hud_html = f'''
    <div style="position: fixed; 
                bottom: 25px; left: 25px; width: 290px; 
                background: rgba(15, 23, 42, 0.88); backdrop-filter: blur(8px);
                z-index: 9999; font-size: 12px; color: #f8fafc; padding: 14px; 
                border-radius: 10px; border: 1px solid rgba(255, 255, 255, 0.15);
                box-shadow: 0 10px 25px rgba(0,0,0,0.5); font-family: 'Segoe UI', sans-serif;">
        <div style="display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid #334155; padding-bottom: 8px; margin-bottom: 10px;">
            <b style="color: #38bdf8; font-size: 14px;">🌿 VARIO Map Summary</b>
            <span style="background: #0284c7; color: white; padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: bold;">LIVE LOG</span>
        </div>
        <div style="margin-bottom: 10px; line-height: 1.5;">
            <div>⏱️ Durasi Terbang: <b>{duration_min:.1f} Menit</b></div>
            <div>📍 Titik GPS Riil: <b>{total_pts:,} titik</b></div>
            <div>🌱 Kanopi Terdeteksi: <b>{canopy_pts:,} titik ({canopy_pts/total_pts*100:.1f}%)</b></div>
            <div>🎯 Zona Grid Preskripsi: <b>{len(grid_data)} sel</b></div>
            <div>📐 Area Survei: <b>~{(max_lat-min_lat)*111000:.1f}m × {(max_lon-min_lon)*111000*math.cos(math.radians(center_lat)):.1f}m</b></div>
        </div>
        <div style="border-top: 1px solid #334155; padding-top: 8px;">
            <b style="color: #94a3b8; font-size: 11px; text-transform: uppercase;">Legenda Preskripsi Semprot</b>
            <div style="margin-top: 6px; display: grid; grid-template-columns: 1fr 1fr; gap: 4px;">
                <div><span style="background:#ef4444; width:10px; height:10px; display:inline-block; border-radius:50%;"></span> <b>DENSE</b> ({CONFIG.pwm_dense} PWM)</div>
                <div><span style="background:#f59e0b; width:10px; height:10px; display:inline-block; border-radius:50%;"></span> <b>MEDIUM</b> ({CONFIG.pwm_medium} PWM)</div>
                <div><span style="background:#22c55e; width:10px; height:10px; display:inline-block; border-radius:50%;"></span> <b>SPARSE</b> ({CONFIG.pwm_sparse} PWM)</div>
                <div><span style="background:#38bdf8; width:10px; height:10px; display:inline-block; border-radius:50%;"></span> <b>NONE</b> (0 PWM)</div>
            </div>
        </div>
    </div>
    '''
    m.get_root().html.add_child(folium.Element(hud_html))

    m.save(output_html)
    print(f" Saved Interactive Google Satellite Heatmap HTML -> {output_html}")

    # 8. Create Matplotlib Spatial Scatter Heatmap & 2D Contour Figure
    fig, (ax_scatter, ax_canopy) = plt.subplots(1, 2, figsize=(16, 7))
    
    # Left: Flight Path & Scatter of all points
    sc1 = ax_scatter.scatter(
        valid_gps['lon_deg'], valid_gps['lat_deg'],
        c=valid_gps['vcs'], cmap='turbo', s=35, edgecolors='black', linewidth=0.3, alpha=0.85, vmin=0, vmax=1
    )
    ax_scatter.plot(valid_gps['lon_deg'], valid_gps['lat_deg'], color='gray', linestyle=':', alpha=0.5, lw=1)
    ax_scatter.plot(start_pt['lon_deg'], start_pt['lat_deg'], 'g^', markersize=10, label='Start Point')
    ax_scatter.plot(end_pt['lon_deg'], end_pt['lat_deg'], 'rs', markersize=9, label='End Point')
    ax_scatter.set_title('Flight Path & VCS Canopy Score Scatter', fontsize=12, fontweight='bold')
    ax_scatter.set_xlabel('Longitude (deg)', fontsize=11)
    ax_scatter.set_ylabel('Latitude (deg)', fontsize=11)
    ax_scatter.grid(True, alpha=0.3)
    ax_scatter.legend(loc='lower left', framealpha=0.9)
    plt.colorbar(sc1, ax=ax_scatter, label='VCS Score (0: Empty -> 1: Dense Canopy)', shrink=0.8)

    # Right: Spatial Density / Canopy Hotspots
    if canopy_pts > 0:
        sc2 = ax_canopy.hexbin(
            valid_gps['lon_deg'], valid_gps['lat_deg'], C=valid_gps['vcs'],
            gridsize=25, cmap='viridis', reduce_C_function=np.mean, mincnt=1
        )
        ax_canopy.scatter(
            canopy_detected['lon_deg'], canopy_detected['lat_deg'],
            color='red', s=40, edgecolors='white', linewidth=0.8, label=f'Canopy Hotspots (n={canopy_pts})', zorder=5
        )
        plt.colorbar(sc2, ax=ax_canopy, label='Average VCS Density in Zone', shrink=0.8)
    else:
        sc2 = ax_canopy.scatter(valid_gps['lon_deg'], valid_gps['lat_deg'], c=valid_gps['vcs'], cmap='viridis', s=30)
        plt.colorbar(sc2, ax=ax_canopy, label='VCS Density', shrink=0.8)
        
    ax_canopy.set_title('2D Interpolated Canopy Density & Hotspot Zones', fontsize=12, fontweight='bold')
    ax_canopy.set_xlabel('Longitude (deg)', fontsize=11)
    ax_canopy.set_ylabel('Latitude (deg)', fontsize=11)
    ax_canopy.grid(True, alpha=0.3)
    ax_canopy.legend(loc='lower left', framealpha=0.9)

    plt.suptitle('VARIO 2D Geographic Canopy Survey & Density Analysis', fontsize=14, fontweight='bold')
    plt.tight_layout()
    plt.savefig(output_png, dpi=300)
    plt.close()
    print(f" Saved 2D Spatial Heatmap PNG -> {output_png}")


def generate_prescription_grid(df, output_csv):
    """Aggregates valid flight scan data into spatial prescription grid cells for precision spraying."""
    valid = df[(df['lat_deg'].abs() > 0.001) & (df['lon_deg'].abs() > 0.001)].copy()
    if len(valid) == 0:
        valid = df.copy()
        valid['lat_deg'] = -7.95655 + (valid['time_sec'] * 0.000005)
        valid['lon_deg'] = 112.61100 + (valid['time_sec'] * 0.000004)

    grid_summary = compute_prescription_grid_data(valid, grid_res=0.000025)
    grid_summary.to_csv(output_csv, index=False)
    print(f" Saved Prescription Grid CSV ({len(grid_summary)} zones) -> {output_csv}")
    return grid_summary


def generate_interactive_dashboard_html(df, output_html):
    """Generates a standalone, beautiful HTML interactive chart & table dashboard."""
    # Compute summary statistics
    total_pts = len(df)
    valid_gps = df[(df['lat_deg'].abs() > 0.001) & (df['lon_deg'].abs() > 0.001)]
    has_gps = len(valid_gps) > 0
    
    canopy_pts = len(df[df['density_class'] > 0])
    canopy_pct = (canopy_pts / total_pts * 100) if total_pts > 0 else 0
    
    avg_dist = df['dist_cm'].mean()
    max_vcs = df['vcs'].max()
    avg_vcs = df['vcs'].mean()
    
    # Calculate spray chemical saving vs uniform full spraying (CONFIG.pwm_dense everywhere)
    total_pwm_actual = df['pwm_duty'].sum()
    total_pwm_flat = total_pts * CONFIG.pwm_dense
    chemical_saved_pct = ((total_pwm_flat - total_pwm_actual) / total_pwm_flat * 100) if total_pwm_flat > 0 else 0
    
    # Density counts
    counts = df['density_name'].value_counts()
    count_none = int(counts.get('NONE', 0))
    count_sparse = int(counts.get('SPARSE', 0))
    count_med = int(counts.get('MEDIUM', 0))
    count_dense = int(counts.get('DENSE', 0))

    # Downsample time series for ultra-smooth Chart.js rendering (max 600 points)
    step = max(1, len(df) // 600)
    df_sampled = df.iloc[::step].copy()

    timestamps = df_sampled['time_sec'].round(1).tolist()
    vcs_data = df_sampled['vcs'].round(3).tolist()
    canopy_data = df_sampled['canopy_h_cm'].round(1).tolist()
    dist_data = df_sampled['dist_cm'].round(1).tolist()
    alt_data = df_sampled['alt_cm'].round(1).tolist()
    sigma_data = df_sampled['sigma'].round(2).tolist()
    pwm_data = df_sampled['pwm_duty'].tolist()

    # Get top 25 canopy detection rows for the data table
    hotspots = df[df['density_class'] > 0].sort_values(by='vcs', ascending=False).head(25)
    hotspot_rows = ""
    for _, r in hotspots.iterrows():
        color_badge = "#ef4444" if r['density_class'] == 3 else ("#f59e0b" if r['density_class'] == 2 else "#22c55e")
        hotspot_rows += f"""
        <tr>
            <td>Detik ke-{r['time_sec']:.1f}</td>
            <td><span style="background:{color_badge}; color:white; padding:3px 8px; border-radius:4px; font-weight:bold; font-size:11px;">{r['density_name']}</span></td>
            <td><b>{r['vcs']:.3f}</b></td>
            <td>{r['canopy_h_cm']:.1f} cm</td>
            <td>{r['dist_cm']} cm</td>
            <td>{r['alt_cm']} cm</td>
            <td>{r['sigma']:.2f}</td>
            <td><b>PWM {r['pwm_duty']}</b></td>
            <td><code>{r['lat_deg']:.6f}, {r['lon_deg']:.6f}</code></td>
        </tr>
        """

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>VARIO Smart Canopy Analysis & Precision Spraying Dashboard</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        :root {{
            --bg-main: #0b1120;
            --bg-card: #1e293b;
            --border-color: #334155;
            --text-main: #f8fafc;
            --text-muted: #94a3b8;
            --accent-cyan: #38bdf8;
            --accent-green: #22c55e;
            --accent-orange: #f59e0b;
            --accent-red: #ef4444;
        }}
        body {{
            font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
            margin: 0;
            padding: 24px;
            background-color: var(--bg-main);
            color: var(--text-main);
            line-height: 1.5;
        }}
        .header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 24px;
            padding-bottom: 16px;
            border-bottom: 1px solid var(--border-color);
            flex-wrap: wrap;
            gap: 12px;
        }}
        .header h1 {{
            margin: 0;
            font-size: 24px;
            color: var(--accent-cyan);
            display: flex;
            align-items: center;
            gap: 8px;
        }}
        .header .badge-group {{
            display: flex;
            gap: 8px;
        }}
        .badge {{
            padding: 5px 12px;
            border-radius: 6px;
            font-size: 12px;
            font-weight: 600;
            background: rgba(56, 189, 248, 0.15);
            color: var(--accent-cyan);
            border: 1px solid rgba(56, 189, 248, 0.3);
        }}
        .badge-success {{
            background: rgba(34, 197, 94, 0.15);
            color: var(--accent-green);
            border-color: rgba(34, 197, 94, 0.3);
        }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }}
        .card {{
            background: var(--bg-card);
            border-radius: 12px;
            padding: 18px;
            border: 1px solid var(--border-color);
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
            position: relative;
            overflow: hidden;
        }}
        .card .title {{
            font-size: 12px;
            color: var(--text-muted);
            text-transform: uppercase;
            font-weight: 600;
            letter-spacing: 0.5px;
        }}
        .card .value {{
            font-size: 26px;
            font-weight: 700;
            margin-top: 6px;
            color: var(--text-main);
        }}
        .card .subtext {{
            font-size: 12px;
            color: var(--text-muted);
            margin-top: 4px;
        }}
        .grid-2col {{
            display: grid;
            grid-template-columns: 2fr 1fr;
            gap: 20px;
            margin-bottom: 24px;
        }}
        @media (max-width: 992px) {{
            .grid-2col {{ grid-template-columns: 1fr; }}
        }}
        .chart-container {{
            background: var(--bg-card);
            border-radius: 12px;
            padding: 20px;
            border: 1px solid var(--border-color);
            margin-bottom: 24px;
        }}
        .chart-container h2 {{
            font-size: 16px;
            margin: 0 0 16px 0;
            color: #f1f5f9;
            display: flex;
            align-items: center;
            gap: 8px;
        }}
        .map-banner {{
            background: linear-gradient(135deg, #0284c7 0%, #0369a1 100%);
            border-radius: 12px;
            padding: 20px;
            margin-bottom: 24px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            box-shadow: 0 4px 15px rgba(2, 132, 199, 0.3);
            flex-wrap: wrap;
            gap: 15px;
        }}
        .map-banner h3 {{ margin: 0 0 6px 0; font-size: 18px; }}
        .map-banner p {{ margin: 0; font-size: 13px; opacity: 0.9; }}
        .btn {{
            background: white;
            color: #0369a1;
            padding: 10px 18px;
            border-radius: 8px;
            font-weight: 700;
            text-decoration: none;
            font-size: 13px;
            display: inline-flex;
            align-items: center;
            gap: 6px;
            box-shadow: 0 2px 5px rgba(0,0,0,0.2);
            transition: transform 0.2s;
        }}
        .btn:hover {{ transform: translateY(-2px); }}
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
            text-align: left;
        }}
        th {{
            background: #0f172a;
            color: var(--text-muted);
            padding: 10px 12px;
            font-weight: 600;
            border-bottom: 1px solid var(--border-color);
        }}
        td {{
            padding: 10px 12px;
            border-bottom: 1px solid rgba(51, 65, 85, 0.5);
            color: #cbd5e1;
        }}
        tr:hover td {{ background: rgba(255, 255, 255, 0.03); }}
    </style>
</head>
<body>
    <div class="header">
        <div>
            <h1>🌿 VARIO Smart Canopy Survey Dashboard</h1>
            <div style="color: var(--text-muted); font-size: 13px; margin-top: 4px;">
                ESP32 LiDAR + Optical Flow Variable-Rate Canopy Scan Analysis
            </div>
        </div>
        <div class="badge-group">
            <span class="badge">📊 {total_pts:,} Samples</span>
            <span class="badge">⏱️ {df['time_sec'].max():.1f}s Duration</span>
            <span class="badge badge-success">📍 {"GPS Lock Active" if has_gps else "Bench Mode"}</span>
        </div>
    </div>

    <!-- Map quick access banner -->
    <div class="map-banner">
        <div>
            <h3>🗺️ Interactive Satellite Heatmap & GIS Layer</h3>
            <p>Buka peta satelit interaktif Google Maps / Esri lengkap dengan polygon zona preskripsi semprot, heatmap VCS, dan lintasan drone.</p>
        </div>
        <a href="heatmap_satellite.html" target="_blank" class="btn">
            🌐 Buka Peta Satelit Interaktif &rarr;
        </a>
    </div>

    <!-- Stats Cards -->
    <div class="stats-grid">
        <div class="card">
            <div class="title">Total Titik Scan</div>
            <div class="value">{total_pts:,} <span style="font-size: 14px; font-weight: normal; color: var(--text-muted);">pts</span></div>
            <div class="subtext">Durasi: {df['time_sec'].max()/60.0:.1f} Menit</div>
        </div>
        <div class="card">
            <div class="title">Deteksi Kanopi (VCS &gt; 0)</div>
            <div class="value" style="color: var(--accent-green);">{canopy_pts:,} <span style="font-size: 14px; font-weight: normal; color: var(--text-muted);">titik</span></div>
            <div class="subtext">{canopy_pct:.1f}% dari luas survey</div>
        </div>
        <div class="card">
            <div class="title">Skor VCS Maksimal</div>
            <div class="value" style="color: var(--accent-red);">{max_vcs:.3f} <span style="font-size: 14px; font-weight: normal; color: var(--text-muted);">/ 1.000</span></div>
            <div class="subtext">Rata-rata: {avg_vcs:.3f}</div>
        </div>
        <div class="card">
            <div class="title">Efisiensi Bahan Kimia</div>
            <div class="value" style="color: var(--accent-cyan);">{chemical_saved_pct:.1f}%</div>
            <div class="subtext">Hemat vs Semprot Seragam (PWM {CONFIG.pwm_dense})</div>
        </div>
    </div>

    <!-- Charts Row 1 -->
    <div class="grid-2col">
        <div class="chart-container">
            <h2>📈 Timeline VCS Canopy Score & Tinggi Kanopi</h2>
            <canvas id="timelineChart" height="110"></canvas>
        </div>
        <div class="chart-container">
            <h2>🍩 Distribusi Kelas Kerapatan Kanopi</h2>
            <canvas id="densityPieChart" height="200"></canvas>
        </div>
    </div>

    <!-- Charts Row 2 -->
    <div class="grid-2col">
        <div class="chart-container">
            <h2>🌊 Profil Nozzle Variable-Rate PWM Output</h2>
            <canvas id="pwmChart" height="100"></canvas>
        </div>
        <div class="chart-container">
            <h2>📡 Sensor LiDAR Distance & Tekstur (&sigma;)</h2>
            <canvas id="sensorChart" height="100"></canvas>
        </div>
    </div>

    <!-- Hotspots Table -->
    <div class="chart-container">
        <h2>🔥 Top Deteksi Kanopi Lebat (Canopy Hotspots)</h2>
        <div style="overflow-x: auto;">
            <table>
                <thead>
                    <tr>
                        <th>Waktu</th>
                        <th>Kelas</th>
                        <th>Skor VCS</th>
                        <th>Tinggi Kanopi</th>
                        <th>Jarak LiDAR</th>
                        <th>Alt Drone</th>
                        <th>Tekstur (&sigma;)</th>
                        <th>Rekomendasi Nozzle</th>
                        <th>Koordinat GPS</th>
                    </tr>
                </thead>
                <tbody>
                    {hotspot_rows if hotspot_rows else '<tr><td colspan="9" style="text-align:center;">Tidak ada kanopi signifikan terdeteksi (Semua kelas NONE)</td></tr>'}
                </tbody>
            </table>
        </div>
    </div>

    <script>
        const timestamps = {timestamps};
        const vcsData = {vcs_data};
        const canopyData = {canopy_data};
        const distData = {dist_data};
        const altData = {alt_data};
        const sigmaData = {sigma_data};
        const pwmData = {pwm_data};

        // 1. Timeline Chart (VCS & Canopy Height)
        new Chart(document.getElementById('timelineChart'), {{
            type: 'line',
            data: {{
                labels: timestamps,
                datasets: [
                    {{
                        label: 'Skor VCS (0.0 - 1.0)',
                        data: vcsData,
                        borderColor: '#ef4444',
                        backgroundColor: 'rgba(239, 68, 68, 0.1)',
                        yAxisID: 'yVCS',
                        tension: 0.15,
                        borderWidth: 2,
                        pointRadius: 0
                    }},
                    {{
                        label: 'Tinggi Kanopi (cm)',
                        data: canopyData,
                        borderColor: '#22c55e',
                        backgroundColor: 'rgba(34, 197, 94, 0.1)',
                        yAxisID: 'yHeight',
                        tension: 0.15,
                        borderWidth: 1.8,
                        pointRadius: 0
                    }}
                ]
            }},
            options: {{
                responsive: true,
                interaction: {{ mode: 'index', intersect: false }},
                scales: {{
                    x: {{ title: {{ display: true, text: 'Waktu Terbang (detik)', color: '#94a3b8' }}, grid: {{ color: '#1e293b' }} }},
                    yVCS: {{ type: 'linear', position: 'left', min: 0, max: 1, title: {{ display: true, text: 'VCS Score', color: '#ef4444' }}, grid: {{ color: '#334155' }} }},
                    yHeight: {{ type: 'linear', position: 'right', title: {{ display: true, text: 'Tinggi Kanopi (cm)', color: '#22c55e' }}, grid: {{ drawOnChartArea: false }} }}
                }}
            }}
        }});

        // 2. Density Distribution Pie/Doughnut Chart
        new Chart(document.getElementById('densityPieChart'), {{
            type: 'doughnut',
            data: {{
                labels: ['NONE ({CONFIG.pwm_none} PWM)', 'SPARSE ({CONFIG.pwm_sparse} PWM)', 'MEDIUM ({CONFIG.pwm_medium} PWM)', 'DENSE ({CONFIG.pwm_dense} PWM)'],
                datasets: [{{
                    data: [{count_none}, {count_sparse}, {count_med}, {count_dense}],
                    backgroundColor: ['#38bdf8', '#22c55e', '#f59e0b', '#ef4444'],
                    borderColor: '#1e293b',
                    borderWidth: 2
                }}]
            }},
            options: {{
                responsive: true,
                plugins: {{
                    legend: {{ position: 'bottom', labels: {{ color: '#cbd5e1', font: {{ size: 11 }} }} }}
                }}
            }}
        }});

        // 3. PWM Output Profile
        new Chart(document.getElementById('pwmChart'), {{
            type: 'line',
            data: {{
                labels: timestamps,
                datasets: [{{
                    label: 'Nozzle PWM Output (0 - 255)',
                    data: pwmData,
                    borderColor: '#38bdf8',
                    backgroundColor: 'rgba(56, 189, 248, 0.2)',
                    fill: true,
                    stepped: true,
                    borderWidth: 1.5,
                    pointRadius: 0
                }}]
            }},
            options: {{
                responsive: true,
                scales: {{
                    x: {{ title: {{ display: true, text: 'Waktu Terbang (detik)', color: '#94a3b8' }}, grid: {{ color: '#1e293b' }} }},
                    y: {{ min: 0, max: 260, title: {{ display: true, text: 'Duty Cycle PWM (0-255)', color: '#38bdf8' }}, grid: {{ color: '#334155' }} }}
                }}
            }}
        }});

        // 4. Sensor Distance & Texture
        new Chart(document.getElementById('sensorChart'), {{
            type: 'line',
            data: {{
                labels: timestamps,
                datasets: [
                    {{
                        label: 'LiDAR Dist (cm)',
                        data: distData,
                        borderColor: '#06b6d4',
                        borderWidth: 1.5,
                        pointRadius: 0
                    }},
                    {{
                        label: 'Drone Alt (cm)',
                        data: altData,
                        borderColor: '#a855f7',
                        borderWidth: 1.5,
                        pointRadius: 0
                    }},
                    {{
                        label: 'Texture Sigma',
                        data: sigmaData,
                        borderColor: '#f59e0b',
                        borderWidth: 1.2,
                        borderDash: [4, 4],
                        pointRadius: 0
                    }}
                ]
            }},
            options: {{
                responsive: true,
                scales: {{
                    x: {{ title: {{ display: true, text: 'Waktu (s)', color: '#94a3b8' }}, grid: {{ color: '#1e293b' }} }},
                    y: {{ grid: {{ color: '#334155' }}, title: {{ display: true, text: 'Nilai Sensor', color: '#94a3b8' }} }}
                }}
            }}
        }});
    </script>
</body>
</html>
"""
    with open(output_html, 'w', encoding='utf-8') as f:
        f.write(html_content)
    print(f" Saved Interactive Web Dashboard -> {output_html}")


def main():
    parser = argparse.ArgumentParser(description="Generate Heatmap, Satellite GIS and Dashboard from VARIO scan_001.csv")
    default_data_dir = Path(__file__).resolve().parent.parent / 'data'
    parser.add_argument('--input', default=str(default_data_dir / 'scan_001.csv'), help="Path to scan_001.csv")
    parser.add_argument('--outdir', default=str(default_data_dir), help="Output directory")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {args.input}")

    out_dir = Path(args.outdir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f" Loading data from: {input_path}")
    df = load_and_preprocess(input_path)
    print(f" Loaded {len(df)} total data points.")

    # 1. Generate Bench/Flight Profile Timeline Heatmap (PNG)
    png_profile = out_dir / 'heatmap_bench_profile.png'
    generate_bench_profile_heatmap(df, png_profile)

    # 2. Generate Interactive Dashboard (HTML)
    html_dashboard = out_dir / 'canopy_dashboard.html'
    generate_interactive_dashboard_html(df, html_dashboard)

    # 3. Generate Geographic Satellite Heatmap & 2D Spatial Contour
    html_geo = out_dir / 'heatmap_satellite.html'
    png_spatial = out_dir / 'heatmap_spatial_2d.png'
    generate_geographic_heatmap(df, html_geo, png_spatial)

    # 4. Generate Prescription Grid CSV for precision agriculture
    csv_prescription = out_dir / 'prescription_grid_map.csv'
    generate_prescription_grid(df, csv_prescription)

    print("\n All Heatmaps, Satellite GIS Maps, and Dashboards generated successfully!")


if __name__ == '__main__':
    main()
