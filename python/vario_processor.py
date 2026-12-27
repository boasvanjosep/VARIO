#!/usr/bin/env python3
"""
=============================================================================
VARIO Processing Engine
=============================================================================
Pure processing functions called by the Flask web server.
Takes raw CSV data and produces all analysis results as Python dicts /
in-memory objects — NO file I/O performed here.
=============================================================================
"""

import io
import uuid
import math
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')          # Non-interactive backend (no GUI window)
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import folium
from folium.plugins import HeatMap, Fullscreen, MousePosition
from config import CONFIG


# ─────────────────────────────────────────────────────────────────────────────
#  In-memory session store  {session_id: ProcessedResult}
# ─────────────────────────────────────────────────────────────────────────────
_sessions: dict = {}

MAX_SESSIONS = 20   # Keep only the last N sessions in memory


def get_session(session_id: str) -> dict | None:
    return _sessions.get(session_id)


def _store_session(session_id: str, data: dict):
    _sessions[session_id] = data
    # Evict oldest entries when limit reached
    if len(_sessions) > MAX_SESSIONS:
        oldest = next(iter(_sessions))
        del _sessions[oldest]


# ─────────────────────────────────────────────────────────────────────────────
#  CSV Loading & Pre-processing
# ─────────────────────────────────────────────────────────────────────────────
def load_and_preprocess(csv_bytes: bytes) -> pd.DataFrame:
    """
    Load CSV from raw bytes and normalise all columns.
    Supports column aliases, MAVLink lat/lon (*1e7), and timestamp scaling.
    """
    df = pd.read_csv(io.BytesIO(csv_bytes))

    # Column aliases
    col_rename = {
        'distance_cm': 'dist_cm',
        'canopy_height_cm': 'canopy_h_cm',
        'timestamp_s': 'timestamp_ms',
    }
    df = df.rename(columns={k: v for k, v in col_rename.items()
                             if k in df.columns and v not in df.columns})

    # Timestamp scaling: if stored in seconds (float < 100000) → convert to ms
    if ('timestamp_ms' in df.columns
            and df['timestamp_ms'].max() < 100_000
            and df['timestamp_ms'].dtype == float):
        df['timestamp_ms'] = (df['timestamp_ms'] * 1000).astype(int)

    required = {
        'timestamp_ms', 'lat', 'lon', 'alt_cm',
        'dist_cm', 'canopy_h_cm', 'sigma', 'grad_var', 'vcs', 'density_class',
    }
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV missing required columns: {missing}")

    # Normalise GPS: MAVLink encodes lat/lon * 1e7
    if df['lat'].abs().max() > 1000:
        df['lat_deg'] = df['lat'] / 1e7
        df['lon_deg'] = df['lon'] / 1e7
    else:
        df['lat_deg'] = df['lat'].astype(float)
        df['lon_deg'] = df['lon'].astype(float)

    df['time_sec'] = (df['timestamp_ms'] - df['timestamp_ms'].iloc[0]) / 1000.0

    # Density labels & PWM
    density_map = {0: 'NONE', 1: 'SPARSE', 2: 'MEDIUM', 3: 'DENSE'}
    pwm_map = {0: CONFIG.pwm_none, 1: CONFIG.pwm_sparse, 2: CONFIG.pwm_medium, 3: CONFIG.pwm_dense}
    df['density_name'] = df['density_class'].map(density_map).fillna('UNKNOWN')
    df['pwm_duty'] = df['density_class'].map(pwm_map).fillna(0).astype(int)

    return df


# ─────────────────────────────────────────────────────────────────────────────
#  Pre-takeoff Filtering (Accumulated Gradual Climb Detection)
# ─────────────────────────────────────────────────────────────────────────────
def detect_takeoff_accumulated(
    df: pd.DataFrame,
    window_size: int = 6,
    min_flight_alt_cm: float = 45.0,
    min_climb_cm: float = 30.0,
    sustain_check: int = 8
) -> tuple[pd.DataFrame, dict]:
    """
    Detects the takeoff point where the drone transitions from ground to flight.
    Requires a gradual sustained climb accumulated over multiple consecutive samples
    rather than a single instantaneous spike (e.g. alt=80cm on 1 row then back down).
    Points before takeoff are pre-flight (ground idle / warmup) and excluded from mapping.
    """
    n = len(df)
    if n < window_size + sustain_check:
        return df.copy(), {
            "status": "too_short",
            "takeoff_detected": False,
            "takeoff_idx": 0,
            "excluded_points": 0,
            "takeoff_time_s": 0.0,
            "message": "Data terlalu singkat untuk deteksi takeoff akumulatif"
        }

    # Baseline ground altitude: median of earliest samples
    early_n = min(30, max(5, n // 10))
    ground_alt = float(df['alt_cm'].iloc[:early_n].median())

    takeoff_idx = None
    for i in range(n - window_size - sustain_check):
        w = df['alt_cm'].iloc[i : i + window_size].values
        climb_from_ground = w[-1] - ground_alt
        reaches_flight_alt = (w[-1] >= min_flight_alt_cm) or (climb_from_ground >= min_climb_cm)
        window_sustained = (w[window_size // 2 :] >= (ground_alt + 20.0)).all() or (w[window_size // 2 :] >= 30.0).all()

        if reaches_flight_alt and window_sustained:
            future_w = df['alt_cm'].iloc[i + window_size : i + window_size + sustain_check].values
            future_mean = float(np.mean(future_w))

            # Ensure the drone sustains flight after this window
            if future_mean >= max(30.0, ground_alt + 20.0):
                # Backtrack to the start of the climb
                start_i = i
                for k in range(i, max(0, i - 3), -1):
                    if df['alt_cm'].iloc[k] <= (ground_alt + 10.0):
                        start_i = k + 1
                        break
                takeoff_idx = start_i
                break

    if takeoff_idx is not None and takeoff_idx > 0:
        flight_df = df.iloc[takeoff_idx:].copy()
        flight_df['time_sec'] = (flight_df['timestamp_ms'] - flight_df['timestamp_ms'].iloc[0]) / 1000.0
        meta = {
            "status": "takeoff_detected",
            "takeoff_detected": True,
            "takeoff_idx": int(takeoff_idx),
            "takeoff_time_s": round(float(df['time_sec'].iloc[takeoff_idx]), 1),
            "ground_alt_cm": round(ground_alt, 1),
            "takeoff_alt_cm": round(float(df['alt_cm'].iloc[takeoff_idx]), 1),
            "excluded_points": int(takeoff_idx),
            "message": f"Takeoff terdeteksi di T={df['time_sec'].iloc[takeoff_idx]:.1f}s ({takeoff_idx} titik darat diabaikan)"
        }
        return flight_df, meta

    return df.copy(), {
        "status": "bench_test",
        "takeoff_detected": False,
        "takeoff_idx": 0,
        "excluded_points": 0,
        "takeoff_time_s": 0.0,
        "message": "Tidak ada kenaikan altitude terdeteksi (Bench test / Meja)"
    }


# ─────────────────────────────────────────────────────────────────────────────
#  Sensor Dropout Continuity Prediction
# ─────────────────────────────────────────────────────────────────────────────
def handle_sensor_dropout(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """
    Handles rangefinder dropouts (loss of echo / dist_cm <= 0) during flight.
    Instead of dropping the row, predicts dist_cm via continuity from previous valid reading.
    Recalculates canopy height to avoid false DENSE spikes.
    Flags rows with is_predicted = True.
    """
    df = df.copy()
    is_dropout = (df['dist_cm'] <= 0)
    df['is_predicted'] = is_dropout
    df['raw_dist_cm'] = df['dist_cm'].copy()

    # Predict missing distance via forward-fill / backward-fill continuity
    predicted_dist = df['dist_cm'].replace(0, np.nan).ffill().bfill().fillna(df['alt_cm'])
    df['dist_cm'] = predicted_dist.round(1)

    # Recalculate canopy height for predicted rows
    if is_dropout.any():
        df.loc[is_dropout, 'canopy_h_cm'] = (
            df.loc[is_dropout, 'alt_cm'] - df.loc[is_dropout, 'dist_cm']
        ).clip(lower=0.0).round(1)

        # If computed canopy height is below threshold (5cm), reset false DENSE
        small_canopy = is_dropout & (df['canopy_h_cm'] < 5.0)
        df.loc[small_canopy, 'density_class'] = 0
        df.loc[small_canopy, 'density_name'] = 'NONE'
        df.loc[small_canopy, 'pwm_duty'] = 0
        df.loc[small_canopy, 'vcs'] = df.loc[small_canopy, 'vcs'].clip(upper=0.10)

    dropout_count = int(is_dropout.sum())
    meta = {
        "dropout_count": dropout_count,
        "dropout_pct": round(dropout_count / len(df) * 100, 1) if len(df) > 0 else 0.0,
        "has_dropouts": dropout_count > 0
    }
    return df, meta


# ─────────────────────────────────────────────────────────────────────────────
#  Prescription Grid Computation
# ─────────────────────────────────────────────────────────────────────────────
def compute_prescription_grid_data(valid_df: pd.DataFrame,
                                   grid_res: float = 0.000025) -> pd.DataFrame:
    """Aggregate sensor readings into spatial grid zones with spray prescriptions."""
    df = valid_df.copy()
    df['grid_lat'] = (df['lat_deg'] / grid_res).round() * grid_res
    df['grid_lon'] = (df['lon_deg'] / grid_res).round() * grid_res

    def aggregate_zone(g):
        total = len(g)
        canopy_count = int((g['density_class'] > 0).sum())
        dense_count  = int((g['density_class'] == 3).sum())
        med_count    = int((g['density_class'] == 2).sum())
        sparse_count = int((g['density_class'] == 1).sum())
        canopy_pct   = canopy_count / total * 100.0 if total > 0 else 0.0
        avg_vcs = float(g['vcs'].mean())
        max_vcs = float(g['vcs'].max())
        avg_h   = float(g['canopy_h_cm'].mean())
        avg_alt = float(g['alt_cm'].mean())

        if dense_count >= 2 or max_vcs >= 0.75 or canopy_pct >= 25.0:
            prescribed_class, pwm, color = 'DENSE',  CONFIG.pwm_dense, '#ef4444'
        elif med_count >= 1 or max_vcs >= 0.50 or canopy_pct >= 12.0:
            prescribed_class, pwm, color = 'MEDIUM', CONFIG.pwm_medium, '#f59e0b'
        elif sparse_count >= 1 or max_vcs >= 0.20 or canopy_pct > 0.0:
            prescribed_class, pwm, color = 'SPARSE', CONFIG.pwm_sparse,  '#22c55e'
        else:
            prescribed_class, pwm, color = 'NONE',   CONFIG.pwm_none,   '#38bdf8'

        dosage = (pwm / CONFIG.pwm_dense) * 250.0   # L/Ha relative to calibrated dense rate

        return pd.Series({
            'total_samples':          total,
            'canopy_samples':         canopy_count,
            'dense_samples':          dense_count,
            'canopy_coverage_pct':    round(canopy_pct, 1),
            'avg_vcs':                round(avg_vcs, 3),
            'max_vcs':                round(max_vcs, 3),
            'avg_canopy_h_cm':        round(avg_h, 1),
            'avg_alt_cm':             round(avg_alt, 1),
            'prescribed_class':       prescribed_class,
            'recommended_pwm':        pwm,
            'color':                  color,
            'estimated_dosage_l_ha':  round(dosage, 1),
        })

    grid_summary = (df.groupby(['grid_lat', 'grid_lon'])
                      .apply(aggregate_zone, include_groups=False)
                      .reset_index())
    return grid_summary


# ─────────────────────────────────────────────────────────────────────────────
#  Folium Map with Deep Zoom (Level 1-24) & Dropout Prediction Layers
# ─────────────────────────────────────────────────────────────────────────────
def generate_map_html_string(
    df: pd.DataFrame,
    takeoff_meta: dict | None = None,
    dropout_meta: dict | None = None
) -> tuple[str, dict]:
    """
    Build full Folium satellite map with deep zoom (level 1-24) and return (html_string, map_meta).
    Includes Fullscreen, MousePosition, and distinct purple markers for predicted sensor dropouts.
    """
    valid_gps = df[(df['lat_deg'].abs() > 0.001) & (df['lon_deg'].abs() > 0.001)].copy()

    is_simulated = False
    if len(valid_gps) == 0:
        is_simulated = True
        valid_gps = df.copy()
        base_lat, base_lon = -7.956550, 112.611000
        valid_gps['lat_deg'] = (base_lat
                                + valid_gps['time_sec'] * 0.000005
                                + np.sin(valid_gps['time_sec'] * 0.05) * 0.00003)
        valid_gps['lon_deg'] = (base_lon
                                + valid_gps['time_sec'] * 0.000004
                                + np.cos(valid_gps['time_sec'] * 0.05) * 0.00002)

    min_lat = valid_gps['lat_deg'].min()
    max_lat = valid_gps['lat_deg'].max()
    min_lon = valid_gps['lon_deg'].min()
    max_lon = valid_gps['lon_deg'].max()
    center_lat = (min_lat + max_lat) / 2.0
    center_lon = (min_lon + max_lon) / 2.0

    # Initialize map with max_zoom=24 to enable centimeter-level deep zoom
    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=19,
        min_zoom=1,
        max_zoom=24,
        tiles=None,
        control_scale=True,
        prefer_canvas=True
    )

    # High-resolution tile layers with max_native_zoom to allow seamless oversampling up to zoom 24
    folium.TileLayer(
        tiles='https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}',
        attr='Google Satellite Hybrid',
        name='🛰️ Google Satellite Hybrid (Rekomendasi)',
        max_zoom=24,
        max_native_zoom=20,
        subdomains=['mt0', 'mt1', 'mt2', 'mt3']
    ).add_to(m)

    folium.TileLayer(
        tiles='https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}',
        attr='Google Satellite Pure',
        name='🛰️ Google Satellite (Foto Polos)',
        max_zoom=24,
        max_native_zoom=20,
        subdomains=['mt0', 'mt1', 'mt2', 'mt3']
    ).add_to(m)

    folium.TileLayer(
        tiles='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
        attr='Esri World Imagery',
        name='🌍 Esri Satellite Imagery',
        max_zoom=24,
        max_native_zoom=19
    ).add_to(m)

    folium.TileLayer(
        tiles='OpenStreetMap',
        name='🗺️ OpenStreetMap',
        max_zoom=24,
        max_native_zoom=19
    ).add_to(m)

    # Interactive plugins: Fullscreen & MousePosition
    Fullscreen(position='topleft', title='Layar Penuh (Fullscreen)', title_cancel='Keluar Layar Penuh').add_to(m)
    MousePosition(position='bottomright', separator=' | ', prefix='GPS: ', num_digits=6).add_to(m)

    # Flight trajectory PolyLine
    track_coords = valid_gps[['lat_deg', 'lon_deg']].values.tolist()
    folium.PolyLine(
        locations=track_coords, color='#38bdf8',
        weight=2.5, opacity=0.7, dash_array='5, 5',
        tooltip='Lintasan Penerbangan Drone / Sensor'
    ).add_to(m)

    # Start / End markers
    start_pt, end_pt = valid_gps.iloc[0], valid_gps.iloc[-1]
    folium.Marker(
        location=[start_pt['lat_deg'], start_pt['lon_deg']],
        popup=f"<b>🚀 MULAI TERBANG (TAKEOFF)</b><br>T={start_pt['time_sec']:.1f}s | Alt={start_pt['alt_cm']}cm",
        tooltip='Titik Lepas Landas (Takeoff)',
        icon=folium.Icon(color='green', icon='play', prefix='fa')
    ).add_to(m)
    folium.Marker(
        location=[end_pt['lat_deg'], end_pt['lon_deg']],
        popup=f"<b>🏁 TITIK AKHIR SURVEY</b><br>T={end_pt['time_sec']:.1f}s | Alt={end_pt['alt_cm']}cm",
        tooltip='Titik Akhir Survey',
        icon=folium.Icon(color='red', icon='flag-checkered', prefix='fa')
    ).add_to(m)

    # HeatMap layer (VCS intensity)
    heat_data = [[r['lat_deg'], r['lon_deg'], max(0.05, float(r['vcs']))]
                 for _, r in valid_gps.iterrows()]
    gradient = {0.2: '#0055ff', 0.4: '#00e5ff', 0.6: '#00ff66', 0.8: '#ffbb00', 1.0: '#ff0033'}
    HeatMap(heat_data, radius=18, blur=12, min_opacity=0.35,
            gradient=gradient,
            name='🔥 Heatmap Kerapatan Kanopi (VCS Layer)').add_to(m)

    # Prescription grid rectangles
    grid_res  = 0.000025
    half_grid = grid_res / 2.0
    grid_data = compute_prescription_grid_data(valid_gps, grid_res)
    grid_group = folium.FeatureGroup(name='🗺️ Zona Preskripsi Semprot (Variable Rate Grid)').add_to(m)

    for _, g in grid_data.iterrows():
        fill_op = 0.55 if g['recommended_pwm'] > 0 else 0.15
        popup_html = f"""
        <div style="font-family:'Segoe UI',Arial,sans-serif;min-width:220px;font-size:13px;color:#1e293b;">
          <div style="background:{g['color']};color:white;padding:6px 10px;border-radius:4px;margin-bottom:8px;font-weight:bold;">
            🎯 ZONA PRESKRIPSI: {g['prescribed_class']}
          </div>
          <table style="width:100%;border-collapse:collapse;font-size:12px;">
            <tr><td style="color:#64748b;">Nozzle Spray:</td><td><b>PWM {g['recommended_pwm']} / 255</b></td></tr>
            <tr><td style="color:#64748b;">Dosis Estimasi:</td><td><b>{g['estimated_dosage_l_ha']} L/Ha</b></td></tr>
            <tr><td style="color:#64748b;">Skor VCS Rata2:</td><td><b>{g['avg_vcs']:.3f}</b></td></tr>
            <tr><td style="color:#64748b;">Skor VCS Maks:</td><td><b>{g['max_vcs']:.3f}</b></td></tr>
            <tr><td style="color:#64748b;">Cakupan Kanopi:</td><td><b>{g['canopy_coverage_pct']}%</b></td></tr>
            <tr><td style="color:#64748b;">Pusat Grid:</td><td><code>{g['grid_lat']:.6f}, {g['grid_lon']:.6f}</code></td></tr>
          </table>
        </div>"""
        folium.Rectangle(
            bounds=[[g['grid_lat'] - half_grid, g['grid_lon'] - half_grid],
                    [g['grid_lat'] + half_grid, g['grid_lon'] + half_grid]],
            color=g['color'], weight=1.5, fill=True,
            fill_color=g['color'], fill_opacity=fill_op,
            tooltip=f"Zona {g['prescribed_class']} (PWM {g['recommended_pwm']})",
            popup=folium.Popup(popup_html, max_width=300)
        ).add_to(grid_group)

    # Canopy point markers (Normal valid detections)
    color_map = {0: '#38bdf8', 1: '#22c55e', 2: '#f59e0b', 3: '#ef4444'}
    canopy_detected = valid_gps[
        ((valid_gps['density_class'] > 0) | (valid_gps['vcs'] > 0.15)) &
        (~valid_gps.get('is_predicted', pd.Series([False]*len(valid_gps))))
    ]
    canopy_group = folium.FeatureGroup(name='🌿 Titik Deteksi Kanopi Valid (VCS > 0)').add_to(m)
    for _, row in canopy_detected.iterrows():
        color = color_map.get(int(row['density_class']), '#ef4444')
        popup_html = f"""
        <div style="font-family:'Segoe UI',Arial,sans-serif;min-width:200px;font-size:13px;">
          <div style="background:{color};color:white;padding:6px 10px;border-radius:4px;margin-bottom:8px;font-weight:bold;">
            🌿 {row['density_name']} (PWM {row['pwm_duty']})
          </div>
          <table style="width:100%;border-collapse:collapse;font-size:12px;">
            <tr><td style="color:#64748b;">Skor VCS:</td><td><b>{row['vcs']:.3f}</b></td></tr>
            <tr><td style="color:#64748b;">Tinggi Kanopi:</td><td><b>{row['canopy_h_cm']:.1f} cm</b></td></tr>
            <tr><td style="color:#64748b;">Jarak LiDAR:</td><td><b>{row['dist_cm']} cm</b></td></tr>
            <tr><td style="color:#64748b;">Alt Drone:</td><td><b>{row['alt_cm']} cm</b></td></tr>
            <tr><td style="color:#64748b;">Waktu:</td><td>Detik ke-<b>{row['time_sec']:.1f}</b></td></tr>
          </table>
        </div>"""
        folium.CircleMarker(
            location=[row['lat_deg'], row['lon_deg']],
            radius=6.5, color='#ffffff', weight=1.5,
            fill=True, fill_color=color, fill_opacity=0.95,
            tooltip=f"{row['density_name']} (VCS {row['vcs']:.2f})",
            popup=folium.Popup(popup_html, max_width=300)
        ).add_to(canopy_group)

    # Predicted / Dropout points group (Distinct Purple Color #a855f7)
    dropout_pts = valid_gps[valid_gps['is_predicted']] if 'is_predicted' in valid_gps.columns else pd.DataFrame()
    if len(dropout_pts) > 0:
        dropout_group = folium.FeatureGroup(name=f'🔮 Titik Prediksi Sensor Dropout ({len(dropout_pts)} titik)', show=True).add_to(m)
        for _, row in dropout_pts.iterrows():
            raw_d = row.get('raw_dist_cm', 0)
            popup_html = f"""
            <div style="font-family:'Segoe UI',Arial,sans-serif;min-width:230px;font-size:13px;color:#1e293b;">
              <div style="background:#a855f7;color:white;padding:6px 10px;border-radius:4px;margin-bottom:8px;font-weight:bold;">
                🔮 SENSOR DROPOUT (NILAI PREDIKSI)
              </div>
              <table style="width:100%;border-collapse:collapse;font-size:12px;">
                <tr><td style="color:#64748b;padding:2px 0;">Status Sensor:</td><td><b style="color:#dc2626;">Loss of Echo (Raw: {raw_d} cm)</b></td></tr>
                <tr><td style="color:#64748b;padding:2px 0;">Jarak Prediksi:</td><td><b>{row['dist_cm']:.1f} cm</b> (kontinuitas)</td></tr>
                <tr><td style="color:#64748b;padding:2px 0;">Tinggi Kanopi:</td><td><b>{row['canopy_h_cm']:.1f} cm</b></td></tr>
                <tr><td style="color:#64748b;padding:2px 0;">Ketinggian Drone:</td><td><b>{row['alt_cm']} cm</b></td></tr>
                <tr><td style="color:#64748b;padding:2px 0;">Skor VCS:</td><td><b>{row['vcs']:.3f}</b> ({row['density_name']})</td></tr>
                <tr><td style="color:#64748b;padding:2px 0;">Waktu:</td><td>Detik ke-<b>{row['time_sec']:.1f}</b></td></tr>
                <tr><td style="color:#64748b;padding:2px 0;">GPS:</td><td><code>{row['lat_deg']:.6f}, {row['lon_deg']:.6f}</code></td></tr>
              </table>
            </div>"""
            folium.CircleMarker(
                location=[row['lat_deg'], row['lon_deg']],
                radius=6.0,
                color='#581c87', # Deep purple border
                weight=2.0,
                fill=True,
                fill_color='#a855f7', # Vibrant neon purple
                fill_opacity=0.9,
                tooltip=f"🔮 PREDIKSI (Raw: {raw_d}cm -> Est: {row['dist_cm']:.0f}cm)",
                popup=folium.Popup(popup_html, max_width=320)
            ).add_to(dropout_group)

    # Survey trail (downsampled)
    trail_group = folium.FeatureGroup(name='📍 Semua Titik Lintasan (Downsampled)',
                                      show=False).add_to(m)
    step = max(1, len(valid_gps) // 500)
    for _, row in valid_gps.iloc[::step].iterrows():
        folium.CircleMarker(
            location=[row['lat_deg'], row['lon_deg']],
            radius=3, color='#64748b', weight=0.5,
            fill=True, fill_color='#94a3b8', fill_opacity=0.6,
            tooltip=f"T={row['time_sec']:.0f}s | Alt={row['alt_cm']}cm | VCS={row['vcs']:.2f}"
        ).add_to(trail_group)

    # HUD Legend
    total_pts   = len(valid_gps)
    canopy_pts  = len(canopy_detected)
    num_dropouts = len(dropout_pts)
    duration_min = valid_gps['time_sec'].max() / 60.0
    area_m_ns = (max_lat - min_lat) * 111_000
    area_m_ew = (max_lon - min_lon) * 111_000 * math.cos(math.radians(center_lat))
    sim_badge = '⚠️ SIMULATED GPS' if is_simulated else '✅ GPS RIIL'

    takeoff_line = ""
    if takeoff_meta and takeoff_meta.get('takeoff_detected'):
        takeoff_line = f"<div>🛫 Takeoff: <b>T={takeoff_meta['takeoff_time_s']}s</b> ({takeoff_meta['excluded_points']} titik darat diabaikan)</div>"

    dropout_line = ""
    if num_dropouts > 0:
        dropout_line = f"<div>🔮 Sensor Dropout: <b>{num_dropouts} titik</b> (Prediksi)</div>"

    hud_html = f"""
    <div style="position:fixed;bottom:25px;left:25px;width:315px;
                background:rgba(15,23,42,0.92);backdrop-filter:blur(10px);
                z-index:9999;font-size:12px;color:#f8fafc;padding:16px;
                border-radius:12px;border:1px solid rgba(255,255,255,0.15);
                box-shadow:0 10px 30px rgba(0,0,0,0.6);font-family:'Segoe UI',sans-serif;">
      <div style="display:flex;align-items:center;justify-content:space-between;
                  border-bottom:1px solid #334155;padding-bottom:8px;margin-bottom:10px;">
        <b style="color:#38bdf8;font-size:14px;">🌿 VARIO Map Summary</b>
        <span style="background:#0284c7;color:white;padding:2px 8px;border-radius:4px;font-size:10px;font-weight:bold;">{sim_badge}</span>
      </div>
      <div style="line-height:1.8;margin-bottom:10px;">
        {takeoff_line}
        <div>⏱️ Durasi Terbang: <b>{duration_min:.1f} Menit</b></div>
        <div>📍 Titik Terbang: <b>{total_pts:,}</b></div>
        <div>🌱 Kanopi Valid: <b>{canopy_pts:,} ({canopy_pts/max(total_pts,1)*100:.1f}%)</b></div>
        {dropout_line}
        <div>🎯 Zona Grid: <b>{len(grid_data)} sel</b></div>
        <div>📐 Area: <b>~{area_m_ns:.1f}m × {area_m_ew:.1f}m</b></div>
      </div>
      <div style="border-top:1px solid #334155;padding-top:8px;">
        <b style="color:#94a3b8;font-size:11px;text-transform:uppercase;">Legenda Visualisasi</b>
        <div style="margin-top:6px;display:grid;grid-template-columns:1fr 1fr;gap:4px;">
          <div><span style="background:#ef4444;width:10px;height:10px;display:inline-block;border-radius:50%;"></span> <b>DENSE</b> {CONFIG.pwm_dense} PWM</div>
          <div><span style="background:#f59e0b;width:10px;height:10px;display:inline-block;border-radius:50%;"></span> <b>MEDIUM</b> {CONFIG.pwm_medium} PWM</div>
          <div><span style="background:#22c55e;width:10px;height:10px;display:inline-block;border-radius:50%;"></span> <b>SPARSE</b> {CONFIG.pwm_sparse} PWM</div>
          <div><span style="background:#38bdf8;width:10px;height:10px;display:inline-block;border-radius:50%;"></span> <b>NONE</b> {CONFIG.pwm_none} PWM</div>
          <div style="grid-column: span 2;"><span style="background:#a855f7;width:10px;height:10px;display:inline-block;border-radius:50%;border:1px solid white;"></span> <b>UNGU</b>: Sensor Dropout (Prediksi)</div>
        </div>
      </div>
    </div>"""
    m.get_root().html.add_child(folium.Element(hud_html))
    m.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]], padding=(30, 30))
    folium.LayerControl(position='topright', collapsed=False).add_to(m)

    map_meta = {
        'total_pts':      total_pts,
        'canopy_pts':     canopy_pts,
        'dropout_pts':    num_dropouts,
        'grid_zones':     len(grid_data),
        'duration_min':   round(duration_min, 1),
        'area_ns_m':      round(area_m_ns, 1),
        'area_ew_m':      round(area_m_ew, 1),
        'is_simulated':   is_simulated,
    }
    return m.get_root().render(), map_meta


# ─────────────────────────────────────────────────────────────────────────────
#  Profile PNG — returns bytes (no file write)
# ─────────────────────────────────────────────────────────────────────────────
def generate_profile_png_bytes(df: pd.DataFrame) -> bytes:
    """
    Renders 3-panel profile heatmap as PNG in memory and returns bytes.
    Styled with dark theme to match web UI.
    """
    fig, axes = plt.subplots(3, 1, figsize=(14, 9), sharex=True,
                             gridspec_kw={'height_ratios': [2.2, 2.2, 1.2]})
    fig.patch.set_facecolor('#0b1120')

    time = df['time_sec']

    # Panel 1: Alt, Distance & Canopy Height
    ax1 = axes[0]
    ax1.set_facecolor('#0f172a')
    ax1.plot(time, df['alt_cm'], label='Drone Alt (cm)',
             color='#a855f7', lw=1.5, alpha=0.7)
    ax1.plot(time, df['dist_cm'], label='LiDAR Dist (cm)',
             color='#38bdf8', lw=1.8)
    ax1.plot(time, df['canopy_h_cm'], label='Canopy Height (cm)',
             color='#22c55e', lw=2, linestyle='--')
    ax1.set_ylabel('Distance / Alt (cm)', fontsize=10, color='#cbd5e1')
    ax1.set_title('Sensor Distance, Drone Altitude & Canopy Height',
                  fontsize=11, fontweight='bold', color='#f1f5f9')
    ax1.tick_params(colors='#94a3b8')
    ax1.grid(True, alpha=0.2, color='#334155')
    leg = ax1.legend(loc='upper right', facecolor='#1e293b', edgecolor='#334155')
    for t in leg.get_texts(): t.set_color('#cbd5e1')

    # Panel 2: VCS Score & Sigma
    ax2 = axes[1]
    ax2.set_facecolor('#0f172a')
    ax2.plot(time, df['vcs'], label='VCS Score (0-1)', color='#ef4444', lw=2)
    ax2.plot(time, df['sigma'] / 10.0, label=r'Texture $\sigma/10$',
             color='#f59e0b', lw=1.5, linestyle=':')
    ax2.axhline(0.25, color='#94a3b8', linestyle='--', alpha=0.5, label='SPARSE (0.25)')
    ax2.axhline(0.50, color='#3b82f6', linestyle='--', alpha=0.5, label='MEDIUM (0.50)')
    ax2.axhline(0.75, color='#10b981', linestyle='--', alpha=0.5, label='DENSE (0.75)')
    ax2.set_ylabel('VCS Metric (0-1)', fontsize=10, color='#cbd5e1')
    ax2.set_ylim(-0.05, 1.05)
    ax2.set_title('Variable Canopy Score (VCS) & Texture Variance',
                  fontsize=11, fontweight='bold', color='#f1f5f9')
    ax2.tick_params(colors='#94a3b8')
    ax2.grid(True, alpha=0.2, color='#334155')
    leg2 = ax2.legend(loc='upper right', facecolor='#1e293b', edgecolor='#334155')
    for t in leg2.get_texts(): t.set_color('#cbd5e1')

    # Panel 3: Strip Heatmap
    ax3 = axes[2]
    ax3.set_facecolor('#0f172a')
    heatmap_data = df['vcs'].values.reshape(1, -1)
    extent = [time.iloc[0], time.iloc[-1], 0, 1]
    cmap = plt.get_cmap('turbo')
    im = ax3.imshow(heatmap_data, aspect='auto', cmap=cmap,
                    extent=extent, vmin=0, vmax=1)
    ax3.set_yticks([])
    ax3.set_xlabel('Flight Elapsed Time (seconds)', fontsize=11, color='#cbd5e1')
    ax3.set_title('VCS Canopy Intensity Heatmap Strip',
                  fontsize=11, fontweight='bold', color='#f1f5f9')
    ax3.tick_params(colors='#94a3b8')
    cbar = fig.colorbar(im, ax=ax3, orientation='horizontal', pad=0.5, shrink=0.6)
    cbar.set_label('Canopy Density (0: None → 1: Dense)', fontsize=10, color='#cbd5e1')
    cbar.ax.tick_params(colors='#94a3b8')

    plt.tight_layout()
    buf = io.BytesIO()
    plt.savefig(buf, format='png', dpi=180, bbox_inches='tight', facecolor='#0b1120')
    plt.close(fig)
    buf.seek(0)
    return buf.read()


# ─────────────────────────────────────────────────────────────────────────────
#  Main entry point: process_csv()
# ─────────────────────────────────────────────────────────────────────────────
def process_csv(csv_bytes: bytes) -> str:
    """
    Full pipeline:
    1. Load and normalise CSV.
    2. Filter pre-takeoff points (accumulated gradual climb detection).
    3. Handle sensor dropouts with continuity prediction.
    4. Compute spatial grid, interactive satellite map with deep zoom (level 1-24),
       profile PNG, and statistics.
    Returns session_id string.
    """
    raw_df = load_and_preprocess(csv_bytes)
    total_raw_pts = len(raw_df)

    # 1. Detect takeoff & filter pre-flight ground points
    flight_df, takeoff_meta = detect_takeoff_accumulated(raw_df)

    # 2. Predict missing sensor readings (dropouts) during flight
    processed_df, dropout_meta = handle_sensor_dropout(flight_df)

    df = processed_df
    total_pts   = len(df)
    valid_gps   = df[(df['lat_deg'].abs() > 0.001) & (df['lon_deg'].abs() > 0.001)]
    has_gps     = len(valid_gps) > 0
    canopy_pts  = int((df['density_class'] > 0).sum())
    canopy_pct  = round(canopy_pts / total_pts * 100, 1) if total_pts > 0 else 0.0
    avg_dist    = round(float(df['dist_cm'].mean()), 1)
    max_vcs     = round(float(df['vcs'].max()), 3)
    avg_vcs     = round(float(df['vcs'].mean()), 3)
    duration_s  = round(float(df['time_sec'].max()), 1)

    # Chemical saving vs uniform full-rate spray
    total_pwm_actual = df['pwm_duty'].sum()
    total_pwm_flat   = total_pts * CONFIG.pwm_dense
    chemical_saved   = round(
        float((total_pwm_flat - total_pwm_actual) / total_pwm_flat * 100), 1
    ) if total_pwm_flat > 0 else 0.0

    # Density class counts
    counts = df['density_name'].value_counts()
    density_counts = {
        'NONE':   int(counts.get('NONE',   0)),
        'SPARSE': int(counts.get('SPARSE', 0)),
        'MEDIUM': int(counts.get('MEDIUM', 0)),
        'DENSE':  int(counts.get('DENSE',  0)),
    }

    # Timeseries downsampled (max 800 points for smooth rendering)
    step = max(1, len(df) // 800)
    ds = df.iloc[::step]
    timeseries = {
        'timestamps':  ds['time_sec'].round(1).tolist(),
        'vcs':         ds['vcs'].round(3).tolist(),
        'canopy_h':    ds['canopy_h_cm'].round(1).tolist(),
        'dist':        ds['dist_cm'].round(1).tolist(),
        'alt':         ds['alt_cm'].round(1).tolist(),
        'sigma':       ds['sigma'].round(2).tolist(),
        'pwm':         ds['pwm_duty'].tolist(),
        'is_predicted': ds.get('is_predicted', pd.Series([False]*len(ds))).tolist(),
    }

    # Hotspots table (top 30)
    hotspots_df = (df[df['density_class'] > 0]
                   .sort_values('vcs', ascending=False)
                   .head(30))
    hotspots = hotspots_df[[
        'time_sec', 'density_name', 'density_class', 'vcs',
        'canopy_h_cm', 'dist_cm', 'alt_cm', 'sigma',
        'pwm_duty', 'lat_deg', 'lon_deg',
    ]].round(3).to_dict(orient='records')

    # Prescription grid CSV (string)
    grid_df = compute_prescription_grid_data(
        valid_gps if has_gps else df, grid_res=0.000025
    )
    prescription_csv = grid_df.to_csv(index=False)

    # Folium map HTML string with deep zoom
    map_html, map_meta = generate_map_html_string(df, takeoff_meta, dropout_meta)

    # Profile PNG bytes
    profile_png = generate_profile_png_bytes(df)

    session_id = str(uuid.uuid4())
    _store_session(session_id, {
        'session_id':       session_id,
        'has_gps':          has_gps,
        'takeoff_meta':     takeoff_meta,
        'dropout_meta':     dropout_meta,
        'summary': {
            'total_pts':        total_pts,
            'total_raw_pts':    total_raw_pts,
            'excluded_pts':     takeoff_meta.get('excluded_points', 0),
            'canopy_pts':       canopy_pts,
            'canopy_pct':       canopy_pct,
            'dropout_pts':      dropout_meta.get('dropout_count', 0),
            'dropout_pct':      dropout_meta.get('dropout_pct', 0.0),
            'avg_dist_cm':      avg_dist,
            'max_vcs':          max_vcs,
            'avg_vcs':          avg_vcs,
            'duration_s':       duration_s,
            'chemical_saved':   chemical_saved,
        },
        'density_counts':   density_counts,
        'timeseries':       timeseries,
        'hotspots':         hotspots,
        'map_meta':         map_meta,
        'map_html':         map_html,
        'profile_png':      profile_png,      # bytes
        'prescription_csv': prescription_csv, # string
    })
    return session_id
