# IoT5 Kelas 5A — Device 1 / Data 1 (D1 Flow Modulation, Tugas P1)

Direktori ini berisi seluruh artefak sisi tepi (*edge*) **Kelas 5A** untuk **Device 1 (`g01-b01`, tenant `a1-c3`)** pada tugas pemodelan **P1** (*Gas Sensor Array Under Flow Modulation*, UCI D1, DOI: `10.24432/C5BG7G`), selaras dengan kontrak MQTT/OTA v1.0 pada repositori mitra Kelas 5C (`https://github.com/Pauji-HQ/iot5-enose-a1c3/`).

---

## 1. Identitas dan Pembagian Kerja Sebenarnya

- **Mata Kuliah:** Teknologi IoT — Semester Ganjil 2026/2027 (Departemen Teknik Instrumentasi, Fakultas Vokasi ITS)
- **Dosen Pengampu:** Ahmad Radhy, S.Si., M.Si.
- **Peran / Perangkat:** Kelas 5A — Device 1 (`device_id`: `g01-b01`, `tenant`: `a1-c3`, Dataset: D1 / Tugas P1)
- **Anggota & Pembagian Kerja Sebenarnya:**
  - **Zhafran Ahmed Luxmahdy (NRP 2042241027)** dan **Rahma Aulia (NRP 2042241056)** (Kelas 5A — Device 1 / Data 1): mengunduh dan mengaudit dataset UCI D1 (`src/muat.py`, `data/kartu_data_D1.md`), membekukan manifes uji (`src/bekukan_manifes.py`), merancang pra-pemrosesan bebas kebocoran & pelatihan nested `GroupKFold` (`src/praproses.py`, `src/latih.py`, `src/evaluasi.py`), mengimplementasikan ekspor kuantisasi `int8` otomatis (`tools/ekspor_bobot.py`, `tools/buat_vektor_acuan.py`), membangun firmware Rust `no_std` ESP32-S3 (`firmware/`), melakukan *deployment* & pengambilan log uji pada papan ESP32-S3 (`COM13`), serta menyusun grafik `gnuplot`, laporan `dok/laporan.tex`, dan rangkuman `.md`.

---

## 2. Perintah Tunggal Build, Pengujian, dan Kompilasi Laporan

- **Kompilasi Ulang Laporan PDF (dari direktori `dok/`):**
  ```bash
  pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex && bibtex laporan && pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex && pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex
  ```
- **Menjalankan Ulang Alur Python -> Ekspor Bobot -> Data Grafik:**
  ```powershell
  python src/muat.py --audit-raw --keluar-json hasil/audit_data_D1.json; python src/uji_unit.py; python src/latih.py; python src/evaluasi.py; python tools/ekspor_bobot.py; python tools/buat_vektor_acuan.py; python tools/siapkan_dat_laporan.py
  ```
- **Build & Flash Firmware Rust ke ESP32-S3 (`COM13`):**
  ```powershell
  . "$env:USERPROFILE\export-esp.ps1"; Set-Location firmware; cargo build --release; espflash flash --port COM13 --partition-table partisi.csv --flash-size 16mb target/xtensa-esp32s3-none-elf/release/iot5-d1-tinyml
  ```
  *(Opsional untuk mode MQTT jaringan: salin `.env.contoh` menjadi `.env`, isi `WIFI_SSID`, `WIFI_PASS`, `MQTT_USER`, dan `MQTT_PASS` sebelum menjalankan `cargo build --release`.)*

---

## 3. Daftar Versi Alat dan Pustaka

- **Python:** `3.11.9` (`Windows-10-10.0.26300-SP0`)
  - `numpy`: `2.2.6`, `pandas`: `2.3.3`, `scipy`: `1.17.1`, `scikit-learn`: `1.9.1`, `PyYAML`: `6.0.5`, `joblib`: `1.6.0`, `paho-mqtt`: `2.1.0`, `pyserial`: `3.5`, `matplotlib`: `3.11.1`
- **Rust & Toolchain Embedded:**
  - `rustc`: `1.95.0-nightly (95e5bda86 2026-04-15)` (channel `esp`, target `xtensa-esp32s3-none-elf`)
  - `espflash`: `4.4.0`
  - Crate utama (`firmware/Cargo.lock`): `esp-hal` `1.1.2`, `esp-bootloader-esp-idf` `0.5.0`, `esp-println` `0.17.0`, `esp-alloc` `0.10.0`, `esp-storage` `0.9.0`, `esp-rtos` `0.3.0`, `esp-radio` `0.18.0`, `embassy-executor` `0.10.0`, `embassy-net` `0.8.0`, `embedded-tls` `0.19.0`, `rust-mqtt` `0.6.0`, `serde` `1.0.230`, `serde_json` `1.0.157`, `sha2` `0.10.9`, `base64` `0.22.1`, `libm` `0.2.16`, `heapless` `0.8.0`
- **Visualisasi & Dokumen:**
  - `gnuplot`: `6.0 patchlevel 4`
  - Distribusi TeX: `MiKTeX-pdfTeX 4.21 (MiKTeX 25.4)`

---

## 4. Peta Berkas Keluaran ke Angka di Laporan (`dok/laporan.tex`)

Seluruh angka di `dok/laporan.tex` disisipkan otomatis melalui makro pada `dok/nilai.tex` (dibangkitkan oleh `tools/siapkan_dat_laporan.py`):

- **Data & Pembagian (`Section 2`):** `data/checksums.sha256`, `data/kartu_data_D1.md`, `hasil/audit_data_D1.json`, `hasil/manifes_uji.json` (+ `.sha256`), `hasil/uji_unit.log`.
- **Tabel 1 (`tbl:perbandingan_model`):** `hasil/metrik_ringkasan_P1.json`.
- **Tabel 2 (`tbl:per_lipatan`):** `hasil/skor_per_lipatan.csv`.
- **Tabel 3 (`tbl:dampak_kuantisasi`):** `hasil/metrik_ringkasan_P1.json`, `hasil/bobot_terkuantisasi.json`, `hasil/evaluasi_kuantisasi_python.json`, `hasil/uji_acuan_papan.csv`, `hasil/waktu_inferensi.csv`, `hasil/replay_hasil.csv`, `firmware/src/model.rs`.
- **Tabel 4 (`tbl:matriks_5a`):** seluruh berkas bukti di `hasil/` (`T-DAT-01` s.d. `T-LIV-01`).
- **Gambar 1 (`gbr:skor_lipatan`):** `dok/gbr/skor_per_lipatan.pdf` (`dok/dat/skor_per_lipatan.dat`, `dok/gnuplot/skor_per_lipatan.gp`).
- **Gambar 2 (`gbr:per_kelas`):** `dok/gbr/per_kelas_f1.pdf` (`dok/dat/per_kelas_f1.dat`, `dok/gnuplot/per_kelas_f1.gp`).
- **Gambar 3 (`gbr:waktu_cdf`):** `dok/gbr/waktu_inferensi_cdf.pdf` (`dok/dat/waktu_inferensi_cdf.dat`, `dok/gnuplot/waktu_inferensi_cdf.gp`).
- **Gambar 4 (`gbr:ota_timeline`):** `dok/gbr/ota_timeline.pdf` (`dok/dat/ota_timeline.dat`, `dok/gnuplot/ota_timeline.gp`).
- **Biner Firmware (`Section 5`):** `hasil/fw_1.0.0.bin` (+ `.sha256`, `hasil/firmware_bin_info.json`).

---

## 5. Daftar Butir yang Belum Selesai (Status Terbuka)

1. **`T-MQTT-06` & Uji Integrasi Lintas Kelas (`I1`–`I6`):** Sesi telemetri kontinu $\geq 30$ menit dari papan fisik ke broker HiveMQ Cloud TLS dan integrasi langsung ke platform 5C belum dijalankan karena kredensial Wi-Fi dan akun broker (`hardware_side`) tidak disimpan dalam proyek.
2. **Uji OTA Flash A/B End-to-End melalui Broker (`I3`–`I4`):** Uji `T-OTA-01`..`T-OTA-07` pada papan COM13 saat ini memverifikasi objek `MesinOta` terhadap slot simulasi RAM (`SlotMemSim`), sementara penulisan ke partisi flash `ota_0`/`ota_1` via jaringan menunggu koneksi broker aktif bersama server OTA 5C.
3. **Kalibrasi Sensor Gas Fisik Eksternal (`T-LIV-01` paparan gas):** Papan COM13 diuji tanpa modul Figaro TGS / ADS1115 terpasang; mode `live` baru merekam 20 sampel garis dasar pin ADC1 internal (`GPIO1` & `GPIO2`).

---

## 6. Daftar Pernyataan `[PERLU VERIFIKASI]`

1. **Koneksi Wi-Fi/MQTT langsung ke broker HiveMQ Cloud (`T-MQTT-06`):** Belum dapat diverifikasi pada COM13 sebelum kredensial lokal dimasukkan ke `.env`.
2. **Kampanye OTA aktual pada partisi flash `ota_0`/`ota_1` bersama server OTA 5C:** Memerlukan broker MQTT aktif dan unggahan biner dari server OTA 5C.
3. **Pengujian paparan gas nyata mode `live` (`dok/catatan_kalibrasi.md`):** Memerlukan larik sensor gas fisik + rangkaian pembagi tegangan/ADS1115 serta kamar paparan gas terkalibrasi.

---

## 7. Pernyataan Bebas Kredensial

Direktori ini beserta riwayat *commit* Git bebas dari kata sandi, token, kunci privat, maupun sertifikat klien. Hanya templat kosong `.env.contoh` dan `rahasia.example.toml` yang disertakan, sedangkan berkas rahasia lokal (`.env`, `rahasia.toml`, `rahasia.local`) dikecualikan melalui `.gitignore`.
