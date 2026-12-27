# Struktur Direktori & Dokumentasi Lengkap Proyek VARIO Software
*Variable-Rate Precision Spray Drone System*

Dokumen ini memuat arsitektur sistem, struktur hierarki folder, serta penjelasan komprehensif dari setiap file dan modul yang ada di dalam repositori **`VARIO_software`**.

---

## Daftar Isi
1. [Ikhtisar Arsitektur Sistem](#1-ikhtisar-arsitektur-sistem)
2. [Pohon Direktori Proyek](#2-pohon-direktori-proyek)
3. [Penjelasan File Root](#3-penjelasan-file-root)
4. [Direktori `data/` (Dataset & Peta Preskripsi)](#4-direktori-data-dataset--peta-preskripsi)
5. [Direktori `docs/` (Dokumentasi & Visualisasi Animasi)](#5-direktori-docs-dokumentasi--visualisasi-animasi)
6. [Direktori `esp32/` (Firmware C++ ESP32 WROOM-32)](#6-direktori-esp32-firmware-c-esp32-wroom-32)
7. [Direktori `python/` (Pipeline Pengolahan Data, Simulasi & Web App)](#7-direktori-python-pipeline-pengolahan-data-simulasi--web-app)
8. [Matriks Alur Data & Hubungan Antar File](#8-matriks-alur-data--hubungan-antar-file)
9. [Panduan Menjalankan Sistem](#9-panduan-menjalankan-sistem)

---

## 1. Ikhtisar Arsitektur Sistem

Sistem VARIO dirancang dengan arsitektur **Decoupled Two-Domain** (Dua Domain Terpisah):
1. **Flight Domain (Domain Penerbangan)**:
   - Menggunakan Flight Controller **Cube Orange+** berbasis firmware **ArduPilot (ArduCopter)**.
   - Bertanggung jawab atas navigasi waypoint otonom, stabilisasi sikap (*attitude*), geofence, Return-to-Home (RTH), dan failsafe darurat penerbangan.
   - Membaca sensor ketinggian/aliran optik bawah (**MatekSys 3901-L0X**: LiDAR VL53L0X + Optical Flow PMW3901) via bus MSP UART.
   - Mengirimkan paket telemetri navigasi dan sensor ke ESP32 satu arah melalui protokol **MAVLink (UART2/TELEM2)**.

2. **Spray Domain (Domain Semprot)**:
   - Menggunakan mikrokontroler **ESP32 WROOM-32** yang bertindak sebagai *telemetry consumer*.
   - Mengekstrak fitur variansi kanopi dari data LiDAR, menghitung skor **VCS** (*Vegetation Confidence Score*), menentukan dosis semprot variabel (PWM pompa 0–255), mengompensasi delay jarak sensor-ke-nozzle berbasis kecepatan tanah (*groundspeed*), serta merekam seluruh log ke kartu **MicroSD**.
   - **Prinsip Keamanan Utama**: ESP32 tidak dapat mengontrol penerbangan drone. Apabila koneksi MAVLink putus, GPS hilang, atau terjadi malafungsi data, pompa seketika dimatikan (PWM = 0 / Failsafe OFF).

```
+-------------------------------------------------------------+
|                     FLIGHT DOMAIN                           |
|  [MatekSys 3901-L0X] (LiDAR + OptFlow)                      |
|         │                                                   |
|         ▼ (MSP UART)                                        |
|  [Cube Orange+ / ArduPilot] ──(Radio Telemetry)──> [GCS MP] |
+─────────────────────────────────────────────────────────────+
                               │ MAVLink (UART Telemetry)
                               ▼ (One-Way Telemetry)
+─────────────────────────────────────────────────────────────+
|                     SPRAY DOMAIN (ESP32)                    |
|  [mavlink_receiver] ──> [feature_extractor]                 |
|                               │                             |
|                               ▼                             |
|                         [vcs_engine]                        |
|                               │                             |
|        ┌──────────────────────┴──────────────────────┐      |
|        ▼ (Mode Realtime / Spray)                     ▼      |
|   [spray_queue] (Delay Comp.)               [sd_logger]     |
|        │                                        │           |
|        ▼                                        ▼           |
|  [pump_controller]                       [MicroSD Card]     |
|        │ (PWM GPIO25)                     (scan_001.csv)    |
|        ▼                                                    |
|  [MOSFET Driver] ──> [Pompa Semprot]                        |
+─────────────────────────────────────────────────────────────+
```

---

## 2. Pohon Direktori Proyek

Berikut adalah hierarki lengkap dari seluruh file dan folder kerja di dalam repositori:

```
VARIO_software/
├── README.md                          # Dokumentasi utama proyek & ringkasan arsitektur
├── STRUKTUR_DIREKTORI.md              # [File Ini] Penjelasan detail seluruh isi direktori & modul
├── jalankan_animasi.bat               # Batch launcher otomatis untuk animasi interaktif web
│
├── data/                              # Repositori data telemetri, log pemindaian & peta resep
│   ├── scan_001.csv                   # Log penerbangan pemindaian nyata dari kartu SD ESP32 (10 Hz)
│   ├── prescription/
│   │   └── prescription_map.csv       # Peta preskripsi spasial bergradasi PWM hasil pipeline
│   └── simulated/
│       └── sensor_samples.csv         # Dataset sintetis telemetri 4 skenario tutupan kanopi
│
├── docs/                              # Dokumen teknis, kontrak data & visualisasi edukatif
│   ├── DATA_CONTRACT.md               # Spesifikasi kontrak format pesan MAVLink & struktur CSV
│   ├── IMPLEMENTATION_CHECKLIST.md    # Lembar checklist verifikasi bertahap dari lab ke lapangan
│   ├── testing-log.md                 # Log riwayat eksekusi pengujian & audit firmware
│   └── vario_algorithm_animation.html # Animasi simulasi algoritma interaktif berbasis HTML5 Canvas
│
├── esp32/                             # Firmware C++ untuk mikrokontroler ESP32
│   └── VARIO_ESP32/
│       ├── VARIO_ESP32.ino            # File sketch utama Arduino/ESP32 (Setup & Main Loop)
│       ├── vario_config.h             # Konfigurasi parameter VCS, pin hardware, dan mode sistem
│       ├── README_M1.md               # Dokumentasi pengujian Milestone 1 (M1) firmware ESP32
│       ├── diagnostics/               # Modul tolok ukur (benchmarking) performa mikrokontroler
│       │   ├── benchmark.h            # Header benchmark latency dan utilisasi memori
│       │   └── benchmark.cpp          # Implementasi stress-test algoritma pada chip ESP32
│       └── src/
│           ├── vario_config.h         # Forwarding header konfigurasi modul internal
│           ├── algorithm/             # Inti kalkulasi matematika kanopi dan VCS
│           │   ├── feature_extractor.h# Definisi buffer windowing & struktur statistik kanopi
│           │   ├── feature_extractor.cpp # Ekstraksi mean, varians deviasi, dan varians gradien
│           │   ├── vcs_engine.h       # Definisi rumus VCS dan batasan klasifikasi kepadatan
│           │   └── vcs_engine.cpp     # Kalkulasi skor VCS [0.0 - 1.0] dan penetapan duty PWM
│           ├── mavlink/               # Protokol komunikasi serial dengan Cube Orange+
│           │   ├── mavlink_receiver.h # Definisi penampung data telemetri MAVLink (MavData)
│           │   └── mavlink_receiver.cpp # Parser non-blocking paket GPS, Rangefinder & VFR_HUD
│           ├── safety/                # Sistem pengawas keselamatan otonom (Failsafe Watchdog)
│           │   ├── safety.h           # Prototipe fungsi verifikasi izin semprot
│           │   └── safety.cpp         # Logika pemutus daya pompa instan jika terjadi anomali
│           ├── spray/                 # Kontrol aktuator pompa dan antrean delay spasial
│           │   ├── pump_controller.h  # Antarmuka kontrol PWM perangkat keras LEDC
│           │   ├── pump_controller.cpp# Inisialisasi timer PWM 1kHz dan penulisan duty cycle
│           │   ├── spray_queue.h      # Antarmuka ring-buffer antrean semprot terkompensasi delay
│           │   └── spray_queue.cpp    # Perhitungan delay semprot berdasarkan groundspeed aktual
│           └── storage/               # Modul penyimpanan log telemetri pada kartu MicroSD
│               ├── sd_logger.h        # Definisi antarmuka logging SPI MicroSD
│               └── sd_logger.cpp      # Pencatatan scan_001.csv, spray_log.csv & loader peta resep
│
└── python/                            # Tooling Python: Pipeline Analisis, Web GUI & Unit Test
    ├── __init__.py                    # Marker inisialisasi package Python
    ├── requirements.txt               # Daftar pustaka dependensi (Flask, Folium, Pandas, dll.)
    ├── config.py                      # Konfigurasi dataclass VarioConfig (bobot, threshold, PWM)
    ├── features.py                    # Ekstraksi fitur statistik window data sensor (mean, std, grad)
    ├── vcs.py                         # Algoritma perhitungan nilai VCS dan klasifikasi kepadatan
    ├── prescription.py                # Algoritma geospasial Haversine dan pencarian titik terdekat
    ├── vario_process.py               # Script CLI pengolah log mentah menjadi prescription_map.csv
    ├── vario_processor.py             # Engine pemrosesan analitik batch untuk visualisasi & API Web
    ├── simulate_sensor.py             # Generator dataset sintetis sensor LiDAR dan Optical Flow
    ├── lookup_simulator.py            # Simulator pencarian preskripsi spasial realtime berbasis GPS
    ├── generate_heatmap.py            # Generator visualisasi heatmap GIS satelit berbasis Folium
    ├── app.py                         # Server web Flask untuk dashboard analitik log penerbangan
    ├── templates/
    │   └── index.html                 # Halaman antarmuka web (Dashboard UI upload CSV & peta GIS)
    ├── static/
    │   ├── style.css                  # Gaya desain antarmuka web modern (Glassmorphism / Dark UI)
    │   └── app.js                     # Logika interaktif frontend (AJAX upload, visualisasi metrik)
    └── tests/                         # Suite pengujian otomatis terpadu berbasis Pytest (27 Tests)
        ├── __init__.py                # Marker inisialisasi modul test
        ├── test_vcs.py                # Verifikasi normalisasi rumus VCS, NaN handling, dan threshold
        ├── test_prescription.py       # Verifikasi formula Haversine, akurasi lookup, dan cutoff radius
        └── test_integration.py        # Pengujian end-to-end dari generasi sensor hingga peta resep
```

---

## 3. Penjelasan File Root

### `README.md`
- **Fungsi**: Dokumen pengantar utama repositori proyek VARIO.
- **Isi**: Penjelasan umum sistem *Variable-Rate Precision Spray Drone*, arsitektur pemisahan *Flight Domain* dan *Spray Domain*, spesifikasi algoritma VCS, rumus ambang batas klasifikasi kerapatan kanopi (*NONE, SPARSE, MEDIUM, DENSE*), pemetaan nilai PWM pompa (0, 90, 170, 255), data contract format CSV, serta tabel matriks status validasi perangkat lunak dan perangkat keras.

### `STRUKTUR_DIREKTORI.md`
- **Fungsi**: Dokumen acuan menyeluruh (*Master Directory Reference*) yang mendokumentasikan setiap file di dalam proyek, interaksi dependensi antar file, parameter konfigurasi, hingga panduan eksekusi pengujian.

### `jalankan_animasi.bat`
- **Fungsi**: Script *one-click batch launcher* untuk lingkungan sistem operasi Windows.
- **Cara Kerja**: Membuka browser web default secara otomatis ke alamat `http://localhost:8000/vario_algorithm_animation.html`, lalu memulai local HTTP server Python (`python -m http.server 8000 --directory docs`) agar animasi HTML5 berjalan mulus tanpa terkendala batasan CORS file lokal.

---

## 4. Direktori `data/` (Dataset & Peta Preskripsi)

Folder ini berfungsi sebagai tempat penyimpanan data telemetri, dataset simulasi sintetis, dan file peta preskripsi semprot.

### `data/scan_001.csv` (213 KB, 3689 baris)
- **Format**: File CSV log penerbangan hasil perekaman nyata (*bench-test* / penerbangan uji) yang ditulis langsung oleh firmware ESP32 ke MicroSD pada `MODE_SCAN`.
- **Frekuensi Data**: 10 Hz (perekaman setiap 100 ms per window).
- **Struktur Kolom**:
  1. `timestamp_ms`: Waktu milidetik internal mikrokontroler sejak boot.
  2. `lat`, `lon`: Koordinat GPS WGS-84 (dalam integer format MAVLink skala $10^7$ atau 0 saat bench-test indoor).
  3. `alt_cm`: Ketinggian relatif drone terhadap titik arming (dalam satuan cm).
  4. `dist_cm`: Jarak vertikal permukaan tanah/kanopi yang terukur oleh LiDAR VL53L0X (cm).
  5. `canopy_h_cm`: Estimasi ketinggian kanopi tanaman ($h = alt_{cm} - dist_{cm}$).
  6. `sigma`: Standar deviasi fluktuasi jarak dalam jendela 10 sampel ($\sigma$).
  7. `grad_var`: Variansi dari gradien diferensial permukaan kanopi ($\Delta d^2$).
  8. `vcs`: Nilai skor kerapatan vegetasi terhitung ($0.00$ s/d $1.00$).
  9. `density_class`: Indeks kelas kepadatan kanopi ($0 = \text{NONE}$, $1 = \text{SPARSE}$, $2 = \text{MEDIUM}$, $3 = \text{DENSE}$).

### `data/prescription/prescription_map.csv` (16 KB, 100 baris)
- **Format**: Peta preskripsi spasial teragregasi yang dihasilkan oleh pipeline pengolahan Python (`vario_process.py`).
- **Fungsi**: Digunakan pada sistem kerja **2-Pass Spraying** (`MODE_SPRAY`), di mana drone pada misi kedua membaca titik GPS terdekat dari file ini untuk mengaplikasikan dosis semprot yang tepat.
- **Struktur Kolom**:
  - `timestamp_s`, `lat`, `lon`: Posisi rata-rata jendela data.
  - `distance_mean_cm`, `distance_std_cm`, `gradient_variance_cm2`: Fitur statistik morfologi kanopi.
  - `flow_variance`, `flow_quality_mean`: Karakteristik aliran tekstur permukaan optik.
  - `canopy_height_cm`: Estimasi ketinggian rata-rata tanaman.
  - `vcs`: Skor Vegetation Confidence Score terhitung.
  - `density_class`: Label kelas kerapatan kanopi.
  - `duty_pwm`: Target intensitas putaran pompa semprot ($0, 90, 170, 255$).

### `data/simulated/sensor_samples.csv` (113 KB, 1000 baris)
- **Format**: Dataset sintetis telemetri sensor yang digenerasikan oleh script `simulate_sensor.py`.
- **Fungsi**: Memfasilitasi simulasi pengujian algoritma secara terisolasi tanpa memerlukan drone fisik.
- **Karakteristik Data**: Merepresentasikan 4 area lahan buatan dengan variasi tutupan vegetasi:
  - Jendela 0–24: Area `NONE` (tanah kosong/jalan, kanopi $\approx 0$ cm, variansi sangat rendah).
  - Jendela 25–49: Area `SPARSE` (tanaman jarang, kanopi $\approx 20$ cm).
  - Jendela 50–74: Area `MEDIUM` (tanaman sedang, kanopi $\approx 50$ cm).
  - Jendela 75–99: Area `DENSE` (tanaman rapat/lebat, kanopi $\approx 100$ cm).

---

## 5. Direktori `docs/` (Dokumentasi & Visualisasi Animasi)

### `docs/DATA_CONTRACT.md`
- **Fungsi**: Mendefinisikan spesifikasi antarmuka data antar sub-sistem.
- **Isi**: Rincian pesan MAVLink yang dikonsumsi oleh ESP32:
  - `HEARTBEAT` (konektivitas link MAVLink).
  - `GLOBAL_POSITION_INT` (posisi lintang/bujur $10^7$ derajat dan ketinggian relatif mm).
  - `OPTICAL_FLOW` (vektor kecepatan aliran optik sumbu X dan Y, kualitas tracking).
  - `DISTANCE_SENSOR` (data rangefinder LiDAR dengan filter orientasi ke bawah).
  - Aturan Failsafe: Kehilangan pesan MAVLink melebihi batas waktu langsung mematikan pompa.

### `docs/IMPLEMENTATION_CHECKLIST.md`
- **Fungsi**: Lembar panduan verifikasi kesiapan sistem bertahap dari level lab ke lapangan nyata:
  - Tahap 1: Validasi Python environment dan eksekusi pengujian otomatis (selesai 100%).
  - Tahap 2: Bench-test komunikasi serial UART MAVLink dan MicroSD logging ESP32.
  - Tahap 3: Kalibrasi kurva flow-rate pompa PWM terhadap nozzle semprot nyata.
  - Tahap 4: Uji terbang pemindaian (Scan dry-run) dan uji semprot presisi di lapangan.

### `docs/testing-log.md`
- **Fungsi**: Log riwayat verifikasi pengujian software dan integrasi firmware.
- **Isi**: Laporan audit konsistensi rumus matematis antara prototipe Python dan implementasi firmware C++ ESP32, pengujian batas numerik (clamping 0.0–1.0), verifikasi radius lookup GPS Haversine, dan matriks pengujian regresi.

### `docs/vario_algorithm_animation.html` (39 KB)
- **Fungsi**: Media visualisasi interaktif mandiri yang dibuat dengan HTML5, CSS3, dan Canvas JavaScript.
- **Fitur Interaktif**:
  - Simulasi visual drone melintasi kontur tanaman dengan profil ketinggian berbeda.
  - Visualisasi berkas sinar LiDAR dan sliding window data 10 sampel secara *real-time*.
  - Penghitungan dinamis indikator VCS (*Standard Deviation*, *Gradient Variance*, dan total VCS).
  - Simulasi delay kompensasi jarak sensor ke nozzle semprot ($t = d/v$).
  - Visualisasi semprotan air variabel sesuai kelas kerapatan tanaman.
  - Panel kontrol kecepatan simulasi, jeda (pause), dan pemilihan mode kerja drone.

---

## 6. Direktori `esp32/` (Firmware C++ ESP32 WROOM-32)

Firmware ini dirancang secara modular dan efisien menggunakan konsep *non-blocking execution* agar loop utama berjalan cepat tanpa menghambat penerimaan paket serial MAVLink pada frekuensi tinggi.

### `esp32/VARIO_ESP32/VARIO_ESP32.ino` (Main Application)
- **Fungsi**: Titik masuk (*entry point*) firmware ESP32.
- **Alur Kerja Setup (`setup()`)**:
  1. Menginisialisasi komunikasi Serial Monitor (115200 baud).
  2. Membuka UART2 untuk parsing pesan MAVLink (`mavlink_init()`).
  3. Mengonfigurasi modul ring-buffer antrean delay semprot (`spray_queue_init()`).
  4. Mengonfigurasi saluran hardware timer PWM pompa pada GPIO 25 (`pump_init()`).
  5. Menginisialisasi modul kartu MicroSD melalui bus SPI (`sd_init()`).
  6. Membaca file `mode.txt` pada MicroSD untuk menentukan mode operasi aktif (`MODE_SCAN`, `MODE_SPRAY`, atau `MODE_REALTIME`). Jika mode adalah `MODE_SPRAY`, sistem otomatis memuat `prescription_map.csv` ke dalam memori RAM.
- **Alur Kerja Loop (`loop()`)**:
  - `mavlink_update()`: Membaca byte serial yang masuk dan memperbarui struct `MavData`.
  - `process_distance_sensor()`: Memasukkan pembacaan jarak LiDAR baru ke dalam *tumbling window* 10 sampel. Ketika window penuh, fungsi ini mengekstrak fitur kanopi, menghitung VCS, menentukan klasifikasi kerapatan, dan memasukkan keputusan semprot ke dalam antrean.
  - `processSprayQueue()`: Memeriksa apakah waktu delay perjalanan drone telah jatuh tempo. Jika aman (`safety_check_can_spray()`), duty cycle PWM dikirimkan ke driver pompa.
  - `mavlink_print_rates()`: Mencetak frekuensi penerimaan pesan MAVLink setiap 5 detik ke serial monitor untuk keperluan diagnostik.

### `esp32/VARIO_ESP32/vario_config.h` & `src/vario_config.h`
- **Fungsi**: Pusat konfigurasi parameter firmware ESP32.
- **Konfigurasi Utama**:
  - `DEMO_MODE false`: Mengaktifkan mode telemetri nyata dari Flight Controller (diubah ke `true` untuk pengujian laboratorium tanpa FC).
  - **Bobot Algoritma VCS**:
    ```cpp
    #define VCS_W_STD             0.60f  // Bobot fluktuasi standar deviasi
    #define VCS_W_GRAD            0.40f  // Bobot variansi gradien morfologi
    #define VCS_STD_MAX_CM        10.0f  // Batas normalisasi deviasi standar
    #define VCS_GRAD_VAR_MAX_CM2  20.0f  // Batas normalisasi variansi gradien
    ```
  - **Ambang Batas Klasifikasi Kepadatan**:
    - $\text{VCS} < 0.25$ atau Ketinggian Kanopi $< 5$ cm $\rightarrow$ `NONE` (PWM 0 / Pompa Mati)
    - $0.25 \le \text{VCS} < 0.50 \rightarrow$ `SPARSE` (PWM 90)
    - $0.50 \le \text{VCS} < 0.75 \rightarrow$ `MEDIUM` (PWM 170)
    - $\text{VCS} \ge 0.75 \rightarrow$ `DENSE` (PWM 255 / Daya Maksimum)
  - **Pinout Hardware ESP32**:
    - MAVLink Serial RX: **GPIO 16** (Terhubung ke TX TELEM2 Cube Orange+)
    - MAVLink Serial TX: **GPIO 17** (Terhubung ke RX TELEM2 Cube Orange+)
    - Pump PWM Output: **GPIO 25** (Terhubung ke Gate MOSFET driver pompa)
    - SD Card SPI CS: **GPIO 5**
    - SD Card SPI MOSI: **GPIO 23**
    - SD Card SPI MISO: **GPIO 19**
    - SD Card SPI SCK: **GPIO 18**
  - **Parameter Kompensasi Delay Semprot**:
    - `SENSOR_TO_NOZZLE_DISTANCE_M = 0.30f`: Jarak horizontal fisik antara sensor LiDAR di depan drone dan baris nozzle semprot di belakang drone (30 cm).
    - `MIN_GROUNDSPEED_M_S = 0.30f`: Kecepatan terbang minimum (0.3 m/s). Jika drone melayang diam (*hovering*), pompa tidak akan mengantrekan semprotan untuk menghindari overdosis pestisida di satu titik.
  - **Failsafe Timeout**:
    - `MAVLINK_HEARTBEAT_TIMEOUT_MS = 3000`: Batas toleransi sinyal MAVLink (3 detik).
    - `MAVLINK_GPS_TIMEOUT_MS = 2000`: Batas toleransi kesegaran data GPS (2 detik).

### `esp32/VARIO_ESP32/README_M1.md`
- **Fungsi**: Laporan teknis panduan pengujian Milestone 1 (M1) firmware ESP32.
- **Isi**: Diagram pengkabelan pinout fisik antara Cube Orange+, modul ESP32 WROOM-32, modul kartu MicroSD, dan driver MOSFET pompa, serta petunjuk kompilasi dan upload firmware.

### Subdirektori `esp32/VARIO_ESP32/src/algorithm/`
- **`feature_extractor.h` & `feature_extractor.cpp`**:
  - Mengimplementasikan struktur penampung jendela 10 data (`WindowSamples`).
  - Menghitung rata-rata jarak vertikal permukaan, estimasi tinggi kanopi, deviasi standar jarak ($\sigma$), dan variansi gradien diferensial ($\text{Var}(\Delta d)$) dengan algoritma satu lintasan (*single-pass numerical variance*) yang cepat dan hemat daya komputasi.
- **`vcs_engine.h` & `vcs_engine.cpp`**:
  - Melakukan normalisasi nilai fluktuasi kanopi terhadap nilai batas atas (`VCS_STD_MAX_CM` dan `VCS_GRAD_VAR_MAX_CM2`).
  - Menghitung skor terbobot VCS:
    $$\text{VCS} = w_{\text{std}} \cdot \min\left(1.0, \frac{\sigma}{\sigma_{\max}}\right) + w_{\text{grad}} \cdot \min\left(1.0, \frac{\text{Var}(\Delta d)}{\text{Var}_{\max}}\right)$$
  - Mengelompokkan hasil ke dalam enum `DensityClass` (`DENSITY_NONE`, `DENSITY_SPARSE`, `DENSITY_MEDIUM`, `DENSITY_DENSE`) dan menentukan nilai duty cycle PWM.

### Subdirektori `esp32/VARIO_ESP32/src/mavlink/`
- **`mavlink_receiver.h` & `mavlink_receiver.cpp`**:
  - Menggunakan pustaka resmi MAVLink C untuk mem-parsing stream serial biner UART2 secara non-blocking.
  - Mengekstrak pesan kunci dari Cube Orange+:
    1. `MAVLINK_MSG_ID_HEARTBEAT`: Membaca status arming drone (`base_mode & MAV_MODE_FLAG_SAFETY_ARMED`) dan mereset watchdog timer koneksi.
    2. `MAVLINK_MSG_ID_GLOBAL_POSITION_INT`: Membaca koordinat lintang/bujur terkalibrasi ($10^7$ derajat) serta ketinggian relatif di atas tanah (*relative altitude*).
    3. `MAVLINK_MSG_ID_VFR_HUD`: Membaca kecepatan tanah (*groundspeed* dalam m/s) untuk kompensasi delay semprot.
    4. `MAVLINK_MSG_ID_DISTANCE_SENSOR`: Membaca jarak jangkauan LiDAR (cm), hanya jika orientasi sensor menghadap ke bawah (`orientation == 25`).
  - Menyediakan fungsi `mavlink_send_statustext()` untuk mengirim pesan log status penting kembali ke Ground Control Station (Mission Planner / QGC).

### Subdirektori `esp32/VARIO_ESP32/src/safety/`
- **`safety.h` & `safety.cpp`**:
  - **Fungsi**: Penjaga keamanan utama sistem penyemprotan (*Safety Supervisor*).
  - **Aturan Verifikasi Semprot (`safety_check_can_spray()`)**:
    Pompa hanya diizinkan aktif (PWM > 0) jika seluruh kondisi berikut terpenuhi:
    1. Drone dalam status **ARMED** (motor penggerak aktif).
    2. Heartbeat MAVLink diterima dalam kurun waktu 3000 ms terakhir.
    3. Data GPS valid dan diterima dalam kurun waktu 2000 ms terakhir.
    4. Ketinggian relatif drone berada pada batas aman operasional ($1.0\text{ m} \le \text{alt} \le 5.0\text{ m}$).
    5. Kecepatan tanah $\ge 0.3\text{ m/s}$ (tidak sedang *hovering* statis).
    6. Tidak ada indikasi kegagalan sistem (*system fault*).
    - Jika salah satu syarat di atas dilanggar, fungsi langsung mengembalikan nilai `false` dan memaksa duty PWM = 0.

### Subdirektori `esp32/VARIO_ESP32/src/spray/`
- **`pump_controller.h` & `pump_controller.cpp`**:
  - Mengonfigurasi peripheral hardware LEDC PWM bawaan ESP32 pada GPIO 25.
  - Frekuensi switching: **1.000 Hz** (1 kHz) dengan resolusi **8-bit** (nilai duty cycle 0 s/d 255).
- **`spray_queue.h` & `spray_queue.cpp`**:
  - Mengelola *FIFO Circular Queue* berkapasitas 8 slot untuk menjadwalkan aktuasi semprot.
  - **Kompensasi Jarak Fisik Nozzle**:
    Sensor LiDAR mendeteksi vegetasi di titik $X$. Karena nozzle semprot terletak sejauh $L = 0.30\text{ m}$ di belakang sensor, semprotan harus ditunda sebesar:
    $$\Delta t = \frac{L}{v_{\text{ground}}} \times 1000 \quad [\text{ms}]$$
  - Antrean menyimpan target PWM, waktu eksekusi terjadwal (`execute_at_ms`), dan kelas kepadatan, kemudian mengeksekusinya secara presisi saat interval waktu $\Delta t$ tercapai.

### Subdirektori `esp32/VARIO_ESP32/src/storage/`
- **`sd_logger.h` & `sd_logger.cpp`**:
  - Mengelola berkas pada kartu MicroSD berformat FAT32 via bus SPI hardware.
  - `sd_log_scan()`: Menuliskan data log pemindaian lengkap ke `scan_001.csv` pada `MODE_SCAN`.
  - `sd_log_spray()`: Mencatat riwayat setiap aksi penyemprotan ke `spray_log.csv` (lat, lon, kecepatan, delay rencana vs aktual, target PWM vs PWM terpakai, dan alasan failsafe jika ada).
  - `sd_read_mode()`: Membaca teks konfigurasi `mode.txt` saat startup untuk menentukan mode kerja tanpa perlu memprogram ulang mikrokontroler.
  - `sd_load_prescription()`: Membaca dan mem-parsing isi file `prescription_map.csv` ke dalam array RAM `rxMap[]` (kapasitas hingga 2000 titik koordinat) untuk pencarian spasial berkecepatan tinggi.

### Subdirektori `esp32/VARIO_ESP32/diagnostics/`
- **`benchmark.h` & `benchmark.cpp`**:
  - Modul diagnostik mandiri untuk menguji latensi fungsi matematika VCS dan ekstraksi fitur langsung di mikrokontroler ESP32.
  - Memastikan waktu komputasi per window berada di bawah $100\ \mu\text{s}$, sehingga tidak membebani siklus CPU loop utama.

---

## 7. Direktori `python/` (Pipeline Pengolahan Data, Simulasi & Web App)

Komponen Python menyediakan ekosistem lengkap untuk simulasi, validasi numerik, pembuatan peta resep pertanian presisi, visualisasi spasial GIS, antarmuka web, serta pengujian regresi otomatis.

### `python/config.py`
- **Fungsi**: Pusat konfigurasi parameter algoritma VARIO versi Python yang dibungkus dalam dataclass `VarioConfig`.
- **Nilai Parameter Default**:
  - Bobot fitur: $w_{\text{std}} = 0.45$, $w_{\text{grad}} = 0.30$, $w_{\text{flow}} = 0.25$.
  - Batas normalisasi: $\sigma_{\max} = 10.0\text{ cm}$, $\text{Var}(\Delta d)_{\max} = 20.0\text{ cm}^2$, $\text{Var}_{\text{flow},\max} = 100.0$.
  - Ambang batas kerapatan: $\text{NONE} < 0.25$, $\text{SPARSE} < 0.50$, $\text{MEDIUM} < 0.75$, $\text{DENSE} \ge 0.75$.
  - Nilai target PWM: $\text{NONE} = 0$, $\text{SPARSE} = 90$, $\text{MEDIUM} = 170$, $\text{DENSE} = 255$.

### `python/features.py`
- **Fungsi**: Modul pengolahan sinyal dan ekstraksi fitur statistik kanopi dari jendela data sensor.
- **Fungsi Utama**:
  - `gradient_variance(distances_cm)`: Menghitung variansi selisih diferensial berturutan dari jarak LiDAR menggunakan `np.var(np.diff(distances_cm))` untuk mengukur kekasaran permukaan daun.
  - `extract_window_features(window)`: Mengekstrak rata-rata jarak vertikal, standar deviasi jarak, variansi gradien, variansi magnitudo aliran optik ($\text{flow}_{\text{mag}} = \sqrt{x^2 + y^2}$), serta rata-rata kualitas tracking sensor optik.

### `python/vcs.py`
- **Fungsi**: Implementasi inti perhitungan *Vegetation Confidence Score* (VCS).
- **Fungsi Utama**:
  - `_norm(value, maximum)`: Menormalkan nilai metrik ke dalam rentang $0.0$ hingga $1.0$ dengan proteksi terhadap nilai negatif, nilai nol, pembagian tak terhingga, serta nilai `NaN`.
  - `calculate_vcs(features, config)`: Mengalikan masing-masing metrik ternormalisasi dengan bobot konfigurasinya dan menjumlahkannya menjadi skor komposit [0.0 - 1.0].
  - `classify(vcs, canopy_height_cm, config)`: Mengelompokkan skor ke kelas kepadatan (*NONE, SPARSE, MEDIUM, DENSE*) dan mengembalikan objek `VCSResult(score, density_class, duty_pwm)`. Memiliki proteksi khusus: jika estimasi tinggi kanopi $< 5.0\text{ cm}$, kelas dipaksa menjadi `NONE` (tanah terbuka/gulma datar).

### `python/prescription.py`
- **Fungsi**: Modul komputasi geospasial presisi untuk pemetaan resep semprot.
- **Fungsi Utama**:
  - `haversine_m(lat1, lon1, lat2, lon2)`: Menghitung jarak lengkung lingkaran besar permukaan bumi dalam satuan meter antara dua koordinat GPS lintang/bujur:
    $$a = \sin^2\left(\frac{\Delta\phi}{2}\right) + \cos(\phi_1)\cos(\phi_2)\sin^2\left(\frac{\Delta\lambda}{2}\right)$$
    $$d = 2 \cdot R \cdot \arcsin(\sqrt{a}) \quad (R = 6.371.000\text{ m})$$
  - `nearest_point(df, lat, lon)`: Melakukan pencarian titik preskripsi terdekat (*nearest neighbor lookup*) dari kumpulan titik pada peta preskripsi berdasarkan posisi aktual drone.

### `python/vario_process.py`
- **Fungsi**: Script antarmuka CLI (*Command-Line Interface*) untuk memproses file CSV telemetri mentah menjadi peta resep spasial final.
- **Cara Kerja**:
  Menerima argumen `--input` dan `--output`, membaca kolom telemetri sensor, membagi data ke dalam *sliding window* 10 sampel, mengekstrak fitur kanopi, menghitung VCS dan kelas kerapatan, kemudian mengekspor ringkasan titik koordinat rata-rata beserta target PWM ke file `prescription_map.csv`.

### `python/vario_processor.py` (36 KB)
- **Fungsi**: Mesin analitik tingkat lanjut yang menjadi otak pemrosesan data untuk server web `app.py`.
- **Fitur Utama**:
  - Membaca dan membersihkan berbagai variasi format CSV (termasuk konversi otomatis koordinat integer $10^7$ MAVLink ke derajat desimal).
  - Melakukan filter validasi penerbangan, menghitung total durasi misi, estimasi jarak tempuh, kecepatan rata-rata, dan statistik ketinggian drone.
  - Menghitung metrik analitik pertanian: distribusi persentase tutupan kanopi (persen lahan kosong, jarang, sedang, rapat), estimasi penghematan pestisida dibanding metode semprot konvensional (dosis konstan 100%), dan profil waktu ketinggian kanopi.
  - Menghasilkan peta satelit interaktif menggunakan pustaka Folium dengan marker poligon berwarna sesuai kelas kepadatan dan layer heatmap kerapatan vegetasi.

### `python/simulate_sensor.py`
- **Fungsi**: Generator dataset telemetri sintetis untuk memfasilitasi pengujian otomatis tanpa hardware drone.
- **Cara Kerja**:
  Menggunakan distribusi acak Gaussian (`np.random.default_rng`) dengan seed tetap (reproducible) untuk menghasilkan 1.000 titik sampel sensor LiDAR dan Optical Flow dengan mengasumsikan drone terbang konstan pada ketinggian 200 cm di atas 4 skenario tutupan kanopi yang berbeda.

### `python/lookup_simulator.py`
- **Fungsi**: Skrip simulasi pengujian pencarian resep semprot spasial secara *real-time*.
- **Cara Kerja**:
  Memuat file `prescription_map.csv`, kemudian menguji 4 koordinat uji yang mewakili area lahan berbeda untuk membuktikan bahwa pencarian jarak terdekat Haversine menghasilkan kelas kepadatan dan nilai PWM pompa yang tepat dan deterministik.

### `python/generate_heatmap.py` (42 KB)
- **Fungsi**: Generator peta GIS visual mandiri berbasis baris perintah.
- **Kemampuan Visualisasi**:
  1. Menghasilkan peta satelit interaktif HTML dengan layer peta Folium (OpenStreetMap / Google Satellite tiles) yang menampilkan jalur penerbangan berkode warna dosis semprot.
  2. Menghasilkan grafik komparasi 2D spasial scatter & kontur (.png) ketinggian kanopi.
  3. Menghasilkan visualisasi time-series time profile untuk data uji bangku lab indoor (koordinat lat/lon = 0).

### `python/app.py` & Subdirektori `templates/`, `static/`
- **`app.py`**: Aplikasi backend web berbasis **Flask** yang menyediakan REST API:
  - `GET /`: Menyajikan halaman antarmuka web upload data (`index.html`).
  - `POST /api/upload`: Menerima upload file CSV log scan drone, memproses analisis via `vario_processor.py`, dan mengembalikan data analitik dalam format JSON.
  - `GET /api/map/<session_id>`: Menyajikan tampilan peta satelit interaktif Folium dalam iframe.
  - `GET /api/profile/<session_id>`: Menyajikan gambar visualisasi grafik profil kanopi tanaman.
  - `GET /api/prescription/<session_id>`: Mengunduh file CSV peta preskripsi hasil generasi.
- **`templates/index.html`**: File struktur antarmuka web modern responsif dengan area drag-and-drop file CSV, panel ringkasan metrik statistik (durasi, rata-rata ketinggian, skor VCS, estimasi efisiensi pestisida), chart visual, dan penampil peta GIS.
- **`static/style.css`**: Lembar gaya tampilan visual berbasis dark-theme profesional, efek glassmorphism, indikator kartu status, dan tata letak grid responsif.
- **`static/app.js`**: Kode JavaScript frontend untuk menangani pengunggahan berkas secara asinkron (AJAX), parsing respons JSON, pembaruan elemen DOM dinamis, serta navigasi interaktif.

### `python/tests/` (Suite Pengujian Otomatis Pytest)
Suite pengujian ini menjamin keandalan matematika dan logika sistem sebelum firmware atau script dijalankan di lapangan.
- **`test_vcs.py` (11 Pengujian)**:
  - Menguji normalisasi clamped fitur kanopi ($0.0 \le \text{norm} \le 1.0$).
  - Memvalidasi pembobotan skor VCS dan batas atas 1.0.
  - Memvalidasi penanganan nilai `NaN`, `None`, dan nilai negatif agar tidak menyebabkan *runtime crash*.
  - Menguji batas ambang (*thresholds*) klasifikasi: batas bawah tanah kosong ($< 5\text{ cm}$ kanopi), batas SPARSE, MEDIUM, dan DENSE.
  - Memvalidasi konsistensi pemetaan nilai PWM pompa (0, 90, 170, 255).
- **`test_prescription.py` (10 Pengujian)**:
  - Memverifikasi ketelitian rumus jarak Haversine (jarak nol untuk titik yang sama, simetri jarak titik A ke B vs B ke A, dan akurasi jarak terhadap koordinat bumi nyata).
  - Menguji fungsi pencarian titik terdekat (`nearest_point`) pada berbagai kombinasi koordinat.
  - Memvalidasi perilaku toleransi radius jarak maksimum (cutoff).
- **`test_integration.py` (6 Pengujian)**:
  - Menguji alur kerja lengkap (*end-to-end integration*): menjalankan generator sensor sintetis, memproses data melalui sliding window, menghasilkan file `prescription_map.csv`, dan melakukan query lookup spasial terhadap hasil peta tersebut.
  - Memastikan seluruh 4 skenario tutupan (*NONE, SPARSE, MEDIUM, DENSE*) teridentifikasi secara akurat.

---

## 8. Matriks Alur Data & Hubungan Antar File

Tabel berikut menunjukkan bagaimana setiap file dalam proyek saling terhubung dan bertukar data:

| Tahapan Sistem | File Sumber / Modul | File Output / Target | Keterangan Hubungan Data |
| :--- | :--- | :--- | :--- |
| **Simulasi Data** | `python/simulate_sensor.py` | `data/simulated/sensor_samples.csv` | Menghasilkan data mentah LiDAR dan Optical Flow buatan untuk pengujian. |
| **Generasi Preskripsi** | `data/simulated/sensor_samples.csv` | `python/vario_process.py`<br>$\rightarrow$ `features.py`<br>$\rightarrow$ `vcs.py`<br>$\rightarrow$ `data/prescription/prescription_map.csv` | Memproses window data 10 sampel, mengekstrak fitur morfologi, menghitung skor VCS, dan mengekspor peta resep semprot. |
| **Simulasi Lookup** | `data/prescription/prescription_map.csv` | `python/lookup_simulator.py`<br>$\rightarrow$ `prescription.py` | Menguji akurasi pencarian titik GPS terdekat dan penetapan duty PWM pompa secara deterministik. |
| **Penerbangan Scan (ESP32)** | Telemetri MAVLink (Cube Orange+) | `esp32/VARIO_ESP32/VARIO_ESP32.ino`<br>$\rightarrow$ `mavlink_receiver.cpp`<br>$\rightarrow$ `feature_extractor.cpp`<br>$\rightarrow$ `vcs_engine.cpp`<br>$\rightarrow$ `sd_logger.cpp`<br>$\rightarrow$ `data/scan_001.csv` | Pada `MODE_SCAN`, ESP32 mengekstrak fluktuasi kanopi secara real-time dan menyimpan seluruh telemetri ke kartu SD tanpa mengaktifkan pompa. |
| **Penerbangan Semprot 2-Pass** | `data/prescription/prescription_map.csv` pada MicroSD | `esp32/VARIO_ESP32.ino`<br>$\rightarrow$ `sd_load_prescription()`<br>$\rightarrow$ `spray_queue.cpp`<br>$\rightarrow$ `safety.cpp`<br>$\rightarrow$ `pump_controller.cpp` | Pada `MODE_SPRAY`, ESP32 mencocokkan posisi GPS drone dengan titik preskripsi di MicroSD, mengantrekan semprotan dengan delay kecepatan, memverifikasi failsafe, lalu menyemprot. |
| **Penerbangan Semprot 1-Pass** | Data Sensor Realtime | `esp32/VARIO_ESP32.ino`<br>$\rightarrow$ `vcs_engine.cpp`<br>$\rightarrow$ `spray_queue.cpp`<br>$\rightarrow$ `pump_controller.cpp` | Pada `MODE_REALTIME`, dosis semprot ditentukan langsung dari skor VCS yang dihitung seketika tanpa memerlukan peta preskripsi awal. |
| **Analisis Web & Dashboard** | `data/scan_001.csv` | `python/app.py`<br>$\rightarrow$ `vario_processor.py`<br>$\rightarrow$ `templates/index.html`<br>$\rightarrow$ `static/app.js` | Mengunggah log CSV scan penerbangan, menampilkan statistik kanopi, efisiensi semprot, dan peta interaktif satelit GIS. |
| **Visualisasi Edukasi** | `docs/vario_algorithm_animation.html` | Browser Web via `jalankan_animasi.bat` | Visualisasi interaktif mandiri yang memperagakan seluruh mekanisme algoritma VARIO secara visual. |

---

## 9. Panduan Menjalankan Sistem

### A. Menjalankan Suite Pengujian Otomatis (Pytest)
Pastikan lingkungan virtual Python aktif, kemudian jalankan dari folder root atau folder `python/`:
```powershell
# Dari direktori root:
.\python\.venv\Scripts\python.exe -m pytest -o pythonpath=python -q python/tests

# Atau masuk ke folder python:
cd python
.\.venv\Scripts\python.exe -m pytest -q
```
*Hasil yang diharapkan*: **`27 passed`** (Semua unit test dan integration test berhasil).

### B. Menjalankan Pipeline Simulasi Peta Preskripsi
1. **Generate Data Sensor Sintetis**:
   ```powershell
   python python/simulate_sensor.py --output data/simulated/sensor_samples.csv
   ```
2. **Proses Fitur dan Hasilkan Peta Preskripsi**:
   ```powershell
   python python/vario_process.py --input data/simulated/sensor_samples.csv --output data/prescription/prescription_map.csv
   ```
3. **Uji Simulasi Lookup GPS Realtime**:
   ```powershell
   python python/lookup_simulator.py --map data/prescription/prescription_map.csv
   ```

### C. Menjalankan Dashboard Web VARIO
Untuk membuka antarmuka visual pengunggah dan penganalisis log penerbangan:
```powershell
cd python
python app.py
```
Buka browser dan akses alamat: `http://localhost:5000`

### D. Menjalankan Animasi Visual Interaktif Algoritma
Cukup klik dua kali file **`jalankan_animasi.bat`** di direktori root, atau jalankan via terminal:
```powershell
.\jalankan_animasi.bat
```
Browser akan otomatis terbuka menampilkan visualisasi simulasi kanopi dan penyemprotan presisi.
