# Rangkuman Penugasan Teknologi IoT — Kelas 5A (Device 1 / Data 1)

**Identitas:** Zhafran Ahmed Luxmahdy (NRP `2042241027`), Rahma Aulia (NRP `2042241056`)  
**Peran Sistem:** Kelas 5A (Edge, Embedded Rust, TinyML) — `device_id`: `g01-b01`, `tenant`: `a1-c3`  
**Dataset & Tugas:** D1 (*Gas Sensor Array Under Flow Modulation*, UCI `id=308`, DOI `10.24432/C5BG7G`, CC BY 4.0) / Tugas **P1** (klasifikasi 12 kelas gas)  
**Target Perangkat Keras:** ESP32-S3 (`revision v0.2`, Flash 16 MB, 40 MHz, MAC `e8:3d:c1:f1:bb:30`) pada port **`COM13`**  
**Acuan Kontrak Bersama:** Diselaraskan dengan pasangan Kelas 5C (`https://github.com/Pauji-HQ/iot5-enose-a1c3/`)

---

## 1. Pemetaan Tugas dari Panduan & Repositori Rujukan

Berdasarkan `Panduan_Penugasan_IoT_5A_5C.pdf` dan repositori rujukan Kelas 5C (`IoT5_5C_3_M8` pada `iot5-enose-a1c3`), sistem dibagi menjadi dua sisi yang hanya terhubung melalui kontrak beku MQTT v1.0 dan kontrak OTA v1.0:

1. **Peran Kelas 5A (`IOT_TinyML`, dikerjakan di sini):**
   - Mengunduh dan memverifikasi integritas SHA-256 dataset UCI **D1**, menyusun kartu data lengkap (`K1`–`K8`), dan mencatat selisih terhadap metadata laman UCI.
   - Melatih model klasifikasi 12 kelas (`eth-0.1`, `eth-0.3`, `eth-1`, `ace-0.1`, `ace-0.3`, `ace-1`, `ace-0.1-eth-0.1`, `ace-0.1-eth-0.3`, `ace-0.3-eth-0.1`, `ace-0.1-eth-1`, `ace-1-eth-0.1`, `air`) tanpa kebocoran data memakai **`GroupKFold(n_splits=5)` menurut kolom `batch`** dan validasi silang bersarang (`n_splits_dalam=4`).
   - Membekukan manifes himpunan uji (`hasil/manifes_uji.json`) dan melakukan *commit* Git (`23a6caa`) sebelum penyetelan model dimulai.
   - Mengekspor bobot model terpilih secara otomatis dengan kuantisasi simetris `int8` ke `firmware/src/model.rs`, memenuhi anggaran memori papan.
   - Membangun firmware Rust modular `no_std` (`esp-hal` v1.1.2, `esp-bootloader-esp-idf` v0.5.0, `esp-radio` v0.18.0, `embassy-net` v0.8.0, `embedded-tls` v0.19.0, `rust-mqtt` v0.6.0) dengan partisi OTA A/B 2 MB (`firmware/partisi.csv`), lalu **deploy ke ESP32-S3 pada `COM13`**.
   - Membuktikan kesetaraan 100 vektor acuan, benchmark latensi ≥ 1.000 pengulangan, mode `replay`, mode `live`, dan 7 skenario mesin keadaan OTA (`T-OTA-01`–`T-OTA-07`), serta menghasilkan laporan PDF (`dok/laporan.pdf`) dan grafik `gnuplot` (`dok/gbr/*.pdf`) dari `.dat`.

2. **Keselarasan Kontrak dengan Kelas 5C (`iot5-enose-a1c3`):**
   - **Pola topik:** `iot5/a1-c3/g01-b01/{telemetry/inference, telemetry/health, telemetry/raw, event/alarm, state/online, ota/status, ota/ack, ota/offer, ota/chunk}`.
   - **Skema muatan (`kontrak/muatan_v1.0.json`):** 100% identik dengan skema validator platform 5C (teruji melalui `tools/uji_kontrak_lokal.py`), termasuk format `msg_id` (`{device_id}-{boot_id_8hex}-{seq_9dec}`), urutan `LABEL_P1` indeks `0..11`, batas ukuran `4096` byte, serta penanda `mode` dan `synthetic`.

---

## 2. Ringkasan Hasil Nyata dan Bukti Keterlacakan

### A. Audit Data D1 (`data/kartu_data_D1.md`, `hasil/audit_data_D1.json`)
- **`features.csv`** (SHA-256 `2bb992aded17f698e84dc34c86dfdb17e7bdbae64ae7ef60d8c3eb47e494f7a7`): **58** eksperimen, **439** kolom (**432** fitur + **7** metadata), 0 `NaN`/0 `Inf`, rentang `[-0.10879, 6.12976]`.
- **`rawdata.csv.gz`** (SHA-256 `ed2aae124aa733fd475af0ede16431252103e15644fb43d519bb322800c3925d`): **928** baris (`58 × 16 sensor`), **7.509** kolom (**7.500** titik sinyal `dR_t1..dR_t7500` pada 25 Hz), 0 `NaN`/0 `Inf`.
- **Selisih terhadap laman UCI & panduan yang ditemukan:**
  1. Pada kolom 12 kelas `lab` (Tugas P1), kelas paling jarang bukan `air` (8 sampel), melainkan `ace-1`, `ace-0.1-eth-1`, dan `ace-1-eth-0.1` (masing-masing hanya **3 sampel**).
  2. Nilai `120.432` atribut pada API UCI adalah jumlah `16 × 7.500` sinyal mentah + `432` fitur.
  3. ID eksperimen `exp` berada di rentang `100..181` namun hanya memuat 58 eksperimen valid.

### B. Pelatihan Python Bebas Kebocoran (`hasil/metrik_ringkasan_P1.json`, `hasil/skor_per_lipatan.csv`)
Evaluasi pada **Nested GroupKFold (5 lipatan luar × 4 lipatan dalam)**, `seed = 20262027`:

| Model | Macro-F1 (Rerata Lipatan) | Bal. Acc (Rerata Lipatan) | OOF Macro-F1 (58 Sampel) | Status |
|---|---:|---:|---:|---|
| `LinearDiscriminantAnalysis` (`P1-lda-v1`) | **0,7926 ± 0,1557** | **0,8099 ± 0,1598** | **0,7719** | **Terpilih** |
| `LogisticRegression` (Garis Dasar) | 0,7081 ± 0,2259 | 0,7609 ± 0,1759 | 0,7201 | Garis Dasar |
| `LinearSVC_Calibrated` | 0,4753 ± 0,1716 | 0,5409 ± 0,1648 | 0,4789 | Pembanding |
| `RidgeClassifier` | 0,4444 ± 0,1551 | 0,5157 ± 0,1485 | 0,4189 | Pembanding |

- **Uji Reproduktibilitas (`T-VAL-04`):** dua eksekusi `python src/latih.py` menghasilkan hash SHA-256 identik pada `hasil/metrik_ringkasan_P1.json` (`4886596ef7ae3994693331947557e9590dc6c512d34d55fe01b8ac85501d84f2`).
- **Uji Unit Pencegahan Kebocoran (`src/uji_unit.py`):** 3/3 tes lulus (`T-VAL-01`, `T-VAL-03`).

### C. Kuantisasi & Ekspor Rust (`hasil/bobot_terkuantisasi.json`, `firmware/src/model.rs`)
- **Anggaran Memori:** bobot terkuantisasi `int8` + skala & parameter penskalaan = **8.736 byte** (batas maksimum `32.768 byte`); penyangga kerja inferensi = **1.824 byte** (batas maksimum `8.192 byte`).
- **Determinisme Ekspor:** dua eksekusi `tools/ekspor_bobot.py` menghasilkan SHA-256 `firmware/src/model.rs` identik (`800a9c2fd10c886281c4fc23d18fcc48cae32fc9e49753b784b113f1439b60f3`) dengan `model_sha256` = `7b9b79c04d8347b5075166035084cdfc1f5b72be5c7c807396e6ed2d9631bb72`.
- **Simulasi `int8` di Python vs `f32` (100 vektor acuan):** selisih probabilitas maksimum `9,19e-18`, beda label `0/100`.

### D. Hasil Pengujian Langsung pada ESP32-S3 (`COM13`) (`hasil/log_serial_papan.txt`, `hasil/ringkasan_papan.json`)
Firmware rilis **`iot5-d1-tinyml` v1.0.0** (`hasil/fw_1.0.0.bin`, ukuran **1.240.736 byte** = 59,16% dari slot 2 MB, SHA-256 `2d12c342070e1c9ac75b8934c2075b694a1c1f58522cd47ab183928f45b4955f`) berhasil dikompilasi dan di-flash ke partisi `factory` (`0x20000`) pada **COM13**:

1. **Uji 100 Vektor Acuan (`T-INF-01`, `T-INF-02` — `hasil/uji_acuan_papan.csv`):**
   - Selisih probabilitas maksimum papan vs Python `f32`: **`6,00e-08`** (jauh di bawah ambang `0,02`).
   - Selisih rata-rata: **`6,00e-10`**.
   - Ketidaksepakatan label: **`0` dari `100` vektor** (**LULUS**).
2. **Benchmark Waktu Inferensi 1.000× (`T-INF-03` — `hasil/waktu_inferensi.csv`):**
   - Frekuensi CPU `240 MHz`, cache instruksi panas setelah 1× pemanasan:
   - Minimum = **`0,568 ms`** (`568 us`), Median = **`0,6515 ms`** (`651,5 us`), p95 = **`0,795 ms`** (`795 us`), Maksimum = **`0,860 ms`** (`860 us`) — jauh di bawah batas `10,0 ms`.
3. **Mode `replay` (`T-RPL-01` — `hasil/replay_hasil.csv`):**
   - **58/58** (`100,00%`) cuplikan nyata UCI D1 cocok pada papan *(membuktikan kesetaraan inferensi dan pra-pemrosesan di papan terhadap model ekspor; bukan klaim generalisasi gas ruangan nyata)*.
4. **Mode `live` (`T-LIV-01` — `hasil/live_rekaman.csv`, `dok/catatan_kalibrasi.md`):**
   - **20 sampel** ADC1 internal direkam tanpa paparan gas: `GPIO1` (`s00`, rerata `871,85 LSB`, rentang `[460, 1327]`) dan `GPIO2` (`s01`, rerata `192,90 LSB`, rentang `[10, 1223]`) sebagai bukti jalur akuisisi perangkat keras aktif.
5. **Uji Mesin Keadaan OTA (`T-OTA-01` s.d. `T-OTA-07` — `hasil/ota_status_T-OTA-01.log`..`07.log`):**
   - Ketujuh skenario (termasuk hash salah `FAILED`, timeout `FAILED`, penurunan versi ditolak `FAILED`, potongan ganda/tidak berurutan `CONFIRMED`, serta dua skenario rollback `T-OTA-04` dan `T-OTA-05` $\rightarrow$ `ROLLED_BACK`) **LULUS** pada objek `MesinOta` di ESP32-S3 menggunakan simulator slot RAM (`SlotMemSim`).

---

## 3. Struktur Berkas Penting di `IOT_TinyML`

- `README.md` — panduan build, versi alat, peta sumber angka, butir terbuka, dan pernyataan keamanan.
- `data/` — arsip & ekstrak dataset UCI D1 (`features.csv`, `rawdata.csv.gz`), `checksums.sha256`, `kartu_data_D1.md`.
- `src/` — skrip Python (`muat.py`, `bekukan_manifes.py`, `praproses.py`, `latih.py`, `evaluasi.py`, `uji_unit.py`, `konfigurasi.yaml`).
- `tools/` — otomasi (`ekspor_bobot.py`, `buat_vektor_acuan.py`, `penerbit_tiruan.py`, `uji_kontrak_lokal.py`, `tangkap_serial.py`, `siapkan_dat_laporan.py`, `buat_skema_pdf.py`).
- `kontrak/` — dokumen beku `kontrak_mqtt_v1.0.md`, `kontrak_ota_v1.0.md`, dan `muatan_v1.0.json`.
- `firmware/` — proyek Cargo Rust `no_std` modular (`Cargo.toml`, `Cargo.lock`, `partisi.csv`, `build.rs`, `src/{main,model,akuisisi,inferensi,telemetri,ota,jaringan,pengaturan,diagnostik,vektor_acuan,replay_data}.rs`).
- `hasil/` — seluruh keluaran CSV/JSON/LOG/SHA-256 dan biner rilis `fw_1.0.0.bin`.
- `dok/` — laporan akhir LaTeX (`laporan.tex`, `laporan.pdf`, `nilai.tex`, `referensi.bib`), skrip dan keluaran grafik vektor `gnuplot` (`gnuplot/*.gp`, `dat/*.dat`, `gbr/*.pdf`), `catatan_kalibrasi.md`, dan `skema_pengkondisian.pdf`.

---

## 4. Cara Mengaktifkan Telemetri Wi-Fi/MQTT & Status `[PERLU VERIFIKASI]`

Sesuai aturan keamanan Bagian 17, proyek ini **tidak** menyimpan kredensial Wi-Fi atau broker di dalam kode sumber maupun riwayat Git. Untuk menghubungkan ESP32-S3 (`COM13`) ke broker HiveMQ Cloud (atau Mosquitto lokal) bersama platform Kelas 5C:

1. Salin `.env.contoh` menjadi `.env` di `IOT_TinyML/` dan isi `WIFI_SSID`, `WIFI_PASS`, `MQTT_USER`, serta `MQTT_PASS`.
2. Build & flash ulang firmware ke COM13:
   ```powershell
   . "$env:USERPROFILE\export-esp.ps1"
   Set-Location firmware
   cargo build --release
   espflash flash --port COM13 --partition-table partisi.csv --flash-size 16mb target/xtensa-esp32s3-none-elf/release/iot5-d1-tinyml
   ```
3. Butir berstatus **`[PERLU VERIFIKASI]`** hingga sesi integrasi bersama mitra 5C dilakukan:
   - **`T-MQTT-06` & Uji Integrasi `I1`–`I6`:** sesi telemetri kontinu ≥ 30 menit ke broker TLS nyata dan kampanye OTA aktual pada partisi flash `ota_0`/`ota_1` dari server OTA 5C.
   - **Mode `live` dengan paparan gas fisik:** memerlukan koneksi larik sensor MOX + pembagi tegangan/ADS1115 dan kalibrasi ulang di kamar paparan gas.
