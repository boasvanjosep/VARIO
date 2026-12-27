# VARIO ESP32 - Milestone 1 (M1) Changelog

> **Catatan:** Dokumen ini merangkum arsip **Milestone 1 (Exact Algorithm Port & Benchmark)**. Firmware utama pada [`VARIO_ESP32.ino`](VARIO_ESP32.ino) dan folder [`src/`](src/) kini telah berkembang menjadi implementasi 4 mode penuh (`REALTIME`, `MAPPING`, `TEST_PUMP`, `WALK_TEST`) dengan parser MAVLink v1/v2, antrean delay semprot, kontrol pompa LEDC, dan logger SD card.

Dokumen ini merangkum perubahan dan pembuatan file pada tahap **Milestone 1 (Exact Algorithm Port & Benchmark)** untuk memastikan algoritma Python berhasil dipindahkan ke C++ dengan hasil yang persis sama (*golden reference*) dan memiliki alat untuk mengukur *execution time* di ESP32.

## Struktur Folder & File yang Diubah/Dibuat

### 1. File Konfigurasi & Utama
* **[vario_config.h](vario_config.h)** — *Single source of truth* untuk parameter algoritma, threshold klasifikasi, mapping PWM, dan `WINDOW_SIZE = 10`.
* **[VARIO_ESP32.ino](VARIO_ESP32.ino)** — Pada tahap M1 disederhanakan untuk menjalankan `runBenchmark()` satu kali saat boot untuk pengukuran latensi CPU murni.

### 2. Algoritma (Porting dari Python)
* **[src/algorithm/feature_extractor.h](src/algorithm/feature_extractor.h)** & **[.cpp](src/algorithm/feature_extractor.cpp)** — Menggantikan `extract_window_features` dari `python/features.py` dengan rumus *population variance/std deviation* yang identik dengan default `numpy`.
* **[src/algorithm/vcs_engine.h](src/algorithm/vcs_engine.h)** & **[.cpp](src/algorithm/vcs_engine.cpp)** — Engine *stateless* untuk `vcsNorm()`, `calculateVCS()`, dan `classifyVCS()`.

### 3. Pengujian & Diagnostik
* **[diagnostics/benchmark.h](diagnostics/benchmark.h)** & **[.cpp](diagnostics/benchmark.cpp)** — Menjalankan 28 *unit test* terhadap *golden reference* Python serta mengukur latensi `micros()` (Min, Max, Average, P95, P99) sebanyak 1000 iterasi. *(Catatan: include path di `benchmark.cpp` masih mengarah ke `../algorithm/...` dari struktur pra-refaktor `src/`.)*

### 4. Modul Lain (Saat M1 Berupa Stub, Kini Telah Diimplementasikan)
* **[src/mavlink/mavlink_receiver.h](src/mavlink/mavlink_receiver.h)** & **[.cpp](src/mavlink/mavlink_receiver.cpp)**
* **[src/safety/safety.h](src/safety/safety.h)** & **[.cpp](src/safety/safety.cpp)**
* **[src/spray/pump_controller.h](src/spray/pump_controller.h)** & **[.cpp](src/spray/pump_controller.cpp)**
* **[src/storage/sd_logger.h](src/storage/sd_logger.h)** & **[.cpp](src/storage/sd_logger.cpp)**
