// Pembentuk muatan JSON v1.0 dan pembatas laju telemetri (Bagian 9 & Lampiran A).

use alloc::format;
use alloc::string::String;
use alloc::vec::Vec;
use serde::Serialize;

use crate::inferensi::HasilInferensi;
use crate::model::{JUMLAH_KELAS, MODEL_ID, MODEL_SHA256};
use crate::pengaturan::{
    DEVICE_ID, FW_VERSION, INTERVAL_HEALTH_MS, INTERVAL_INFERENCE_MS, INTERVAL_RAW_MS,
    JEDA_ALARM_MIN_MS, TENANT,
};

pub const UKURAN_MUATAN_MAKS_BYTE: usize = 4096;

#[derive(Clone, Copy, PartialEq, Eq)]
#[allow(dead_code)]
pub enum ModeOperasi {
    Replay,
    Live,
}

impl ModeOperasi {
    pub fn as_str(self) -> &'static str {
        match self {
            ModeOperasi::Replay => "replay",
            ModeOperasi::Live => "live",
        }
    }
}

pub struct PembatasLaju {
    terakhir_inference_ms: u64,
    terakhir_health_ms: u64,
    #[allow(dead_code)]
    terakhir_raw_ms: u64,
    terakhir_alarm_ms: u64,
}

impl PembatasLaju {
    pub const fn new() -> Self {
        Self {
            terakhir_inference_ms: 0,
            terakhir_health_ms: 0,
            terakhir_raw_ms: 0,
            terakhir_alarm_ms: 0,
        }
    }

    pub fn boleh_inference(&mut self, now_ms: u64) -> bool {
        if self.terakhir_inference_ms == 0 || now_ms.saturating_sub(self.terakhir_inference_ms) >= INTERVAL_INFERENCE_MS {
            self.terakhir_inference_ms = now_ms;
            true
        } else {
            false
        }
    }

    pub fn boleh_health(&mut self, now_ms: u64) -> bool {
        if self.terakhir_health_ms == 0 || now_ms.saturating_sub(self.terakhir_health_ms) >= INTERVAL_HEALTH_MS {
            self.terakhir_health_ms = now_ms;
            true
        } else {
            false
        }
    }

    #[allow(dead_code)]
    pub fn boleh_raw(&mut self, now_ms: u64) -> bool {
        if self.terakhir_raw_ms == 0 || now_ms.saturating_sub(self.terakhir_raw_ms) >= INTERVAL_RAW_MS {
            self.terakhir_raw_ms = now_ms;
            true
        } else {
            false
        }
    }

    pub fn boleh_alarm(&mut self, now_ms: u64) -> bool {
        if self.terakhir_alarm_ms == 0 || now_ms.saturating_sub(self.terakhir_alarm_ms) >= JEDA_ALARM_MIN_MS {
            self.terakhir_alarm_ms = now_ms;
            true
        } else {
            false
        }
    }
}

pub fn topik(kategori: &str, subtopik: &str) -> String {
    format!("iot5/{TENANT}/{DEVICE_ID}/{kategori}/{subtopik}")
}

pub fn buat_msg_id(boot_id_hex: &str, seq: u32) -> String {
    format!("{DEVICE_ID}-{boot_id_hex}-{seq:09}")
}

pub fn buat_ota_msg_id(seq: u32) -> String {
    format!("{DEVICE_ID}-ota-{seq:09}")
}

#[derive(Serialize)]
struct MuatanInference<'a> {
    schema_version: &'static str,
    device_id: &'static str,
    msg_id: String,
    ts: Option<&'a str>,
    ts_sync: bool,
    uptime_ms: u64,
    fw_version: &'static str,
    mode: &'static str,
    synthetic: bool,
    model_id: &'static str,
    model_sha256: &'static str,
    tugas: &'static str,
    label: &'static str,
    label_idx: usize,
    skor: [f64; JUMLAH_KELAS],
    nilai: Option<f32>,
    nilai_satuan: Option<&'static str>,
    latensi_inferensi_us: u64,
    sumber_cuplikan: Option<&'a str>,
    label_acuan: Option<&'a str>,
    cuplikan_uji: Option<bool>,
}

#[derive(Serialize)]
struct MuatanHealth<'a> {
    schema_version: &'static str,
    device_id: &'static str,
    msg_id: String,
    ts: Option<&'a str>,
    ts_sync: bool,
    uptime_ms: u64,
    fw_version: &'static str,
    mode: &'static str,
    synthetic: bool,
    heap_bebas_byte: usize,
    rssi_dbm: Option<i32>,
    reconnect_count: u32,
    publish_gagal_count: u32,
    inferensi_count: u32,
    reset_reason: &'a str,
    slot_aktif: &'a str,
}

#[derive(Serialize)]
struct MuatanStateOnline<'a> {
    schema_version: &'static str,
    device_id: &'static str,
    msg_id: String,
    ts: Option<&'a str>,
    ts_sync: bool,
    uptime_ms: u64,
    fw_version: &'static str,
    mode: &'static str,
    synthetic: bool,
    status: &'a str,
    alasan: &'a str,
    slot_aktif: &'a str,
}

#[derive(Serialize)]
#[allow(dead_code)]
struct MuatanRaw<'a> {
    schema_version: &'static str,
    device_id: &'static str,
    msg_id: String,
    ts: Option<&'a str>,
    ts_sync: bool,
    uptime_ms: u64,
    fw_version: &'static str,
    mode: &'static str,
    synthetic: bool,
    kanal: &'a [&'a str],
    nilai_adc: &'a [i32],
    nilai_satuan: &'static str,
}

#[derive(Serialize)]
struct MuatanAlarm<'a> {
    schema_version: &'static str,
    device_id: &'static str,
    msg_id: String,
    ts: Option<&'a str>,
    ts_sync: bool,
    uptime_ms: u64,
    fw_version: &'static str,
    mode: &'static str,
    synthetic: bool,
    jenis: &'a str,
    tingkat: &'a str,
    nilai_pemicu: f32,
    ambang: f32,
    pesan: &'a str,
}

pub fn susun_inference_json(
    boot_id_hex: &str,
    seq: u32,
    uptime_ms: u64,
    mode: ModeOperasi,
    hasil: &HasilInferensi,
    latensi_us: u64,
    sumber_cuplikan: Option<&str>,
    label_acuan: Option<&str>,
    cuplikan_uji: Option<bool>,
) -> Option<Vec<u8>> {
    let mut skor_round = [0.0_f64; JUMLAH_KELAS];
    for i in 0..JUMLAH_KELAS {
        skor_round[i] = (libm::roundf(hasil.skor[i] * 1_000_000.0) as f64) / 1_000_000.0;
    }
    let msg = MuatanInference {
        schema_version: "1.0",
        device_id: DEVICE_ID,
        msg_id: buat_msg_id(boot_id_hex, seq),
        ts: None,
        ts_sync: false,
        uptime_ms,
        fw_version: FW_VERSION,
        mode: mode.as_str(),
        synthetic: false,
        model_id: MODEL_ID,
        model_sha256: MODEL_SHA256,
        tugas: "klasifikasi",
        label: hasil.label,
        label_idx: hasil.label_idx,
        skor: skor_round,
        nilai: None,
        nilai_satuan: None,
        latensi_inferensi_us: latensi_us,
        sumber_cuplikan,
        label_acuan,
        cuplikan_uji,
    };
    let bytes = serde_json::to_vec(&msg).ok()?;
    if bytes.len() <= UKURAN_MUATAN_MAKS_BYTE {
        Some(bytes)
    } else {
        None
    }
}

pub fn susun_health_json(
    boot_id_hex: &str,
    seq: u32,
    uptime_ms: u64,
    mode: ModeOperasi,
    heap_bebas_byte: usize,
    rssi_dbm: Option<i32>,
    reconnect_count: u32,
    publish_gagal_count: u32,
    inferensi_count: u32,
    reset_reason: &str,
    slot_aktif: &str,
) -> Option<Vec<u8>> {
    let msg = MuatanHealth {
        schema_version: "1.0",
        device_id: DEVICE_ID,
        msg_id: buat_msg_id(boot_id_hex, seq),
        ts: None,
        ts_sync: false,
        uptime_ms,
        fw_version: FW_VERSION,
        mode: mode.as_str(),
        synthetic: false,
        heap_bebas_byte,
        rssi_dbm,
        reconnect_count,
        publish_gagal_count,
        inferensi_count,
        reset_reason,
        slot_aktif,
    };
    let bytes = serde_json::to_vec(&msg).ok()?;
    if bytes.len() <= UKURAN_MUATAN_MAKS_BYTE { Some(bytes) } else { None }
}

pub fn susun_state_online_json(
    boot_id_hex: &str,
    seq: u32,
    uptime_ms: u64,
    mode: ModeOperasi,
    status: &str,
    alasan: &str,
    slot_aktif: &str,
) -> Option<Vec<u8>> {
    let msg = MuatanStateOnline {
        schema_version: "1.0",
        device_id: DEVICE_ID,
        msg_id: buat_msg_id(boot_id_hex, seq),
        ts: None,
        ts_sync: false,
        uptime_ms,
        fw_version: FW_VERSION,
        mode: mode.as_str(),
        synthetic: false,
        status,
        alasan,
        slot_aktif,
    };
    let bytes = serde_json::to_vec(&msg).ok()?;
    if bytes.len() <= UKURAN_MUATAN_MAKS_BYTE { Some(bytes) } else { None }
}

#[allow(dead_code)]
pub fn susun_raw_json(
    boot_id_hex: &str,
    seq: u32,
    uptime_ms: u64,
    kanal: &[&str],
    nilai_adc: &[i32],
) -> Option<Vec<u8>> {
    let msg = MuatanRaw {
        schema_version: "1.0",
        device_id: DEVICE_ID,
        msg_id: buat_msg_id(boot_id_hex, seq),
        ts: None,
        ts_sync: false,
        uptime_ms,
        fw_version: FW_VERSION,
        mode: ModeOperasi::Live.as_str(),
        synthetic: false,
        kanal,
        nilai_adc,
        nilai_satuan: "LSB",
    };
    let bytes = serde_json::to_vec(&msg).ok()?;
    if bytes.len() <= UKURAN_MUATAN_MAKS_BYTE { Some(bytes) } else { None }
}

pub fn susun_alarm_json(
    boot_id_hex: &str,
    seq: u32,
    uptime_ms: u64,
    mode: ModeOperasi,
    jenis: &str,
    tingkat: &str,
    nilai_pemicu: f32,
    ambang: f32,
    pesan: &str,
) -> Option<Vec<u8>> {
    let msg = MuatanAlarm {
        schema_version: "1.0",
        device_id: DEVICE_ID,
        msg_id: buat_msg_id(boot_id_hex, seq),
        ts: None,
        ts_sync: false,
        uptime_ms,
        fw_version: FW_VERSION,
        mode: mode.as_str(),
        synthetic: false,
        jenis,
        tingkat,
        nilai_pemicu,
        ambang,
        pesan,
    };
    let bytes = serde_json::to_vec(&msg).ok()?;
    if bytes.len() <= UKURAN_MUATAN_MAKS_BYTE { Some(bytes) } else { None }
}
