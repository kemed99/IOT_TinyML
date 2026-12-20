# Kontrak Topik dan Muatan MQTT — v1.0

| Butir | Isi |
|---|---|
| Mata kuliah | Teknologi IoT — penugasan kolaboratif 5A & 5C |
| Pihak 5A | Kelompok D1 / Device 1 (Zhafran Ahmed Luxmahdy / 2042241027) — himpunan data D1 (*Gas Sensor Array Under Flow Modulation*), tugas P1 klasifikasi 12 kelas |
| Acuan kontrak bersama | `Panduan_Penugasan_IoT_5A_5C.pdf` (Bagian 9 & Lampiran A) dan kontrak pasangan D1 (`iot5-enose-a1c3`) |
| Status | v1.0 (dibekukan sebelum implementasi kode pelatihan/firmware) |
| Tanggal | 2026-12-20 |

## 1. Infrastruktur Broker

| Butir | Nilai |
|---|---|
| Broker acuan | HiveMQ Cloud Serverless (atau broker lokal Mosquitto saat uji mandiri) |
| Alamat acuan | `84aec46d41534b009368ec20fc74362c.s1.eu.hivemq.cloud` (dapat diubah via konfigurasi lokal `.env`) |
| Port | 8883 (MQTT over TLS) / 1883 (hanya broker uji lokal) |
| TLS | Ya pada broker publik (HiveMQ Cloud) |
| Versi protokol MQTT | 5.0 / 3.1.1 kompatibel |
| Kredensial | Disuntikkan saat build/runtime dari `.env` / `rahasia.toml` (masuk `.gitignore`, tidak pernah di-commit) |
| Hak akses | Perangkat 5A hanya terbit ke `telemetry/*`, `event/*`, `state/online`, `ota/status`, `ota/ack`; langganan hanya ke `ota/offer`, `ota/chunk` |

## 2. Pola Topik

`iot5/{tenant}/{device_id}/{kategori}/{subtopik}`

| Komponen | Nilai default | Keterangan |
|---|---|---|
| `iot5` | tetap | Awalan seluruh mata kuliah |
| `{tenant}` | `a1-c3` | Pengenal pasangan kelompok (dapat disetel via `.env`) |
| `{device_id}` | `g01-b01` | Unik per papan (Device 1), tidak dipakai ulang |
| `{kategori}` | `telemetry`, `event`, `ota`, `state` | Kategori resmi |

## 3. Daftar Topik dan QoS

| Subtopik | Terbit | QoS | Retained | Laju maksimum |
|---|---|---|---|---|
| `telemetry/inference` | 5A | 1 | tidak | 1 pesan/detik |
| `telemetry/health` | 5A | 1 | tidak | 1 pesan/30 detik |
| `state/online` | 5A | 1 | ya | saat sambung (`boot`/`reconnect`) dan putus (`shutdown`/`will`) |
| `event/alarm` | 5A | 1 | tidak | dipicu kejadian, jeda minimum 10 detik per `jenis` |
| `telemetry/raw` | 5A | 0 | tidak | 10 pesan/detik (hanya mode `live`) |
| `ota/status` | 5A | 1 | tidak | dipicu transisi keadaan |
| `ota/ack` | 5A | 1 | tidak | satu per potongan |
| `ota/offer` | 5C | 1 | tidak | dipicu kampanye |
| `ota/chunk` | 5C | 1 | tidak | 20 pesan/detik (jeda minimum 50 ms) |

## 4. Medan Wajib pada Setiap Muatan

Ukuran maksimum **4096 byte** JSON UTF-8:
`schema_version` (`"1.0"`), `device_id`, `msg_id` (`{device_id}-{boot_id_8hex}-{seq_9dec}`), `ts` (ISO 8601 UTC atau `null` bila `ts_sync=false`), `ts_sync` (boolean), `uptime_ms` (integer >= 0), `fw_version`, `mode` (`"replay"` | `"live"`), `synthetic` (boolean).

## 5. Daftar Label Resmi P1 (D1, 12 Kelas)

| `label_idx` | `label` | `label_idx` | `label` |
|---:|---|---:|---|
| 0 | `eth-0.1` | 6 | `ace-0.1-eth-0.1` |
| 1 | `eth-0.3` | 7 | `ace-0.1-eth-0.3` |
| 2 | `eth-1` | 8 | `ace-0.3-eth-0.1` |
| 3 | `ace-0.1` | 9 | `ace-0.1-eth-1` |
| 4 | `ace-0.3` | 10 | `ace-1-eth-0.1` |
| 5 | `ace-1` | 11 | `air` |

## 6. Aturan Validasi Sisi Platform (5C)

- V1: Bukan JSON sah -> `surat_mati` (`json_tidak_sah`)
- V2: `schema_version` tidak dikenal -> `surat_mati` (`versi_tidak_dikenal`)
- V3: Medan wajib hilang -> `surat_mati` (`medan_hilang:<nama>`)
- V4: Tipe salah -> `surat_mati` (`tipe_salah:<nama>`)
- V5: `device_id` muatan != topik -> `surat_mati` (`id_tidak_cocok`)
- V6: Ukuran > 4096 byte -> `surat_mati` (`terlalu_besar`)
- V7: Duplikat `(device_id, msg_id)` -> diabaikan, naikkan penghitung `duplikat`
- V8: Nilai di luar rentang -> simpan dengan penanda (`di_luar_rentang` / `label_idx_tidak_sesuai`)

## Riwayat Versi

| Versi | Tanggal | Disetujui oleh | Perubahan |
|---|---|---|---|
| 1.0 | 2026-12-20 | 5A Device 1 / Selaras kontrak `iot5-enose-a1c3` | Dibekukan sesuai Lampiran A & `muatan_v1.0.json` |
