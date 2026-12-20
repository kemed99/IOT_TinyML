# Kontrak Manifes dan Protokol OTA — v1.0

Dokumen ini adalah kontrak resmi pembaruan firmware *over-the-air* (OTA) antara Kelas 5A (klien ESP32-S3) dan Kelas 5C (server platform), mengacu pada Bagian 10 & Lampiran B `Panduan_Penugasan_IoT_5A_5C.pdf` dan selaras dengan `iot5-enose-a1c3`.

## 1. Ruang Nama Topik OTA

Pola topik: `iot5/{tenant}/{device_id}/ota/{subtopik}`
- `ota/offer` (diterbitkan 5C, QoS 1): Manifes firmware baru.
- `ota/chunk` (diterbitkan 5C, QoS 1): Potongan biner firmware 1024 byte, tersandi `base64`.
- `ota/ack` (diterbitkan 5A, QoS 1): Konfirmasi penerimaan tiap potongan.
- `ota/status` (diterbitkan 5A, QoS 1): Laporan transisi 10 keadaan mesin klien OTA.

## 2. Format Manifes Firmware (`ota/offer`)

```json
{
  "schema_version": "1.0",
  "campaign_id": "ota-20261220-01",
  "device_id": "g01-b01",
  "ts": "2026-12-20T15:30:00Z",
  "fw_version": "1.0.1",
  "fw_version_code": 1,
  "fw_sha256": "<string_64_karakter_sha256_total_biner>",
  "fw_size_byte": 1256704,
  "chunk_size_byte": 1024,
  "chunk_count": 1228,
  "chunk_encoding": "base64",
  "min_fw_version_code": 0,
  "allow_downgrade": false,
  "timeout_unduh_s": 1800,
  "timeout_self_test_s": 120
}
```

Pemeriksaan wajib di perangkat:
1. `fw_version_code > fw_version_code_berjalan` kecuali `allow_downgrade == true` (jika gagal: `FAILED`, alasan `versi_turun`), serta `fw_version_code_berjalan >= min_fw_version_code` (jika gagal: `FAILED`, alasan `manifes_tidak_sah`).
2. `fw_size_byte <= kapasitas_slot_pasif` (jika gagal: `FAILED`, alasan `ukuran_melebihi_slot`, slot pasif tidak dihapus).
3. `chunk_count` diterima lengkap sebelum `timeout_unduh_s` habis (jika gagal: `FAILED`, alasan `unduh_tidak_lengkap`).
4. `fw_sha256` seluruh biner terverifikasi cocok sebelum slot pasif ditandai bootable (jika gagal: `FAILED`, alasan `hash_tidak_cocok`).

## 3. Format Potongan (`ota/chunk`) dan Idempotensi

```json
{
  "schema_version": "1.0",
  "campaign_id": "ota-20261220-01",
  "device_id": "g01-b01",
  "seq": 0,
  "total": 1228,
  "data": "<potongan_biner_base64>",
  "chunk_sha256": "<sha256_potongan_ini>"
}
```

Penulisan ke partisi flash slot pasif wajib idempoten pada offset `seq * chunk_size_byte`, serta melacak bitmap potongan yang diterima sehingga duplikat QoS 1 atau kedatangan tidak berurutan (`T-OTA-07`) tidak merusak biner akhir.

## 4. Mesin Keadaan Wajib (`ota/status`) dan `ota/ack`

Sepuluh keadaan wajib: `IDLE`, `OFFERED`, `DOWNLOADING`, `VERIFYING`, `READY_TO_BOOT`, `REBOOTING`, `SELF_TEST`, `CONFIRMED`, `FAILED`, `ROLLED_BACK`.

Muatan `ota/ack`:
```json
{"campaign_id": "ota-20261220-01", "seq": 0, "diterima": true, "chunk_hash_cocok": true}
```

## 5. Uji Mandiri Pasca-Boot dan Tata Letak Slot A/B (`firmware/partisi.csv`)

Setelah boot pertama dari slot baru (`SELF_TEST`), firmware menjalankan:
1. Pemeriksaan perangkat keras / akuisisi ADC.
2. Pemeriksaan inferensi vektor acuan tertanam terhadap keluaran acuan.
3. Pembentukan koneksi Wi-Fi & MQTT serta publikasi status.

Kegagalan salah satu langkah atau habisnya `timeout_self_test_s` memicu pemulihan slot sebelumnya (`otadata`) dan menerbitkan `ROLLED_BACK`.

## Riwayat Versi

| Versi | Tanggal | Disetujui oleh | Perubahan |
|---|---|---|---|
| 1.0 | 2026-12-20 | 5A Device 1 / Selaras kontrak `iot5-enose-a1c3` | Dibekukan sesuai Lampiran B |
