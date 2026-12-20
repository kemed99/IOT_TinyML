# Catatan Kalibrasi, Pengkondisian Sinyal, dan Batas Klaim Mode Live vs Replay

Dokumen ini memenuhi **Bagian 8 (Tabel 8.1 & Bagian 8.3)** serta kelengkapan berkas `dok/catatan_kalibrasi.md` untuk perangkat **ESP32-S3 (`g01-b01`, COM13)**.

---

## 1. Perbedaan Larik Sensor Fisik dan Himpunan Data UCI D1

- **Himpunan data UCI D1 (*Gas Sensor Array Under Flow Modulation*)**: memakai **16 sensor Figaro TGS** (5 model × 2 suhu pemanas = 10 profil pengondisian) di dalam kamar uji 70 ml dengan ventilator Harvard Apparatus (modulasi aliran 5 tarikan/menit ≈ 0,08 Hz, 25 Hz sampling selama 5 menit, pengenceran 10 µL).
- **Perangkat keras di COM13 saat ini**: papan pengembangan **ESP32-S3 (revision v0.2, Flash 16 MB, MAC `e8:3d:c1:f1:bb:30`)** terhubung via USB-Serial/JTAG tanpa modul sensor gas Figaro eksternal ataupun ADS1115 I2C terpasang.
- **Konsekuensi teknis:**
  1. Model LDA (`P1-lda-v1`, 432 fitur) dilatih pada 432 fitur hasil tapis *flow modulation* UCI D1 dan **hanya sah dievaluasi terhadap label UCI pada mode `replay`**.
  2. Pembacaan mode `live` di papan memakai **ADC1 internal 12-bit (`GPIO1` / `s00` dan `GPIO2` / `s01`)** dengan atenuasi `11 dB` (rentang ukur 0–4095 LSB) untuk membuktikan rantai akuisisi perangkat keras `akuisisi.rs` berjalan nyata.
  3. Apabila larik sensor gas fisik (mis. MQ-2 / MQ-135 melalui pembagi tegangan atau Figaro via ADS1115) dihubungkan di kemudian hari, pembacaan mode `live` tetap **tidak boleh diklaim sebagai akurasi pengenalan gas D1** tanpa pengambilan data kalibrasi ulang dan pelatihan ulang pada larik sensor tersebut.

---

## 2. Pengaturan Waktu Pemanasan dan Pengkondisian Sinyal (Rancangan Hardware Mode Live)

Untuk koneksi larik sensor MOX (bila dipasangkan pada pin `GPIO1` & `GPIO2` atau kanal ADS1115):
- **Waktu pemanasan (*preheat / burn-in*) minimum:** ≥ 180 detik (3 menit) sebelum pembacaan dianggap stabil, atau ≥ 24 jam pada sensor baru sesuai lembar data sensor semikonduktor logam oksida.
- **Pembagi tegangan & proteksi pin ESP32-S3:** Tegangan masukan pin ADC1 ESP32-S3 dibatasi ≤ 3,3 V; sensor bertegangan pemanas 5 V (seperti MQ-2 / MQ-135 / TGS) wajib melalui pembagi tegangan (mis. 10 kΩ / 20 kΩ) dan suplai daya terpisah yang mampu menyuplai arus pemanas agar tidak memicu *brownout reset*.
- **Kondisi pengujian saat ini (`hasil/live_rekaman.csv`):** 20 sampel garis dasar tanpa paparan gas direkam pada suhu ruang laboratorium / kamar kerja biasa; pin `GPIO1` dan `GPIO2` dalam kondisi terbuka (*floating*), sehingga fluktuasi LSB yang terekam merepresentasikan derau dasar ADC1 tanpa sensor terpasang `[PERLU VERIFIKASI apabila sensor fisik + kamar gas terkalibrasi dipasang]`.
