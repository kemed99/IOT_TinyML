// Pengujian di papan ESP32-S3:
// 1. 100 vektor acuan (T-INF-01 & T-INF-02)
// 2. Pengukuran waktu inferensi >= 1000 pengulangan (T-INF-03)
// 3. Mode replay penuh atas 58 cuplikan UCI D1 (T-RPL-01)
// 4. Mode live pembacaan ADC1 tanpa paparan (T-LIV-01)
// 5. Uji mesin keadaan OTA T-OTA-01 .. T-OTA-07 (termasuk 2 rollback)

use alloc::format;
use alloc::string::String;
use alloc::vec;
use alloc::vec::Vec;
use base64::engine::general_purpose::STANDARD as B64;
use base64::Engine;
use esp_hal::time::Instant;
use esp_println::println;
use sha2::{Digest, Sha256};

use crate::akuisisi::AkuisisiAdc;
use crate::inferensi::inferensi;
use crate::model::{LABEL_KELAS, MODEL_ID, MODEL_SHA256};
use crate::ota::{MesinOta, PenyimpananSlotOta, StateOta, sha256_hex};
use crate::pengaturan::{
    AMBANG_BEDA_LABEL_MAKS, AMBANG_SELISIH_SKOR_MAKS, DEVICE_ID, FW_VERSION, FW_VERSION_CODE,
};
use crate::replay_data::{DATA_REPLAY, JUMLAH_REPLAY};
use crate::vektor_acuan::{
    JUMLAH_VEKTOR_ACUAN, KELUARAN_ACUAN_IDX, KELUARAN_ACUAN_PROB, SUMBER_VEKTOR, VEKTOR_UJI,
};

pub fn jalankan_uji_acuan() -> (f32, f32, u32, bool) {
    println!("=== MULAI UJI_ACUAN (N={}) ===", JUMLAH_VEKTOR_ACUAN);
    println!("UJI_ACUAN_HEADER,idx,sumber,pred_idx,pred_label,acuan_idx,acuan_label,skor_maks,selisih_prob_maks,latensi_us");

    let mut selisih_maks: f32 = 0.0;
    let mut jumlah_selisih: f64 = 0.0;
    let mut beda_label: u32 = 0;

    for i in 0..JUMLAH_VEKTOR_ACUAN {
        let t0 = Instant::now();
        let hasil = inferensi(&VEKTOR_UJI[i]);
        let lat_us = t0.elapsed().as_micros();

        let acuan_idx = KELUARAN_ACUAN_IDX[i] as usize;
        let acuan_prob = &KELUARAN_ACUAN_PROB[i];

        let mut delta_i: f32 = 0.0;
        for c in 0..hasil.skor.len() {
            let d = libm::fabsf(hasil.skor[c] - acuan_prob[c]);
            if d > delta_i {
                delta_i = d;
            }
        }
        if delta_i > selisih_maks {
            selisih_maks = delta_i;
        }
        jumlah_selisih += delta_i as f64;
        if hasil.label_idx != acuan_idx {
            beda_label += 1;
        }

        println!(
            "UJI_ACUAN,{},{},{},{},{},{},{:.6},{:.8},{}",
            i,
            SUMBER_VEKTOR[i],
            hasil.label_idx,
            hasil.label,
            acuan_idx,
            LABEL_KELAS[acuan_idx],
            hasil.skor_maks,
            delta_i,
            lat_us
        );
        if i % 10 == 9 {
            let pause = Instant::now();
            while pause.elapsed().as_millis() < 2 {}
        }
    }

    let selisih_rerata = (jumlah_selisih / JUMLAH_VEKTOR_ACUAN as f64) as f32;
    let lulus = selisih_maks <= AMBANG_SELISIH_SKOR_MAKS && beda_label <= AMBANG_BEDA_LABEL_MAKS;
    println!(
        "RINGKASAN_UJI_ACUAN,model_id={},sha256={},total={},selisih_maks={:.8},selisih_rerata={:.8},beda_label={},ambang_skor={:.4},ambang_beda={},status={}",
        MODEL_ID,
        MODEL_SHA256,
        JUMLAH_VEKTOR_ACUAN,
        selisih_maks,
        selisih_rerata,
        beda_label,
        AMBANG_SELISIH_SKOR_MAKS,
        AMBANG_BEDA_LABEL_MAKS,
        if lulus { "LULUS" } else { "GAGAL" }
    );
    (selisih_maks, selisih_rerata, beda_label, lulus)
}

pub fn jalankan_benchmark_latensi(jumlah_iterasi: usize) -> (u64, u64, u64) {
    println!(
        "=== MULAI BENCHMARK_LATENSI (N={}, CPU=240MHz, cache_keadaan=panas_setelah_1_pemanasan) ===",
        jumlah_iterasi
    );
    println!("WAKTU_INFERENSI_HEADER,iterasi,latensi_us");

    // 1 kali pemanasan agar cache instruksi & cabang berada pada keadaan panas yang tercatat eksplisit
    let _ = core::hint::black_box(inferensi(&VEKTOR_UJI[0]));

    let mut sampel = vec![0u64; jumlah_iterasi];
    for i in 0..jumlah_iterasi {
        let v = &VEKTOR_UJI[i % JUMLAH_VEKTOR_ACUAN];
        let t0 = Instant::now();
        let out = inferensi(v);
        let us = t0.elapsed().as_micros();
        core::hint::black_box(out.label_idx);
        sampel[i] = us;
    }

    for (i, &us) in sampel.iter().enumerate() {
        println!("WAKTU_INFERENSI,{},{}", i, us);
        if i % 16 == 15 {
            let pause = Instant::now();
            while pause.elapsed().as_millis() < 2 {}
        }
    }

    sampel.sort_unstable();
    let median = sampel[jumlah_iterasi / 2];
    let idx_p95 = ((jumlah_iterasi - 1) * 95) / 100;
    let p95 = sampel[idx_p95];
    let maks = sampel[jumlah_iterasi - 1];
    let min = sampel[0];

    println!(
        "RINGKASAN_WAKTU_INFERENSI,n={},cpu_mhz=240,cache=panas,min_us={},median_us={},p95_us={},maks_us={}",
        jumlah_iterasi, min, median, p95, maks
    );
    (median, p95, maks)
}

pub fn jalankan_mode_replay_lokal() {
    println!("=== MULAI MODE_REPLAY (N={}) ===", JUMLAH_REPLAY);
    println!("REPLAY_HASIL_HEADER,idx,sumber,cuplikan_uji,acuan_idx,acuan_label,pred_idx,pred_label,skor_maks,latensi_us,cocok");

    let mut cocok = 0u32;
    for i in 0..JUMLAH_REPLAY {
        let item = &DATA_REPLAY[i];
        let t0 = Instant::now();
        let out = inferensi(&item.fitur);
        let lat_us = t0.elapsed().as_micros();
        let acuan_idx = item.label_acuan_idx as usize;
        let is_match = out.label_idx == acuan_idx;
        if is_match {
            cocok += 1;
        }
        println!(
            "REPLAY_HASIL,{},{},{},{},{},{},{},{:.6},{},{}",
            i,
            item.sumber,
            item.cuplikan_uji,
            acuan_idx,
            LABEL_KELAS[acuan_idx],
            out.label_idx,
            out.label,
            out.skor_maks,
            lat_us,
            is_match
        );
        if i % 10 == 9 {
            let pause = Instant::now();
            while pause.elapsed().as_millis() < 2 {}
        }
    }
    println!(
        "RINGKASAN_MODE_REPLAY,total={},cocok={},proporsi={:.4}",
        JUMLAH_REPLAY,
        cocok,
        (cocok as f32) / (JUMLAH_REPLAY as f32)
    );
}

pub fn jalankan_mode_live_lokal(adc: &mut AkuisisiAdc<'_>, jumlah_sampel: usize) {
    println!("=== MULAI MODE_LIVE (N={}, kanal=s00_gpio1,s01_gpio2, tanpa_paparan_gas) ===", jumlah_sampel);
    println!("LIVE_REKAMAN_HEADER,idx,uptime_ms,adc_s00_lsb,adc_s01_lsb,tegangan_s00_mv,tegangan_s01_mv");

    let mut sum0: i64 = 0;
    let mut sum1: i64 = 0;
    let mut min0: i32 = i32::MAX;
    let mut max0: i32 = i32::MIN;
    let mut min1: i32 = i32::MAX;
    let mut max1: i32 = i32::MIN;

    for i in 0..jumlah_sampel {
        let up_ms = Instant::now().duration_since_epoch().as_millis();
        let [a0, a1] = adc.baca_lsb();
        let mv0 = (a0 * 3300) / 4095;
        let mv1 = (a1 * 3300) / 4095;
        sum0 += a0 as i64;
        sum1 += a1 as i64;
        if a0 < min0 { min0 = a0; }
        if a0 > max0 { max0 = a0; }
        if a1 < min1 { min1 = a1; }
        if a1 > max1 { max1 = a1; }
        println!("LIVE_REKAMAN,{},{},{},{},{},{}", i, up_ms, a0, a1, mv0, mv1);

        // Jeda ~50 ms antar sampel
        let start = Instant::now();
        while start.elapsed().as_millis() < 50 {}
    }

    println!(
        "RINGKASAN_MODE_LIVE,n={},s00_rerata_lsb={:.2},s00_rentang=[{},{}],s01_rerata_lsb={:.2},s01_rentang=[{},{}]",
        jumlah_sampel,
        (sum0 as f32) / (jumlah_sampel as f32),
        min0,
        max0,
        (sum1 as f32) / (jumlah_sampel as f32),
        min1,
        max1
    );
}

/// Slot memori simulasi untuk memverifikasi mesin keadaan T-OTA-01 .. T-OTA-07 di papan ESP32-S3.
struct SlotMemSim {
    buf: Vec<u8>,
    kapasitas: u32,
    aktif: &'static str,
    pasif: &'static str,
    siap_boot: bool,
    terkonfirmasi: bool,
    rolled_back: bool,
}

impl SlotMemSim {
    fn new(kapasitas: u32) -> Self {
        Self {
            buf: vec![0xffu8; kapasitas as usize],
            kapasitas,
            aktif: "A",
            pasif: "B",
            siap_boot: false,
            terkonfirmasi: false,
            rolled_back: false,
        }
    }
}

impl PenyimpananSlotOta for SlotMemSim {
    fn kapasitas_slot_byte(&self) -> u32 {
        self.kapasitas
    }

    fn slot_aktif_nama(&self) -> &'static str {
        self.aktif
    }

    fn slot_pasif_nama(&self) -> &'static str {
        self.pasif
    }

    fn hapus_slot_pasif(&mut self) -> Result<(), &'static str> {
        self.buf.fill(0xff);
        self.siap_boot = false;
        Ok(())
    }

    fn tulis_potongan(&mut self, offset: u32, data: &[u8]) -> Result<(), &'static str> {
        let start = offset as usize;
        let end = start + data.len();
        if end > self.buf.len() {
            return Err("ukuran_melebihi_slot");
        }
        self.buf[start..end].copy_from_slice(data);
        Ok(())
    }

    fn hitung_sha256_slot(&mut self, total_len: u32) -> Result<[u8; 32], &'static str> {
        let mut h = Sha256::new();
        h.update(&self.buf[..total_len as usize]);
        Ok(h.finalize().into())
    }

    fn tandai_siap_boot(&mut self) -> Result<(), &'static str> {
        self.siap_boot = true;
        Ok(())
    }

    fn konfirmasi_slot_aktif(&mut self) -> Result<(), &'static str> {
        self.aktif = "B";
        self.pasif = "A";
        self.terkonfirmasi = true;
        Ok(())
    }

    fn rollback_ke_slot_lama(&mut self) -> Result<(), &'static str> {
        self.aktif = "A";
        self.pasif = "B";
        self.siap_boot = false;
        self.rolled_back = true;
        Ok(())
    }
}

fn cetak_riwayat_ota(kode: &str, ota: &MesinOta, slot: &SlotMemSim) {
    for t in &ota.riwayat {
        println!(
            "OTA_LOG,{},{},{},{},{},{},slot_aktif={},fw_berjalan={}",
            kode,
            t.state_sebelumnya.map(|s| s.as_str()).unwrap_or("NONE"),
            t.state.as_str(),
            t.alasan.as_deref().unwrap_or("null"),
            t.chunk_diterima,
            t.chunk_total,
            slot.slot_aktif_nama(),
            FW_VERSION
        );
        let pause = Instant::now();
        while pause.elapsed().as_millis() < 2 {}
    }
}

fn buat_offer_json(
    cid: &str,
    fw_ver: &str,
    fw_code: u32,
    sha: &str,
    size: u32,
    chunk_sz: u32,
    chunk_cnt: u32,
    allow_downgrade: bool,
    timeout_unduh_s: u32,
) -> String {
    format!(
        "{{\"schema_version\":\"1.0\",\"campaign_id\":\"{}\",\"device_id\":\"{}\",\"fw_version\":\"{}\",\"fw_version_code\":{},\"fw_sha256\":\"{}\",\"fw_size_byte\":{},\"chunk_size_byte\":{},\"chunk_count\":{},\"chunk_encoding\":\"base64\",\"min_fw_version_code\":0,\"allow_downgrade\":{},\"timeout_unduh_s\":{},\"timeout_self_test_s\":30}}",
        cid, DEVICE_ID, fw_ver, fw_code, sha, size, chunk_sz, chunk_cnt, allow_downgrade, timeout_unduh_s
    )
}

fn buat_chunk_json(cid: &str, seq: u32, total: u32, payload: &[u8]) -> String {
    let b64 = B64.encode(payload);
    let csha = sha256_hex(payload);
    format!(
        "{{\"schema_version\":\"1.0\",\"campaign_id\":\"{}\",\"device_id\":\"{}\",\"seq\":{},\"total\":{},\"data\":\"{}\",\"chunk_sha256\":\"{}\"}}",
        cid, DEVICE_ID, seq, total, b64, csha
    )
}

pub fn jalankan_uji_ota_simulasi() {
    println!("=== MULAI UJI_OTA_ONBOARD (T-OTA-01..T-OTA-07) ===");
    println!("OTA_LOG_HEADER,skenario,state_sebelumnya,state,alasan,chunk_diterima,chunk_total,slot_aktif,fw_berjalan");

    let fw_dummy: [u8; 512] = core::array::from_fn(|i| ((i * 37 + 13) & 0xff) as u8);
    let fw_sha = sha256_hex(&fw_dummy);

    // T-OTA-01: Pembaruan normal berhasil (IDLE -> CONFIRMED)
    {
        let mut slot = SlotMemSim::new(2048);
        let mut ota = MesinOta::new();
        let offer = buat_offer_json("ota-t01", "1.0.1", FW_VERSION_CODE + 1, &fw_sha, 512, 256, 2, false, 60);
        ota.terima_offer(&mut slot, offer.as_bytes(), 1000);
        let c0 = buat_chunk_json("ota-t01", 0, 2, &fw_dummy[..256]);
        let c1 = buat_chunk_json("ota-t01", 1, 2, &fw_dummy[256..]);
        let a0 = ota.terima_chunk(&mut slot, c0.as_bytes()).unwrap();
        let a1 = ota.terima_chunk(&mut slot, c1.as_bytes()).unwrap();
        assert!(a0.diterima && a0.chunk_hash_cocok && a1.diterima && a1.chunk_hash_cocok);
        assert_eq!(ota.state, StateOta::Rebooting);
        let final_st = ota.jalankan_self_test(&mut slot, true, true, true, false);
        assert_eq!(final_st, StateOta::Confirmed);
        cetak_riwayat_ota("T-OTA-01", &ota, &slot);
    }

    // T-OTA-02: Manifes dengan hash total salah -> FAILED, slot aktif utuh
    {
        let mut slot = SlotMemSim::new(2048);
        let mut ota = MesinOta::new();
        let bad_sha = "f".repeat(64);
        let offer = buat_offer_json("ota-t02", "1.0.1", FW_VERSION_CODE + 1, &bad_sha, 512, 256, 2, false, 60);
        ota.terima_offer(&mut slot, offer.as_bytes(), 2000);
        let c0 = buat_chunk_json("ota-t02", 0, 2, &fw_dummy[..256]);
        let c1 = buat_chunk_json("ota-t02", 1, 2, &fw_dummy[256..]);
        let _ = ota.terima_chunk(&mut slot, c0.as_bytes());
        let _ = ota.terima_chunk(&mut slot, c1.as_bytes());
        assert_eq!(ota.state, StateOta::Failed);
        assert_eq!(slot.slot_aktif_nama(), "A");
        cetak_riwayat_ota("T-OTA-02", &ota, &slot);
    }

    // T-OTA-03: Unduhan terputus di tengah -> timeout FAILED -> kembali IDLE
    {
        let mut slot = SlotMemSim::new(2048);
        let mut ota = MesinOta::new();
        let offer = buat_offer_json("ota-t03", "1.0.1", FW_VERSION_CODE + 1, &fw_sha, 512, 256, 2, false, 10);
        ota.terima_offer(&mut slot, offer.as_bytes(), 3000);
        let c0 = buat_chunk_json("ota-t03", 0, 2, &fw_dummy[..256]);
        let _ = ota.terima_chunk(&mut slot, c0.as_bytes());
        let timed_out = ota.periksa_timeout_unduh(15_000);
        assert!(timed_out && ota.state == StateOta::Idle);
        cetak_riwayat_ota("T-OTA-03", &ota, &slot);
    }

    // T-OTA-04: Firmware baru gagal uji mandiri -> SELF_TEST -> ROLLED_BACK
    {
        let mut slot = SlotMemSim::new(2048);
        let mut ota = MesinOta::new();
        let offer = buat_offer_json("ota-t04", "1.0.2-failtest", FW_VERSION_CODE + 2, &fw_sha, 512, 256, 2, false, 60);
        ota.terima_offer(&mut slot, offer.as_bytes(), 4000);
        let c0 = buat_chunk_json("ota-t04", 0, 2, &fw_dummy[..256]);
        let c1 = buat_chunk_json("ota-t04", 1, 2, &fw_dummy[256..]);
        let _ = ota.terima_chunk(&mut slot, c0.as_bytes());
        let _ = ota.terima_chunk(&mut slot, c1.as_bytes());
        let final_st = ota.jalankan_self_test(&mut slot, true, false, true, false);
        assert_eq!(final_st, StateOta::RolledBack);
        assert!(slot.rolled_back && slot.slot_aktif_nama() == "A");
        cetak_riwayat_ota("T-OTA-04", &ota, &slot);
    }

    // T-OTA-05: Firmware baru gagal boot / timeout watchdog -> ROLLED_BACK ke slot lama
    {
        let mut slot = SlotMemSim::new(2048);
        let mut ota = MesinOta::new();
        let offer = buat_offer_json("ota-t05", "1.0.3-failboot", FW_VERSION_CODE + 3, &fw_sha, 512, 256, 2, false, 60);
        ota.terima_offer(&mut slot, offer.as_bytes(), 5000);
        let c0 = buat_chunk_json("ota-t05", 0, 2, &fw_dummy[..256]);
        let c1 = buat_chunk_json("ota-t05", 1, 2, &fw_dummy[256..]);
        let _ = ota.terima_chunk(&mut slot, c0.as_bytes());
        let _ = ota.terima_chunk(&mut slot, c1.as_bytes());
        let final_st = ota.jalankan_self_test(&mut slot, true, true, true, true);
        assert_eq!(final_st, StateOta::RolledBack);
        assert!(slot.rolled_back && slot.slot_aktif_nama() == "A");
        cetak_riwayat_ota("T-OTA-05", &ota, &slot);
    }

    // T-OTA-06: Penurunan versi ditolak di OFFERED (allow_downgrade=false)
    {
        let mut slot = SlotMemSim::new(2048);
        let mut ota = MesinOta::new();
        let offer = buat_offer_json("ota-t06", "0.9.0", 0, &fw_sha, 512, 256, 2, false, 60);
        let st = ota.terima_offer(&mut slot, offer.as_bytes(), 6000);
        assert_eq!(st, StateOta::Failed);
        cetak_riwayat_ota("T-OTA-06", &ota, &slot);
    }

    // T-OTA-07: Potongan ganda dan tidak berurutan (seq=1 lalu seq=0 lalu seq=1 ulang) -> hash tetap cocok
    {
        let mut slot = SlotMemSim::new(2048);
        let mut ota = MesinOta::new();
        let offer = buat_offer_json("ota-t07", "1.0.4", FW_VERSION_CODE + 4, &fw_sha, 512, 256, 2, false, 60);
        ota.terima_offer(&mut slot, offer.as_bytes(), 7000);
        let c1 = buat_chunk_json("ota-t07", 1, 2, &fw_dummy[256..]);
        let c0 = buat_chunk_json("ota-t07", 0, 2, &fw_dummy[..256]);
        let a1a = ota.terima_chunk(&mut slot, c1.as_bytes()).unwrap();
        let a1b = ota.terima_chunk(&mut slot, c1.as_bytes()).unwrap(); // duplikat
        let a0 = ota.terima_chunk(&mut slot, c0.as_bytes()).unwrap();
        assert!(a1a.diterima && a1b.diterima && a0.diterima);
        assert_eq!(ota.state, StateOta::Rebooting);
        let final_st = ota.jalankan_self_test(&mut slot, true, true, true, false);
        assert_eq!(final_st, StateOta::Confirmed);
        cetak_riwayat_ota("T-OTA-07", &ota, &slot);
    }

    println!("RINGKASAN_UJI_OTA_ONBOARD,skenario=T-OTA-01..07,status=LULUS");
}
