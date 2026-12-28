<div align="center">

# VARIO

**Variable-Rate Precision Spray Drone System**

*Decoupled Flight & Spray architecture combining a custom MAVLink v1/v2 ESP32 WROOM-32 payload controller, physical canopy scoring (VCS), speed-compensated nozzle delay queuing, and a Flask + Folium geospatial analytics platform.*

[![ESP32](https://img.shields.io/badge/MCU-ESP32_WROOM--32-E7352C?style=flat-square&logo=espressif&logoColor=white)](esp32/VARIO_ESP32)
[![MAVLink](https://img.shields.io/badge/Protocol-MAVLink_v1%2Fv2-0F766E?style=flat-square)](esp32/VARIO_ESP32/src/mavlink/mavlink_receiver.cpp)
[![Python 3](https://img.shields.io/badge/Python-3-3776AB?style=flat-square&logo=python&logoColor=white)](python)
[![Flask](https://img.shields.io/badge/Backend-Flask_3-111827?style=flat-square&logo=flask&logoColor=white)](python/app.py)
[![pytest](https://img.shields.io/badge/Tests-24_passed-22C55E?style=flat-square&logo=pytest&logoColor=white)](python/tests)

[System Architecture](#architecture) · [Tech Stack](#tech-stack) · [Design Tokens](DESIGN.md) · [ESP32 Firmware](#esp32-firmware) · [Web & Data Pipeline](#web--data-pipeline) · [Quick Start](#quick-start) · [Validation Status](#validation-status)

</div>

---

## Overview

**VARIO** is a variable-rate agricultural spraying software stack engineered for rice-crop (*padi*) drones. It evaluates crop canopy height and coverage in real time using downward LiDAR telemetry and dynamically modulates pump PWM duty cycle — shutting off completely over bare-soil planting gaps (*celah tanah*) to reduce chemical waste.

For safety and modularity, the system strictly separates **flight control** from **payload actuation**: the **ESP32** acts solely as a MAVLink telemetry consumer (plus `STATUSTEXT` alerts to the GCS) and cannot send flight-control overrides to the autopilot.

## Architecture

![VARIO System Architecture](docs/images/vario-architecture-v2.png)

## Tech Stack

![VARIO Hardware & Software Stack](docs/images/vario-tech-stack-v2.png)

| Layer | Technologies |
| :--- | :--- |
| **Embedded Firmware** | C++ / Arduino (ESP32 Core 3.x `ledcAttach`), ESP32 WROOM-32 (240 MHz), SPI MicroSD (`SD.h`), LEDC 8-bit PWM (1 kHz) |
| **Telemetry & Protocol** | Zero-dependency custom **MAVLink v1/v2** state-machine parser & sender (`X.25 CRC-16` + `CRC_EXTRA`), `HEARTBEAT`, `GLOBAL_POSITION_INT`, `VFR_HUD`, `DISTANCE_SENSOR`, `COMMAND_LONG`, `REQUEST_DATA_STREAM`, `STATUSTEXT` |
| **Hardware Target** | Cube Orange+ (ArduPilot), MatekSys 3901-L0X (VL53L0X LiDAR + PMW3901 optical flow), Taffware 12V 70 PSI pump via MOSFET driver |
| **Backend & Processing** | Python 3, Flask 3.x, Flask-CORS, NumPy, Pandas, Matplotlib (`Agg` headless backend), Folium (`HeatMap`, `Fullscreen`, `MousePosition`) |
| **Web Frontend & Viz** | Vanilla HTML5 / CSS3 / ES6 JavaScript, Chart.js 4.4.0, embedded satellite map iframe, standalone HTML5 algorithm visualizer (`docs/vario_algorithm_animation.html`) |
| **Testing** | `pytest` regression suite (**24 passed**), ESP32 `micros()` latency benchmark module (`diagnostics/benchmark.cpp`) |

## ESP32 Firmware

Located in [`esp32/VARIO_ESP32/`](esp32/VARIO_ESP32), with [`vario_config.h`](esp32/VARIO_ESP32/vario_config.h) as the single source of truth for calibration, benchmark settings, and pins.

### Core Algorithms & Safety

- **Zero-dependency MAVLink v1/v2 Parser:** Handles frame sync (`0xFE` / `0xFD`), MAVLink 2 signature skipping, CRC validation, active stream requests (`MAV_CMD_SET_MESSAGE_INTERVAL` @ 25 Hz for `DISTANCE_SENSOR`, 10 Hz for `GLOBAL_POSITION_INT`/`VFR_HUD`), and GCS heartbeat filtering (`MAV_TYPE_GCS` ignored so Mission Planner never overwrites the FC `armed` state).
- **Physical Canopy Scoring (VCS):** Uses a **10-sample FIFO sliding window** at 25 Hz combining **P90 canopy height (45%)** and **canopy coverage % (55%)**. Range variance and optical-flow variance are logged for diagnostics only so flat dense canopies are not misclassified as bare soil.
- **Ground-Gap Cutoff:** Tracks consecutive readings below `7.0 cm`; `3` consecutive ground hits force **PWM 0** to avoid spraying bare soil gaps between rice clumps.
- **Speed-Compensated Spray Queue:** A 32-slot circular ring buffer delays each spray decision by `SENSOR_TO_NOZZLE_DISTANCE_M (0.30 m) / groundspeed` (clamped `20–1000 ms`, fallback `150 ms`), skipping enqueue in `REALTIME` if groundspeed `< 0.30 m/s`.
- **Fail-Closed Safety Interlocks:** `safety_check_can_spray()` blocks pump actuation when `system_fault` is active, FC is disarmed, heartbeat exceeds `3000 ms`, or — in `MODE_REALTIME` — GPS fix is missing / stale (`> 2000 ms`), `VFR_HUD` exceeds `1000 ms`, or the ground-surface reference map lookup is missing/out of range (`> 3.0 m`).
- **GCS Telemetry Feedback:** Sends color-coded `STATUSTEXT` messages back to Mission Planner (severity `4` warning / yellow for sensor distance & height, severity `3` error / red for classification & PWM decisions, severity `6` info for mode/tare updates).

### Operational Modes (via `/mode.txt` on MicroSD)

| Mode | SD Value | Behavior |
| :--- | :--- | :--- |
| **`MODE_REALTIME`** | `REALTIME` | Adaptive 25 Hz canopy spraying with ground-gap cutoff, fail-closed ground reference, speed-compensated queue, and SD logging |
| **`MODE_MAPPING`** | `MAPPING` / `SCAN` *(default)* | Surveys canopy and logs `/scan_001.csv` with pump locked **OFF** |
| **`MODE_TEST_PUMP`** | `TEST` / `TEST_PUMP` / `VIBRATION` | Cycles pump `5 s ON` (PWM `110`) / `5 s OFF` when armed or airborne (`alt > 30 cm`) for vibration & flow testing |
| **`MODE_WALK_TEST`** | `WALK` / `WALK_TEST` / `BENCH` / `HANDHELD` | Handheld dynamic VCS test `< 200 cm` with auto-tare on arming, peak ground tracking, soft decay lowering, and optional GPS bypass |

### Synchronized Calibration (`vario_config.h` & `python/config.py`)

Calibrated for **rice crop (*padi*)** and a **Taffware 12V 70 PSI** pump (capped near 20 ml/s), synchronized across firmware, processor, heatmaps, web UI, tests, and sample datasets:

| Class | Height Rule (P90) | Coverage Rule | PWM (8-bit) | Target Flow Note |
| :--- | :--- | :--- | :---: | :--- |
| `NONE` | `< 7.0 cm` | or `< 20%` | `0` | `0 ml/s` (bare soil / gap) |
| `SPARSE` | `≥ 7.0 cm` | `≥ 20%` | `65` | `~8 ml/s` (young seedlings) |
| `MEDIUM` | `≥ 25.0 cm` | or `≥ 50%` | `85` | `~14 ml/s` (active tillering) |
| `DENSE` | `≥ 55.0 cm` | **and** `≥ 70%` | `110` | `~20 ml/s` (dense canopy cap) |

### Hardware Pinout (ESP32 WROOM-32)

| Interface | ESP32 Pin | Connection / Notes |
| :--- | :---: | :--- |
| MAVLink RX2 | `GPIO 16` | Cube Orange+ Telemetry TX (`115200` baud) |
| MAVLink TX2 | `GPIO 17` | Cube Orange+ Telemetry RX (`115200` baud) |
| Pump PWM | `GPIO 25` | MOSFET driver gate (`1 kHz`, 8-bit LEDC) |
| SD CS / MOSI / MISO / SCK | `GPIO 5 / 23 / 19 / 18` | MicroSD SPI interface (FAT32) |

## Web & Data Pipeline

### Flask Web Platform ([`python/app.py`](python/app.py))

Drag-and-drop CSV log viewer backed by an in-memory processing engine ([`python/vario_processor.py`](python/vario_processor.py), up to 20 sessions) with pre-takeoff climb filtering, interactive satellite heatmaps, canopy timeline profiles, and exportable prescription grids.

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/` | Serves single-page upload & analytics dashboard (`templates/index.html`) |
| `POST` | `/api/upload` | Accepts `multipart/form-data` CSV (`file`), returns session ID, summary, density counts, timeseries, hotspots, and metadata |
| `GET` | `/api/map/<session_id>` | Serves interactive Folium satellite HTML map (for iframe embed) |
| `GET` | `/api/profile/<session_id>` | Serves Matplotlib profile timeline heatmap PNG |
| `GET` | `/api/prescription/<session_id>` | Downloads generated prescription grid CSV |

### CLI Utilities & Datasets

- [`python/simulate_sensor.py`](python/simulate_sensor.py) — Deterministic synthetic LiDAR + optical flow generator (4 spatially separated classes, includes `ground_surface_rel_cm`).
- [`python/vario_process.py`](python/vario_process.py) — Batch 10-sample window processor producing ESP32-compatible `prescription_map.csv` (`lat`/`lon` scaled by `1e7`).
- [`python/lookup_simulator.py`](python/lookup_simulator.py) — Haversine nearest-neighbor prescription lookup simulator.
- [`python/generate_heatmap.py`](python/generate_heatmap.py) — Standalone CLI generator producing bench/flight profile PNG, interactive HTML dashboard, Folium satellite heatmap, 2D contour PNG, and prescription grid CSV.
- [`docs/vario_algorithm_animation.html`](docs/vario_algorithm_animation.html) — Self-contained interactive algorithm visualization (Windows launcher: [`jalankan_animasi.bat`](jalankan_animasi.bat)).

### Included Datasets & Field Telemetry (`data/`)

![Real Logged Field Data & Prescription Distribution](docs/images/vario-field-data.png)

| Dataset (`data/`) | Rows | Notes |
| :--- | :---: | :--- |
| [`data/scan_001.csv`](data/scan_001.csv) | `3,687` | Recorded ESP32 scan session (`~2,297 s` span; `3,588` rows with GPS coordinates around `-7.9566, 112.6111`) |
| [`data/simulated/sensor_samples.csv`](data/simulated/sensor_samples.csv) | `1,000` | Regenerated synthetic dataset with current `ground_surface_rel_cm` schema |
| [`data/prescription/prescription_map.csv`](data/prescription/prescription_map.csv) | `100` | Regenerated ESP32-compatible prescription map (`PWM 0 / 65 / 85 / 110`, `lat`/`lon × 1e7`) |

## Repository Structure

```text
VARIO/
├── .gitignore
├── DESIGN.md                              # Design tokens, WCAG AA contrast audit & rules
├── README.md                              # Project overview & technical reference
├── STRUKTUR_DIREKTORI.md                  # Detailed module-by-module guide (Bahasa Indonesia)
├── jalankan_animasi.bat                   # Local HTTP launcher for algorithm animation
├── data/
│   ├── scan_001.csv                       # Recorded ESP32 scan log
│   ├── prescription/prescription_map.csv  # Regenerated prescription map output
│   └── simulated/sensor_samples.csv       # Regenerated synthetic sensor dataset
├── docs/
│   ├── DATA_CONTRACT.md                   # MAVLink & CSV schema contract
│   ├── IMPLEMENTATION_CHECKLIST.md        # Hardware & field rollout checklist
│   ├── testing-log.md                     # Test & verification history
│   ├── vario_algorithm_animation.html     # Interactive HTML5 algorithm animation
│   └── images/
│       ├── vario-architecture-v2.png      # Studio drone render + decoupled pipeline (2× retina)
│       ├── vario-tech-stack-v2.png        # Hardware flatlay + software stack matrix (2× retina)
│       └── vario-field-data.png           # Real scan_001.csv & prescription map plots
├── esp32/VARIO_ESP32/
│   ├── VARIO_ESP32.ino                    # Main 4-mode firmware entry point
│   ├── vario_config.h                     # Single source of truth (calibration, pins, benchmark)
│   ├── README_M1.md                       # Milestone 1 archive notes
│   ├── diagnostics/                       # Synced unit tests & micros() latency benchmark
│   └── src/
│       ├── algorithm/                     # feature_extractor & vcs_engine (C++ port)
│       ├── mavlink/                       # Custom MAVLink v1/v2 parser & sender
│       ├── safety/                        # Fail-closed safety interlocks
│       ├── spray/                         # Ring-buffer spray_queue & LEDC pump_controller
│       └── storage/                       # SD card mode loader, prescription & CSV loggers
└── python/
    ├── app.py                             # Flask REST API (FLASK_DEBUG env flag, default false)
    ├── vario_processor.py                 # In-memory CSV processing & Folium/Matplotlib engine
    ├── generate_heatmap.py                # Standalone CLI heatmap & GIS dashboard generator
    ├── config.py                          # Synchronized rice-crop & pump calibration config
    ├── features.py / vcs.py               # Reference window feature extraction & VCS scoring
    ├── prescription.py                    # Haversine nearest-point lookup
    ├── simulate_sensor.py                 # Synthetic dataset generator
    ├── vario_process.py                   # Batch CSV → prescription_map.csv CLI
    ├── lookup_simulator.py                # GPS lookup CLI tester
    ├── requirements.txt
    ├── templates/index.html               # Dashboard UI
    ├── static/{app.js,style.css}          # Frontend logic & styling
    └── tests/                             # pytest regression suite (24 passed)
```

## Quick Start

### 1. Python Environment & Automated Tests

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r python/requirements.txt

# Run regression suite
cd python && python -m pytest -v
```

### 2. Run the Web Analytics Dashboard

```bash
python python/app.py
```

Set `FLASK_DEBUG=true` only during local development. Open `http://localhost:5000` and drag-and-drop `data/scan_001.csv`.

### 3. CLI Pipeline & Heatmaps

```bash
# Regenerate simulated data & ESP32 prescription map
python python/simulate_sensor.py --output data/simulated/sensor_samples.csv
python python/vario_process.py --input data/simulated/sensor_samples.csv --output data/prescription/prescription_map.csv
python python/lookup_simulator.py --map data/prescription/prescription_map.csv

# Generate satellite heatmap, profile PNG, and HTML dashboard
python python/generate_heatmap.py --input data/scan_001.csv --outdir data
```

### 4. Interactive Algorithm Visualization

```bash
python3 -m http.server 8000 --directory docs
```

Open `http://localhost:8000/vario_algorithm_animation.html`.

### 5. ESP32 Firmware

1. Open `esp32/VARIO_ESP32/VARIO_ESP32.ino` in **Arduino IDE** (ESP32 board package **3.x**, required for `ledcAttach`).
2. Review pins and calibration in [`vario_config.h`](esp32/VARIO_ESP32/vario_config.h).
3. Insert a **FAT32 MicroSD** card with `/mode.txt` set to `MAPPING`, `REALTIME`, `WALK_TEST`, or `TEST_PUMP`.
4. Test with the pump disconnected before live actuation; verify wiring (`GPIO16` RX2, `GPIO17` TX2, `GPIO25` MOSFET gate, SPI SD pins).

## Validation Status

| Layer / Check | Status | Evidence |
| :--- | :--- | :--- |
| Python syntax (`py_compile`) | **PASS** | All modules and tests compiled cleanly |
| `pytest` regression suite | **PASS (`24 passed in 0.42s`)** | Synced to `7/25/55 cm` & PWM `0/65/85/110` |
| Synthetic pipeline + GPS lookup | **PASS** | `lookup_simulator.py`: `0 / 65 / 85 / 110 PWM`, `0.000 m` error |
| Ground-reference fail-closed logic | **SYNCED** | `MODE_REALTIME` returns `false` and blocks pump on missing map |
| ESP32 `diagnostics/benchmark.cpp` | **SYNCED** | Updated include paths, 3-arg `classifyVCS`, `BENCHMARK_ITERATIONS` |
| Full hardware / field flight test | **PENDING** | Tracked in [`docs/IMPLEMENTATION_CHECKLIST.md`](docs/IMPLEMENTATION_CHECKLIST.md) |

## Author & License

- **Author:** Fristian Boas (`boasvanjosep`) — [Portfolio](https://portofolio-hazel-pi.vercel.app) · [LinkedIn](https://www.linkedin.com/in/fristian-boas-a2799a357) · [Email](mailto:boasj25@gmail.com)
- **Additional Docs:** See [`STRUKTUR_DIREKTORI.md`](STRUKTUR_DIREKTORI.md) for the detailed Bahasa Indonesia module guide.
- **License:** Not yet specified. Please contact the author before reuse outside educational or reference purposes.
