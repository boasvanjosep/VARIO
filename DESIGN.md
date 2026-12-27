# DESIGN.md

- **Produk:** VARIO — Variable-Rate Precision Spray Drone System (firmware ESP32 WROOM-32, jembatan telemetri MAVLink v1/v2, dan analitik lokal Flask + Folium).
- **Pengguna:** Engineer robotika, pembimbing/rekruter teknis, dan peneliti pertanian presisi yang membaca repositori GitHub.
- **Tugas utama:** Memahami arsitektur terpisah (*Flight Domain* vs *Spray Domain*), geometri kompensasi delay `0.30 m`, dan *tech stack* per layer dalam kurang dari 3 detik.
- **Tiga kata sifat:** Presisi, tenang, dapat diverifikasi.
- **Referensi (dan apa yang diambil):** Gambar skematik teknik / *interface control document* (ICD) avionik — mengambil struktur tabel berlapis dengan garis *hairline*, disiplin satu warna aksen, dan angka monospace tabular, tanpa hiasan neon atau *card* berlebih.

## Warna (peran: hex & rasio kontras WCAG 2.2)

Sumber warna berasal dari dunia produk nyata: kertas gambar teknik, daun/kanopi padi, logam avionik, serta sinyal peringatan keselamatan lapangan.

| Peran | Hex | Pemakaian | Kontras Teruji (`cek_kontras.py`) |
| :--- | :--- | :--- | :--- |
| `background` | `#f6f7f5` | Kanvas luar kertas drafting bernuansa sage tipis | — |
| `surface` | `#ffffff` | Bidang utama diagram dan sel data | — |
| `surface-subtle` | `#f1f3f0` | Latar panel netral / sel `NONE` | — |
| `teks` | `#18181b` | Judul, nama modul, nilai utama | `17.72:1` di `#ffffff` (AA) |
| `teks-sekunder` | `#4a4f4a` | Deskripsi, spesifikasi teknis, label sumbu | `8.37:1` di `#ffffff`, `7.50:1` di `#f1f3f0` (AA) |
| `border-ui` | `#868d85` | Batas kotak blok/tabel/sumbu grafik bermakna | `3.41:1` di `#ffffff` (SC 1.4.11) |
| `border-hairline` | `#d8dcd6` | Garis pemisah dekoratif antarbaris/grid | Dekoratif |
| `aksen` | `#166534` / `#14532d` | Kanopi padi, `vcs_engine`, indikator hasil lulus | `7.13:1` di `#ffffff`, `8.28:1` di `#eef6f0` (AA) |
| `aksen-tipis` | `#eef6f0` | Latar penyorot `vcs_engine` dan blok `pytest` | — |
| `status-peringatan` | `#9a3412` (tint `#fef6ee`) | Khusus batas isolasi MAVLink dan dimensi `0.30 m` | `7.31:1` di `#ffffff`, `6.83:1` di `#fef6ee` (AA) |
| `status-blokir` | `#991b1b` (tint `#fef2f2`) | Khusus `safety.cpp` fail-closed dan status `PWM 0` | `8.31:1` di `#ffffff`, `7.60:1` di `#fef2f2` (AA) |

Aturan **SC 1.4.1**: kelas kerapatan pada *prescription grid* tidak hanya dibedakan warna, tetapi juga menampilkan angka PWM (`0`, `65`, `85`, `110`) dan arsiran diagonal untuk area kosong (`NONE`).

## Tipografi

- **Font judul & isi:** `'Helvetica Neue', Inter, Arial, sans-serif` (grotesk netral, bobot `400 / 600 / 700 / 800`, jelas dibaca pada ukuran kecil).
- **Font spesifikasi & angka:** `ui-monospace, SFMono-Regular, Menlo, monospace` (angka tabular `0/65/85/110`, baud rate `115200`, nama file `.cpp/.py`, pin `GPIO25`).
- **Skala pada kanvas `1280×720`:** Judul utama `28px`, judul bagian/tier `15–16px`, isi/nama modul `11.5–13px`, label monospace minimum `10px` (tidak ada label di bawah `10px` kecuali anotasi sumbu sekunder `9.5px`).

## Layout

- **Fokus utama:** Diagram sistem (`vario_system_architecture.svg`) menonjolkan pemisahan keselamatan *Flight Domain* ↔ *Spray Domain* serta kompensasi delay `0.30 m`; diagram tech stack (`vario_tech_stack.svg`) menonjolkan alur data berurutan `01 → 04`.
- **Struktur:** Margin luar konsisten, garis *hairline* horizontal sebagai pemisah utama (tanpa menumpuk *card* berborder untuk setiap item di matriks tech stack).
- **Elemen pembeda:** Skematik ortografik potongan samping quadcopter dengan garis ukur `d = 0.30 m` dan grafik tangga PWM yang **proporsional** terhadap skala `0–255`.

## Hindari

- Latar gelap + aksen neon, gradien ungu-biru, glow, atau glassmorphism.
- Membungkus setiap item dengan kotak *card* berikon yang identik.
- Label *ALL CAPS* di atas judul, emoji/ikon robot dekoratif, atau slogan kosong.
- Statistik ilustratif palsu — seluruh angka merujuk langsung ke repo (`3,687 rows`, `4 modes`, `24 passed`, `PWM 0/65/85/110`, `25 Hz`).
