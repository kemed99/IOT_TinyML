// Mesin keadaan klien OTA (10 keadaan wajib sesuai Gambar 10.1 & Lampiran B).
// Penulisan potongan bersifat idempoten pada offset seq * chunk_size_byte.

use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;
use base64::engine::general_purpose::STANDARD as B64;
use base64::Engine;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

use crate::pengaturan::{DEVICE_ID, FW_VERSION, FW_VERSION_CODE};
use crate::telemetri::buat_ota_msg_id;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum StateOta {
    Idle,
    Offered,
    Downloading,
    Verifying,
    ReadyToBoot,
    Rebooting,
    SelfTest,
    Confirmed,
    Failed,
    RolledBack,
}

impl StateOta {
    pub fn as_str(self) -> &'static str {
        match self {
            StateOta::Idle => "IDLE",
            StateOta::Offered => "OFFERED",
            StateOta::Downloading => "DOWNLOADING",
            StateOta::Verifying => "VERIFYING",
            StateOta::ReadyToBoot => "READY_TO_BOOT",
            StateOta::Rebooting => "REBOOTING",
            StateOta::SelfTest => "SELF_TEST",
            StateOta::Confirmed => "CONFIRMED",
            StateOta::Failed => "FAILED",
            StateOta::RolledBack => "ROLLED_BACK",
        }
    }
}

#[derive(Clone, Debug, Deserialize)]
#[allow(dead_code)]
pub struct ManifesOta {
    pub schema_version: String,
    pub campaign_id: String,
    pub device_id: String,
    pub fw_version: String,
    pub fw_version_code: u32,
    pub fw_sha256: String,
    pub fw_size_byte: u32,
    pub chunk_size_byte: u32,
    pub chunk_count: u32,
    pub chunk_encoding: String,
    pub min_fw_version_code: u32,
    pub allow_downgrade: bool,
    pub timeout_unduh_s: u32,
    pub timeout_self_test_s: u32,
}

#[derive(Clone, Debug, Deserialize)]
pub struct PotonganOta {
    pub schema_version: String,
    pub campaign_id: String,
    pub device_id: String,
    pub seq: u32,
    pub total: u32,
    pub data: String,
    pub chunk_sha256: String,
}

#[derive(Clone, Debug, Serialize)]
pub struct StatusOtaMuatan {
    pub schema_version: &'static str,
    pub device_id: &'static str,
    pub msg_id: String,
    pub ts: Option<&'static str>,
    pub ts_sync: bool,
    pub uptime_ms: u64,
    pub campaign_id: String,
    pub state: &'static str,
    pub state_sebelumnya: Option<&'static str>,
    pub alasan: Option<String>,
    pub chunk_diterima: u32,
    pub chunk_total: u32,
    pub fw_version_berjalan: &'static str,
    pub fw_version_sasaran: String,
    pub slot_aktif: String,
    pub slot_sasaran: String,
}

#[derive(Clone, Debug, Serialize)]
pub struct AckOtaMuatan {
    pub campaign_id: String,
    pub seq: u32,
    pub diterima: bool,
    pub chunk_hash_cocok: bool,
}

pub trait PenyimpananSlotOta {
    fn kapasitas_slot_byte(&self) -> u32;
    fn slot_aktif_nama(&self) -> &'static str;
    fn slot_pasif_nama(&self) -> &'static str;
    fn hapus_slot_pasif(&mut self) -> Result<(), &'static str>;
    fn tulis_potongan(&mut self, offset: u32, data: &[u8]) -> Result<(), &'static str>;
    fn hitung_sha256_slot(&mut self, total_len: u32) -> Result<[u8; 32], &'static str>;
    fn tandai_siap_boot(&mut self) -> Result<(), &'static str>;
    fn konfirmasi_slot_aktif(&mut self) -> Result<(), &'static str>;
    fn rollback_ke_slot_lama(&mut self) -> Result<(), &'static str>;
}

pub fn hex_encode_32(digest: &[u8; 32]) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let mut s = String::with_capacity(64);
    for &b in digest {
        s.push(HEX[(b >> 4) as usize] as char);
        s.push(HEX[(b & 0x0f) as usize] as char);
    }
    s
}

pub fn sha256_hex(data: &[u8]) -> String {
    let mut h = Sha256::new();
    h.update(data);
    let out: [u8; 32] = h.finalize().into();
    hex_encode_32(&out)
}

#[derive(Clone, Debug)]
pub struct TransisiLog {
    pub state_sebelumnya: Option<StateOta>,
    pub state: StateOta,
    pub alasan: Option<String>,
    pub chunk_diterima: u32,
    pub chunk_total: u32,
}

pub struct MesinOta {
    pub state: StateOta,
    pub manifes: Option<ManifesOta>,
    pub bitmap_diterima: Vec<bool>,
    pub chunk_diterima: u32,
    pub mulai_unduh_ms: u64,
    #[allow(dead_code)]
    pub mulai_self_test_ms: u64,
    pub ota_seq: u32,
    pub riwayat: Vec<TransisiLog>,
}

impl MesinOta {
    pub fn new() -> Self {
        Self {
            state: StateOta::Idle,
            manifes: None,
            bitmap_diterima: Vec::new(),
            chunk_diterima: 0,
            mulai_unduh_ms: 0,
            mulai_self_test_ms: 0,
            ota_seq: 1,
            riwayat: Vec::new(),
        }
    }

    fn transisi(&mut self, baru: StateOta, alasan: Option<&str>) {
        let prev = self.state;
        self.state = baru;
        let total = self.manifes.as_ref().map(|m| m.chunk_count).unwrap_or(0);
        self.riwayat.push(TransisiLog {
            state_sebelumnya: Some(prev),
            state: baru,
            alasan: alasan.map(|s| s.to_string()),
            chunk_diterima: self.chunk_diterima,
            chunk_total: total,
        });
    }

    pub fn susun_status_json(
        &mut self,
        t: &TransisiLog,
        uptime_ms: u64,
        slot_aktif: &str,
        slot_sasaran: &str,
    ) -> Option<Vec<u8>> {
        let (cid, fw_target) = match &self.manifes {
            Some(m) => (m.campaign_id.clone(), m.fw_version.clone()),
            None => ("ota-none".to_string(), FW_VERSION.to_string()),
        };
        let msg = StatusOtaMuatan {
            schema_version: "1.0",
            device_id: DEVICE_ID,
            msg_id: buat_ota_msg_id(self.ota_seq),
            ts: None,
            ts_sync: false,
            uptime_ms,
            campaign_id: cid,
            state: t.state.as_str(),
            state_sebelumnya: t.state_sebelumnya.map(|s| s.as_str()),
            alasan: t.alasan.clone(),
            chunk_diterima: t.chunk_diterima,
            chunk_total: t.chunk_total,
            fw_version_berjalan: FW_VERSION,
            fw_version_sasaran: fw_target,
            slot_aktif: slot_aktif.to_string(),
            slot_sasaran: slot_sasaran.to_string(),
        };
        self.ota_seq = self.ota_seq.wrapping_add(1);
        serde_json::to_vec(&msg).ok()
    }

    /// Memproses manifes `ota/offer`: melakukan validasi ketat sebelum menghapus slot pasif.
    pub fn terima_offer<S: PenyimpananSlotOta>(
        &mut self,
        storage: &mut S,
        raw_json: &[u8],
        now_ms: u64,
    ) -> StateOta {
        let m: ManifesOta = match serde_json::from_slice(raw_json) {
            Ok(v) => v,
            Err(_) => {
                self.transisi(StateOta::Failed, Some("manifes_tidak_sah"));
                return self.state;
            }
        };

        if m.schema_version != "1.0"
            || m.device_id != DEVICE_ID
            || m.chunk_encoding != "base64"
            || m.chunk_size_byte == 0
            || m.chunk_count == 0
            || m.fw_sha256.len() != 64
        {
            self.manifes = Some(m);
            self.transisi(StateOta::Offered, None);
            self.transisi(StateOta::Failed, Some("manifes_tidak_sah"));
            return self.state;
        }

        self.manifes = Some(m.clone());
        self.chunk_diterima = 0;
        self.bitmap_diterima.clear();
        self.transisi(StateOta::Offered, None);

        if FW_VERSION_CODE < m.min_fw_version_code {
            self.transisi(StateOta::Failed, Some("manifes_tidak_sah"));
            return self.state;
        }
        if !m.allow_downgrade && m.fw_version_code <= FW_VERSION_CODE {
            self.transisi(StateOta::Failed, Some("versi_turun"));
            return self.state;
        }
        if m.fw_size_byte == 0 || m.fw_size_byte > storage.kapasitas_slot_byte() {
            self.transisi(StateOta::Failed, Some("ukuran_melebihi_slot"));
            return self.state;
        }

        let expected_chunks = (m.fw_size_byte + m.chunk_size_byte - 1) / m.chunk_size_byte;
        if expected_chunks != m.chunk_count {
            self.transisi(StateOta::Failed, Some("manifes_tidak_sah"));
            return self.state;
        }

        if storage.hapus_slot_pasif().is_err() {
            self.transisi(StateOta::Failed, Some("tulis_flash_gagal"));
            return self.state;
        }

        self.bitmap_diterima = vec![false; m.chunk_count as usize];
        self.mulai_unduh_ms = now_ms;
        self.transisi(StateOta::Downloading, None);
        self.state
    }

    /// Menulis potongan `ota/chunk` secara idempoten pada offset `seq * chunk_size_byte`.
    pub fn terima_chunk<S: PenyimpananSlotOta>(
        &mut self,
        storage: &mut S,
        raw_json: &[u8],
    ) -> Option<AckOtaMuatan> {
        if self.state != StateOta::Downloading {
            return None;
        }
        let m = self.manifes.clone()?;
        let p: PotonganOta = serde_json::from_slice(raw_json).ok()?;
        if p.schema_version != "1.0"
            || p.total != m.chunk_count
            || p.campaign_id != m.campaign_id
            || p.device_id != DEVICE_ID
            || p.seq >= m.chunk_count
        {
            return None;
        }

        let decoded = match B64.decode(p.data.as_bytes()) {
            Ok(d) => d,
            Err(_) => {
                return Some(AckOtaMuatan {
                    campaign_id: m.campaign_id,
                    seq: p.seq,
                    diterima: false,
                    chunk_hash_cocok: false,
                });
            }
        };

        let hash_ok = sha256_hex(&decoded).eq_ignore_ascii_case(&p.chunk_sha256);
        if !hash_ok {
            return Some(AckOtaMuatan {
                campaign_id: m.campaign_id,
                seq: p.seq,
                diterima: false,
                chunk_hash_cocok: false,
            });
        }

        let offset = p.seq.saturating_mul(m.chunk_size_byte);
        if offset.saturating_add(decoded.len() as u32) > m.fw_size_byte {
            return Some(AckOtaMuatan {
                campaign_id: m.campaign_id,
                seq: p.seq,
                diterima: false,
                chunk_hash_cocok: true,
            });
        }

        if storage.tulis_potongan(offset, &decoded).is_err() {
            self.transisi(StateOta::Failed, Some("tulis_flash_gagal"));
            return Some(AckOtaMuatan {
                campaign_id: m.campaign_id,
                seq: p.seq,
                diterima: false,
                chunk_hash_cocok: true,
            });
        }

        if !self.bitmap_diterima[p.seq as usize] {
            self.bitmap_diterima[p.seq as usize] = true;
            self.chunk_diterima += 1;
        }

        let ack = AckOtaMuatan {
            campaign_id: m.campaign_id.clone(),
            seq: p.seq,
            diterima: true,
            chunk_hash_cocok: true,
        };

        if self.chunk_diterima == m.chunk_count {
            self.verifikasi_dan_siapkan_boot(storage);
        }
        Some(ack)
    }

    fn verifikasi_dan_siapkan_boot<S: PenyimpananSlotOta>(&mut self, storage: &mut S) {
        let Some(m) = self.manifes.clone() else {
            return;
        };
        self.transisi(StateOta::Verifying, None);

        let Ok(digest) = storage.hitung_sha256_slot(m.fw_size_byte) else {
            self.transisi(StateOta::Failed, Some("tulis_flash_gagal"));
            return;
        };
        let actual_hex = hex_encode_32(&digest);
        if !actual_hex.eq_ignore_ascii_case(&m.fw_sha256) {
            self.transisi(StateOta::Failed, Some("hash_tidak_cocok"));
            return;
        }
        if storage.tandai_siap_boot().is_err() {
            self.transisi(StateOta::Failed, Some("tulis_flash_gagal"));
            return;
        }
        self.transisi(StateOta::ReadyToBoot, None);
        self.transisi(StateOta::Rebooting, None);
    }

    pub fn periksa_timeout_unduh(&mut self, now_ms: u64) -> bool {
        if self.state != StateOta::Downloading {
            return false;
        }
        if let Some(m) = &self.manifes {
            let timeout_ms = (m.timeout_unduh_s as u64).saturating_mul(1000);
            if now_ms.saturating_sub(self.mulai_unduh_ms) > timeout_ms {
                self.transisi(StateOta::Failed, Some("unduh_tidak_lengkap"));
                self.state = StateOta::Idle;
                return true;
            }
        }
        false
    }

    /// Menjalankan fase SELF_TEST pasca-boot: mengonfirmasi atau melakukan rollback.
    pub fn jalankan_self_test<S: PenyimpananSlotOta>(
        &mut self,
        storage: &mut S,
        hw_ok: bool,
        inferensi_ok: bool,
        jaringan_ok: bool,
        lewat_tenggat: bool,
    ) -> StateOta {
        self.transisi(StateOta::SelfTest, None);
        if lewat_tenggat {
            let _ = storage.rollback_ke_slot_lama();
            self.transisi(StateOta::RolledBack, Some("self_test_timeout"));
            return self.state;
        }
        if hw_ok && inferensi_ok && jaringan_ok {
            if storage.konfirmasi_slot_aktif().is_ok() {
                self.transisi(StateOta::Confirmed, Some("kampanye_selesai"));
            } else {
                let _ = storage.rollback_ke_slot_lama();
                self.transisi(StateOta::RolledBack, Some("self_test_gagal"));
            }
        } else {
            let _ = storage.rollback_ke_slot_lama();
            self.transisi(StateOta::RolledBack, Some("self_test_gagal"));
        }
        self.state
    }
}
