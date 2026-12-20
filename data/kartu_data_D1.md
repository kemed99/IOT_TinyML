# Kartu Data D1 — Gas Sensor Array Under Flow Modulation

Berkas ini disusun sebagai keluaran Milestone M1 sesuai **Bagian 4.3 (butir K1–K8)** pada `Panduan_Penugasan_IoT_5A_5C.pdf`. Seluruh hitungan pada dokumen ini diverifikasi langsung oleh skrip `src/muat.py` (tersimpan di `hasil/audit_data_D1.json`).

---

## K1. Identitas Resmi dan Sumber Data

| Butir | Keterangan |
|---|---|
| Nama resmi himpunan data | Gas Sensor Array Under Flow Modulation |
| Repositori resmi | UCI Machine Learning Repository (`id=308`) |
| Tautan resmi | https://archive.ics.uci.edu/dataset/308/gas+sensor+array+under+flow+modulation |
| Tautan unduh langsung | https://archive.ics.uci.edu/static/public/308/gas+sensor+array+under+flow+modulation.zip |
| Pengenal tetap (DOI) | `10.24432/C5BG7G` |
| Donatur | Alexander Vergara / Alexander Ziyatdinov & Jordi Fonollosa (tanggal donasi UCI: 2014-09-09) |
| Publikasi asal wajib sitasi | A. Ziyatdinov, J. Fonollosa, L. Fernández, A. Gutierrez-Gálvez, S. Marco, and A. Perera, *"Bioinspired early detection through gas flow modulation in chemo-sensory systems,"* Sensors and Actuators B: Chemical, vol. 206, pp. 538–547, 2015. |
| Lisensi | CC BY 4.0 (Creative Commons Attribution 4.0 International) |
| Tanggal unduh | 2026-12-20 |

---

## K2. Daftar Berkas, Ukuran, dan Hash SHA-256

Seluruh hash disimpan pada `data/checksums.sha256` dan diverifikasi ulang oleh `src/muat.py` sebelum pra-pemrosesan dan pelatihan dimulai.

| Nama berkas | Ukuran (byte) | SHA-256 |
|---|---|---|
| `gas+sensor+array+under+flow+modulation.zip` | 4.790.478 | `7b062960dbef1a9e8aefc62bc7dbac09bdadb8cbb40793cf2b8e122da1862f90` |
| `features.csv` | 206.294 | `2bb992aded17f698e84dc34c86dfdb17e7bdbae64ae7ef60d8c3eb47e494f7a7` |
| `rawdata.csv.gz` | 4.759.977 | `ed2aae124aa733fd475af0ede16431252103e15644fb43d519bb322800c3925d` |

---

## K3. Jumlah Baris dan Seri Waktu (Hasil Hitungan Sendiri)

Pemeriksaan dilakukan dengan `python src/muat.py --audit-raw` (pembacaan `rawdata.csv.gz` dilakukan bertahap dengan `chunk_size = 128`):

1. **`features.csv`**:
   - Jumlah baris data: **58** eksperimen/seri waktu (`exp` unik: 58, rentang ID `100` s.d. `181`).
   - Jumlah kolom total: **439** kolom (**7** kolom metadata + **432** kolom fitur).
2. **`rawdata.csv.gz`**:
   - Jumlah baris data: **928** baris (+ 1 baris *header* = 929 baris), tepat sama dengan **58 eksperimen × 16 sensor**.
   - Jumlah kolom total: **7.509** kolom (**9** kolom metadata + **7.500** kolom seri waktu `dR_t1`..`dR_t7500` pada 25 Hz selama 300 detik).

---

## K4. Daftar Kolom, Satuan, dan Peran

### `features.csv` (Berkas Masukan Model Utama)

| Kelompok Kolom | Nama / Pola | Jumlah | Satuan | Peran |
|---|---|---|---|---|
| Pengenal eksperimen | `exp` | 1 | integer (tanpa satuan) | Metadata indeks eksperimen |
| Pengenal kelompok | `batch` | 1 | kategori teks (`day-*-*`) | **Variabel pengelompokan (GroupKFold)** |
| Konsentrasi aseton | `ace_conc` | 1 | % vol (pengenceran 10 µL) | Metadata konsentrasi nominal |
| Konsentrasi etanol | `eth_conc` | 1 | % vol (pengenceran 10 µL) | Metadata konsentrasi nominal |
| Kategori gas kasar | `gas` | 1 | 4 kategori (`air`, `ethanol`, `acetone`, `mixture`) | Metadata kasar |
| Target klasifikasi 12 kelas | `lab` | 1 | 12 kategori label P1 | **Target (y)** |
| Kode warna plot | `col` | 1 | heksadesimal RRGGBB | Metadata visualisasi asal |
| Fitur respons maksimum | `S{1..16}_max` | 16 | adimensional, relatif $\Delta R / R_0$ | **Masukan (X)** |
| Fitur amplitudo frekuensi rendah | `S{1..16}_r{1..13}_Alf` | 208 | adimensional (Butterworth 0,01 Hz, 13 siklus awal) | **Masukan (X)** |
| Fitur amplitudo frekuensi tinggi | `S{1..16}_r{1..13}_Ahf` | 208 | adimensional (Butterworth 0,07 Hz, 13 siklus awal) | **Masukan (X)** |

Total kolom masukan $X$: $16 + 208 + 208 = \mathbf{432}$ fitur.

### `rawdata.csv.gz`

| Kolom | Jumlah | Keterangan & Satuan |
|---|---|---|
| `sensor`, `sample`, `exp`, `batch`, `ace_conc`, `eth_conc`, `gas`, `lab`, `col` | 9 | Metadata per pasangan (eksperimen, sensor 1..16) |
| `dR_t1` s.d. `dR_t7500` | 7.500 | Perubahan resistansi ternormalisasi $(R(t)-R_0)/R_0$ pada 25 Hz selama 5 menit (300 s) |

> **Keputusan pra-pemrosesan (Bagian 5.3.2):** Jalur pelatihan menggunakan **`features.csv`** (432 fitur resmi hasil rantai tapis median + Butterworth 0,01 Hz & 0,07 Hz atas 13 siklus awal sebagaimana didokumentasikan pada laman UCI), sedangkan `rawdata.csv.gz` diaudit penuh untuk memverifikasi kelengkapan 58 × 16 seri waktu dan batas nilai sinyal.

---

## K5. Distribusi Kelas (12 Kelas `lab`) dan Kelas Paling Jarang

Urutan indeks kelas diseragamkan dengan kontrak `kontrak_mqtt_v1.0.md` dan `muatan_v1.0.json` (`LABEL_P1`):

| `label_idx` | `lab` (Target P1) | Jumlah Total | `day-1-morning` | `day-2-morning` | `day-2-afternoon` | `day-3-morning` | `day-4-afternoon` |
|---:|---|---:|---:|---:|---:|---:|---:|
| 0 | `eth-0.1` | 6 | 2 | 1 | 1 | 1 | 1 |
| 1 | `eth-0.3` | 4 | 2 | 1 | 0 | 1 | 0 |
| 2 | `eth-1` | 5 | 2 | 1 | 1 | 1 | 0 |
| 3 | `ace-0.1` | 6 | 2 | 1 | 1 | 1 | 1 |
| 4 | `ace-0.3` | 6 | 3 | 0 | 1 | 1 | 1 |
| 5 | `ace-1` | **3** | 1 | 1 | 0 | 1 | 0 |
| 6 | `ace-0.1-eth-0.1` | 4 | 1 | 1 | 1 | 1 | 0 |
| 7 | `ace-0.1-eth-0.3` | 5 | 1 | 1 | 1 | 1 | 1 |
| 8 | `ace-0.3-eth-0.1` | 5 | 2 | 1 | 1 | 1 | 0 |
| 9 | `ace-0.1-eth-1` | **3** | 0 | 0 | 1 | 0 | 2 |
| 10 | `ace-1-eth-0.1` | **3** | 0 | 0 | 0 | 1 | 2 |
| 11 | `air` | 8 | 3 | 2 | 2 | 1 | 0 |
| — | **Total** | **58** | **19** | **10** | **10** | **11** | **8** |

- **Kelas paling jarang pada target 12 kelas (`lab`):** `ace-1`, `ace-0.1-eth-1`, dan `ace-1-eth-0.1` masing-masing hanya **3 sampel**.
- **Distribusi target kasar 4 kelas (`gas`):** `mixture` = 20, `ethanol` = 15, `acetone` = 15, `air` = 8.

---

## K6. Nilai Hilang, Nilai di Luar Rentang, dan Baris Dibuang

| Berkas | `NaN` | `Inf` / `-Inf` | Nilai minimum | Nilai maksimum | Baris dibuang |
|---|---:|---:|---:|---:|---:|
| `features.csv` | 0 | 0 | `-0.10879` | `6.12976` | **0** (seluruh 58 baris sah dipertahankan) |
| `rawdata.csv.gz` | 0 | 0 | `-0.15177` | `6.09739` | **0** (seluruh 928 baris sah dipertahankan) |

Catatan: nilai negatif kecil (hingga `-0.10879` pada fitur dan `-0.15177` pada sinyal mentah) wajar secara fisis pada respons $(R(t)-R_0)/R_0$ sensor semikonduktor logam oksida akibat fluktuasi garis dasar $R_0$ atau *overshoot* tapis Butterworth. Tidak ada baris yang dibuang.

---

## K7. Variabel Pengelompokan dan Alasan Pemilihan

- **Variabel pengelompokan:** kolom `batch` (5 kelompok: `day-1-morning` [19], `day-2-morning` [10], `day-2-afternoon` [10], `day-3-morning` [11], `day-4-afternoon` [8]).
- **Alasan:** Kelima batch direkam pada empat hari dan sesi berbeda sehingga hanyutan garis dasar (*drift*), kelembapan, serta kondisi kamar sensor hari itu tercetak pada seluruh pengukuran dalam satu batch. Pembagian acak per baris akan menempatkan pengukuran dari sesi hari yang sama di sisi latih dan sisi uji sekaligus (*group leakage*) dan menghasilkan evaluasi terlalu optimistis.
- **Konsekuensi ketidakhadiran kelas per lipatan:** Pada `GroupKFold(n_splits=5)` menurut `batch`, setiap batch uji memiliki antara 6 hingga 11 dari 12 kelas (mis. `day-4-afternoon` hanya memuat 6 kelas dan tidak memiliki sampel `air`). Sesuai Bagian 6.2.1 panduan, stratifikasi lintas batch **tidak dipaksakan**; kelas yang absen dicatat eksplisit per lipatan dan `Macro-F1` / `balanced_accuracy` dihitung atas kelas yang hadir pada lipatan uji tersebut.

---

## K8. Selisih Metadata Laman UCI & Panduan terhadap Hitungan Sendiri

1. **Kelas paling jarang (`air` vs `ace-1`/`ace-0.1-eth-1`/`ace-1-eth-0.1`):**
   - Panduan (Bagian 4.2.1 & 5.3.4) menyebut *"kelas air hanya memiliki 8 sampel"*.
   - **Temuan hitungan sendiri:** Benar bahwa `air` berjumlah **8 sampel** (paling sedikit pada kolom 4-kelas `gas`), **namun** pada target 12 kelas `lab` untuk Tugas P1 terdapat kelas yang lebih jarang lagi, yaitu `ace-1` (3), `ace-0.1-eth-1` (3), dan `ace-1-eth-0.1` (3).
2. **Jumlah atribut API UCI (`120.432`) vs berkas aktual:**
   - API UCI melaporkan `num_features = 120432` yang merupakan penjumlahan 120.000 titik sinyal mentah (`16 sensor × 7.500 titik`) ditambah 432 fitur pada `features.csv`. Berkas `features.csv` sendiri berdimensi `58 × 439` (7 metadata + 432 fitur), dan `rawdata.csv.gz` berdimensi `928 × 7.509` (9 metadata + 7.500 titik sinyal).
3. **Penomoran `exp` tidak berurutan:**
   - Kolom `exp` bernilai `100` hingga `181` (rentang 82 angka) namun hanya berisi **58** eksperimen valid; nomor yang absen tidak disertakan dalam arsip resmi UCI.
4. **Representasi sinyal `rawdata.csv.gz`:**
   - Kolom sinyal sudah bernama `dR_t1`..`dR_t7500` (sudah dinormalisasi relatif terhadap $R_0$, bukan nilai ADC mentah atau Ohm absolut), dengan rentang `[-0.15177, 6.09739]`.
