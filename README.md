<div align="center">

# VARIO

**Variable-Rate Precision Spray Drone System**

*Decoupled Flight & Spray architecture combining a custom MAVLink v1/v2 ESP32 WROOM-32 payload controller, physical canopy scoring (VCS), speed-compensated nozzle delay queuing, and a Flask + Folium geospatial analytics platform.*

[![ESP32](https://img.shields.io/badge/MCU-ESP32_WROOM--32-E7352C?style=flat-square&logo=espressif&logoColor=white)](esp32/VARIO_ESP32)
[![MAVLink](https://img.shields.io/badge/Protocol-MAVLink_v1%2Fv2-0F766E?style=flat-square)](esp32/VARIO_ESP32/src/mavlink/mavlink_receiver.cpp)
[![Python 3](https://img.shields.io/badge/Python-3-3776AB?style=flat-square&logo=python&logoColor=white)](python)
[![Flask](https://img.shields.io/badge/Backend-Flask_3-111827?style=flat-square&logo=flask&logoColor=white)](python/app.py)
[![Folium](https://img.shields.io/badge/GIS-Folium_%2F_Chart.js-22C55E?style=flat-square)](python/vario_processor.py)

[Architecture](#architecture) · [Tech Stack](#tech-stack) · [ESP32 Firmware](#esp32-firmware) · [Web & Data Pipeline](#web--data-pipeline) · [Quick Start](#quick-start) · [Audit Notes](#validation-status--audit-notes)

</div>

---

## Overview

**VARIO** is a variable-rate agricultural spraying software stack engineered for rice-crop (*padi*) drones. It evaluates crop canopy height and coverage in real time using downward LiDAR telemetry and dynamically modulates pump PWM duty cycle — shutting off completely over bare-soil planting gaps (*celah tanah*) to reduce chemical waste.

For safety and modularity, the system strictly separates **flight control** from **payload actuation**: the **ESP32** acts solely as a MAVLink telemetry consumer (plus `STATUSTEXT` status alerts to the GCS) and cannot send flight-control overrides to the autopilot.

## Architecture

```mermaid
flowchart LR
    subgraph FD["Flight Domain (Cube Orange+ / ArduPilot)"]
        SEN["MatekSys 3901-L0X<br/>(VL53L0X LiDAR + PMW3901)"]
        FC["Cube Orange+<br/>ArduCopter + GPS"]
        GCS["Mission Planner<br/>(GCS)"]
        SEN -- "MSP UART" --> FC
        FC <-- "Radio Telemetry" --> GCS
    end

    subgraph SD["Spray Domain (ESP32 WROOM-32)"]
        MAV["mavlink_receiver<br/>(v1/v2 Parser + X.25 CRC)"]
        FE["feature_extractor<br/>(10-sample FIFO @ 25 Hz)"]
        VCS["vcs_engine<br/>(P90 + Coverage + Gap Cutoff)"]
        SAFE["safety_check_can_spray()<br/>(Armed, HB, GPS, VFR)"]
        Q["spray_queue<br/>(32-slot Ring Buffer)"]
        PUMP["pump_controller<br/>(LEDC PWM GPIO25)"]
        LOG["sd_logger<br/>(SPI MicroSD FAT32)"]
        MAV --> FE --> VCS --> Q
        SAFE --> Q
        Q --> PUMP
        VCS --> LOG
        Q --> LOG
    end

    subgraph WA["Post-Flight Analytics (Python / Web)"]
        CSV["scan_001.csv &<br/>prescription_map.csv"]
        API["Flask REST API<br/>(vario_processor.py)"]
        UI["Web Dashboard<br/>(Folium + Chart.js)"]
        LOG --> CSV --> API --> UI
    end

    FC -- "UART2 MAVLink<br/>115200 baud" --> MAV
    MAV -. "STATUSTEXT<br/>(Severity 3/4/6)" .-> FC
```

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Embedded Firmware** | C++ / Arduino (ESP32 Core 3.x `ledcAttach`), ESP32 WROOM-32, SPI MicroSD (`SD.h`), LEDC 8-bit PWM (1 kHz) |
| **Telemetry & Protocol** | Zero-dependency custom **MAVLink v1/v2** state-machine parser & sender (`X.25 CRC-16` + `CRC_EXTRA`), `HEARTBEAT`, `GLOBAL_POSITION_INT`, `VFR_HUD`, `DISTANCE_SENSOR`, `COMMAND_LONG`, `REQUEST_DATA_STREAM`, `STATUSTEXT` |
| **Hardware Target** | Cube Orange+ (ArduPilot), MatekSys 3901-L0X (VL53L0X LiDAR + PMW3901 optical flow), Taffware 12V 70 PSI pump via MOSFET driver |
| **Backend & Processing** | Python 3, Flask 3.x, Flask-CORS, NumPy, Pandas, Matplotlib (`Agg` headless backend), Folium (`HeatMap`, `Fullscreen`, `MousePosition`) |
| **Web Frontend & Viz** | Vanilla HTML5 / CSS3 / ES6 JavaScript, Chart.js 4.4.0, embedded satellite map iframe, standalone HTML5 algorithm visualizer (`docs/vario_algorithm_animation.html`) |
| **Testing** | `pytest` regression suite (unit + Haversine lookup + end-to-end pipeline), ESP32 `micros()` latency benchmark module (`diagnostics/benchmark.cpp`) |

## ESP32 Firmware

Located in [`esp32/VARIO_ESP32/`](esp32/VARIO_ESP32), with [`vario_config.h`](esp32/VARIO_ESP32/vario_config.h) as the single source of truth for calibration and pins.

### Core Algorithms & Features

- **Zero-dependency MAVLink v1/v2 Parser:** Handles frame sync (`0xFE` / `0xFD`), MAVLink 2 signature skipping, CRC validation, active stream requests (`MAV_CMD_SET_MESSAGE_INTERVAL` @ 25 Hz for `DISTANCE_SENSOR`, 10 Hz for `GLOBAL_POSITION_INT`/`VFR_HUD`), and GCS heartbeat filtering (`MAV_TYPE_GCS` ignored so Mission Planner never overwrites the FC `armed` state).
- **Physical Canopy Scoring (VCS):** Uses a **10-sample FIFO sliding window** at 25 Hz combining **P90 canopy height (45%)** and **canopy coverage % (55%)**. Range variance and optical-flow variance are logged for diagnostics only so flat dense canopies are not misclassified as bare soil.
- **Ground-Gap Cutoff:** Tracks consecutive readings below `7.0 cm`; `3` consecutive ground hits force **PWM 0** to avoid spraying bare soil gaps between rice clumps.
- **Speed-Compensated Spray Queue:** A 32-slot circular ring buffer delays each spray decision by `SENSOR_TO_NOZZLE_DISTANCE_M (0.30 m) / groundspeed` (clamped `20–1000 ms`, fallback `150 ms`), skipping enqueue in `REALTIME` if groundspeed `< 0.30 m/s`.
- **Fail-Safe Interlocks:** `safety_check_can_spray()` blocks pump actuation when `system_fault` is active, FC is disarmed, heartbeat exceeds `3000 ms`, or (in `REALTIME`) GPS fix is missing / stale (`> 2000 ms`) or `VFR_HUD` exceeds `1000 ms`.
- **GCS Telemetry Feedback:** Sends color-coded `STATUSTEXT` messages back to Mission Planner (severity `4` warning / yellow for sensor distance & height, severity `3` error / red for classification & PWM decisions, severity `6` info for mode/tare updates).

### Operational Modes (via `/mode.txt` on MicroSD)

| Mode | SD Value | Behavior |
| :--- | :--- | :--- |
| **`MODE_REALTIME`** | `REALTIME` | Adaptive 25 Hz canopy spraying with ground-gap cutoff, speed-compensated queue, and SD logging |
| **`MODE_MAPPING`** | `MAPPING` / `SCAN` *(default)* | Surveys canopy and logs `/scan_001.csv` with pump locked **OFF** |
| **`MODE_TEST_PUMP`** | `TEST` / `TEST_PUMP` / `VIBRATION` | Cycles pump `5 s ON` (PWM `110`) / `5 s OFF` when armed or airborne (`alt > 30 cm`) for vibration & flow testing |
| **`MODE_WALK_TEST`** | `WALK` / `WALK_TEST` / `BENCH` / `HANDHELD` | Handheld dynamic VCS test `< 200 cm` with auto-tare on arming, peak ground tracking, soft decay lowering, and optional GPS bypass |

### Current Calibration (`vario_config.h` & `python/config.py`)

Calibrated for **rice crop (*padi*)** and a **Taffware 12V 70 PSI** pump (capped near 20 ml/s):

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
| SD CS | `GPIO 5` | MicroSD SPI Chip Select |
| SD MOSI | `GPIO 23` | MicroSD SPI MOSI |
| SD MISO | `GPIO 19` | MicroSD SPI MISO |
| SD SCK | `GPIO 18` | MicroSD SPI Clock |

## Web & Data Pipeline

### Flask Web Platform ([`python/app.py`](python/app.py))

Drag-and-drop CSV log viewer backed by an in-memory processing engine ([`python/vario_processor.py`](python/vario_processor.py), up to 20 sessions) with pre-takeoff climb filtering, interactive satellite heatmaps, canopy timeline profiles, and exportable prescription grids.

| Method | Endpoint | Purpose |
| :---: | :--- | :--- |
| `GET` | `/` | Serves single-page upload & analytics dashboard (`templates/index.html`) |
| `POST` | `/api/upload` | Accepts `multipart/form-data` CSV (`file`), returns session ID, summary, density counts, timeseries, hotspots, and metadata |
| `GET` | `/api/map/<session_id>` | Serves interactive Folium satellite HTML map (for iframe embed) |
| `GET` | `/api/profile/<session_id>` | Serves Matplotlib profile timeline heatmap PNG |
| `GET` | `/api/prescription/<session_id>` | Downloads generated prescription grid CSV |

### CLI Utilities

- [`python/simulate_sensor.py`](python/simulate_sensor.py) — Deterministic synthetic LiDAR + optical flow generator (4 spatially separated classes, fixed 200 cm altitude assumption).
- [`python/vario_process.py`](python/vario_process.py) — Batch 10-sample window processor producing ESP32-compatible `prescription_map.csv` (`lat`/`lon` scaled by `1e7`).
- [`python/lookup_simulator.py`](python/lookup_simulator.py) — Haversine nearest-neighbor prescription lookup simulator.
- [`python/generate_heatmap.py`](python/generate_heatmap.py) — Standalone CLI generator producing bench/flight profile PNG, interactive HTML dashboard, Folium satellite heatmap, 2D contour PNG, and prescription grid CSV.
- [`docs/vario_algorithm_animation.html`](docs/vario_algorithm_animation.html) — Self-contained interactive algorithm visualization (Windows launcher: [`jalankan_animasi.bat`](jalankan_animasi.bat)).

### Included Datasets (`data/`)

| File | Rows | Notes |
| :--- | :---: | :--- |
| [`data/scan_001.csv`](data/scan_001.csv) | `3,687` | Logged ESP32 scan session (`~2,297 s` span; `3,588` rows with GPS coordinates around `-7.9566, 112.6111`) |
| [`data/simulated/sensor_samples.csv`](data/simulated/sensor_samples.csv) | `1,000` | Synthetic sensor output across `NONE`, `SPARSE`, `MEDIUM`, `DENSE` |
| [`data/prescription/prescription_map.csv`](data/prescription/prescription_map.csv) | `100` | Example prescription map output |

## Repository Structure

```text
VARIO/
├── .gitignore
├── README.md                              # Project overview & technical reference
├── STRUKTUR_DIREKTORI.md                  # Detailed module-by-module guide (Bahasa Indonesia)
├── jalankan_animasi.bat                   # Local HTTP launcher for algorithm animation
├── data/
│   ├── scan_001.csv                       # Recorded ESP32 scan log
│   ├── prescription/prescription_map.csv  # Sample prescription output
│   └── simulated/sensor_samples.csv       # Synthetic sensor dataset
├── docs/
│   ├── DATA_CONTRACT.md                   # MAVLink & CSV schema contract
│   ├── IMPLEMENTATION_CHECKLIST.md        # Hardware & field rollout checklist
│   ├── testing-log.md                     # Historical simulation test log
│   └── vario_algorithm_animation.html     # Interactive HTML5 algorithm animation
├── esp32/VARIO_ESP32/
│   ├── VARIO_ESP32.ino                    # Main 4-mode firmware entry point
│   ├── vario_config.h                     # Single source of truth (calibration & pins)
│   ├── README_M1.md                       # Milestone 1 port/benchmark archive notes
│   ├── diagnostics/                       # M1 unit tests & micros() latency benchmark
│   └── src/
│       ├── algorithm/                     # feature_extractor & vcs_engine (C++ port)
│       ├── mavlink/                       # Custom MAVLink v1/v2 parser & sender
│       ├── safety/                        # Fail-safe interlocks
│       ├── spray/                         # Ring-buffer spray_queue & LEDC pump_controller
│       └── storage/                       # SD card mode loader, prescription & CSV loggers
└── python/
    ├── app.py                             # Flask REST API & web server
    ├── vario_processor.py                 # In-memory CSV processing & Folium/Matplotlib engine
    ├── generate_heatmap.py                # Standalone CLI heatmap & GIS dashboard generator
    ├── config.py                          # Rice crop & pump calibration config
    ├── features.py / vcs.py               # Reference window feature extraction & VCS scoring
    ├── prescription.py                    # Haversine nearest-point lookup
    ├── simulate_sensor.py                 # Synthetic dataset generator
    ├── vario_process.py                   # Batch CSV → prescription_map.csv CLI
    ├── lookup_simulator.py                # GPS lookup CLI tester
    ├── requirements.txt
    ├── templates/index.html               # Dashboard UI
    ├── static/{app.js,style.css}          # Frontend logic & styling
    └── tests/                             # pytest regression suite
```

## Quick Start

### 1. Python Environment

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r python/requirements.txt
```

### 2. Run the Web Analytics Dashboard

```bash
python python/app.py
```

Open `http://localhost:5000` and drag-and-drop `data/scan_001.csv` (or any ESP32 scan CSV).

### 3. Generate Heatmaps via CLI

```bash
python python/generate_heatmap.py --input data/scan_001.csv --outdir data
```

### 4. Interactive Algorithm Visualization

```bash
python3 -m http.server 8000 --directory docs
```

Then open `http://localhost:8000/vario_algorithm_animation.html`.

### 5. ESP32 Firmware

1. Open `esp32/VARIO_ESP32/VARIO_ESP32.ino` in **Arduino IDE** (ESP32 board package **3.x**, required for `ledcAttach`).
2. Review pins and calibration in [`vario_config.h`](esp32/VARIO_ESP32/vario_config.h).
3. Insert a **FAT32 MicroSD** card with `/mode.txt` set to `MAPPING`, `REALTIME`, `WALK_TEST`, or `TEST_PUMP`.
4. Verify wiring (`GPIO16` RX2, `GPIO17` TX2, `GPIO25` MOSFET gate, SPI SD pins) and test with the pump disconnected before live actuation.

## Validation Status & Audit Notes

While auditing the uploaded codebase for publication, the following alignment items were identified and documented transparently:

- **Calibration drift between firmware/core config and older tests/viz:** `esp32/VARIO_ESP32/vario_config.h` and `python/config.py` use the updated rice-crop calibration (`7/25/55 cm`, PWM `0/65/85/110`), whereas `python/tests/*.py`, `python/vario_processor.py` (`pwm_map`), `python/generate_heatmap.py` (`pwm_map`), and the archived `data/prescription/prescription_map.csv` still reference the earlier `5/25/60 cm` / `0/90/170/255` values.
- **Sample dataset schema:** `data/simulated/sensor_samples.csv` predates the `ground_surface_rel_cm` column expected by the latest `python/vario_process.py`. Re-run `python python/simulate_sensor.py --output data/simulated/sensor_samples.csv` to regenerate it with the current schema.
- **Ground-reference fallback:** `ground_surface_at_current_gps()` in `VARIO_ESP32.ino` currently falls back to `0.0f` and returns `true` when `!mapLoaded` or lookup distance exceeds `MAX_LOOKUP_DISTANCE_M`, whereas `docs/DATA_CONTRACT.md` specifies failing closed on missing ground reference.
- **Legacy M1 benchmark paths:** `esp32/VARIO_ESP32/diagnostics/benchmark.cpp` still uses pre-refactor include paths (`../algorithm/...` instead of `../src/algorithm/...`).
- **Development server defaults:** `python/app.py` runs Flask with `debug=True, host='0.0.0.0'` for local bench/field laptop use — disable debug mode before any untrusted network exposure.
- **Hardware checklist:** End-to-end chemical spray actuation and full field calibration remain tracked in [`docs/IMPLEMENTATION_CHECKLIST.md`](docs/IMPLEMENTATION_CHECKLIST.md).
- **Automated tests:** `python/tests/` could not be re-executed in the publication environment (`pytest` not installed); Python syntax across all modules passed `py_compile`.

## Author & License

- **Author:** Fristian Boas (`boasvanjosep`) — [Portfolio](https://portofolio-hazel-pi.vercel.app) · [LinkedIn](https://www.linkedin.com/in/fristian-boas-a2799a357) · [Email](mailto:boasj25@gmail.com)
- **Additional Docs:** See [`STRUKTUR_DIREKTORI.md`](STRUKTUR_DIREKTORI.md) for the full Bahasa Indonesia module guide.
- **License:** Not yet specified. Please contact the author before reuse outside educational or reference purposes.
