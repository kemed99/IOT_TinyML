// Lapisan akuisisi sensor (ADC1 internal ESP32-S3) dan manajemen flash/partisi OTA A/B.

use embedded_storage::{ReadStorage, Storage};
use esp_bootloader_esp_idf::ota::OtaImageState;
use esp_bootloader_esp_idf::ota_updater::OtaUpdater;
use esp_bootloader_esp_idf::partitions::{
    AppPartitionSubType, PARTITION_TABLE_MAX_LEN, PartitionType, read_partition_table,
};
use esp_hal::analog::adc::{Adc, AdcConfig, AdcPin, Attenuation};
use esp_hal::peripherals::{ADC1, FLASH, GPIO1, GPIO2};
use esp_storage::FlashStorage;
use sha2::{Digest, Sha256};

use crate::ota::PenyimpananSlotOta;
use crate::pengaturan::KAPASITAS_SLOT_OTA_BYTE;

/// Pembacaan ADC1 2 kanal dasar (GPIO1 & GPIO2) untuk Mode Live.
pub struct AkuisisiAdc<'d> {
    adc: Adc<'d, ADC1<'d>, esp_hal::Blocking>,
    ch0: AdcPin<GPIO1<'d>, ADC1<'d>>,
    ch1: AdcPin<GPIO2<'d>, ADC1<'d>>,
}

impl<'d> AkuisisiAdc<'d> {
    pub fn new(adc1: ADC1<'d>, pin1: GPIO1<'d>, pin2: GPIO2<'d>) -> Self {
        let mut cfg = AdcConfig::new();
        let ch0 = cfg.enable_pin(pin1, Attenuation::_11dB);
        let ch1 = cfg.enable_pin(pin2, Attenuation::_11dB);
        let adc = Adc::new(adc1, cfg);
        Self { adc, ch0, ch1 }
    }

    pub fn baca_lsb(&mut self) -> [i32; 2] {
        let v0 = self.adc.read_blocking(&mut self.ch0) as i32;
        let v1 = self.adc.read_blocking(&mut self.ch1) as i32;
        [v0, v1]
    }
}

/// Informasi slot boot aktif dan panjang partisi yang dibaca dari flash ESP32-S3.
pub fn deteksi_slot_aktif(flash: &mut FlashStorage<'_>) -> &'static str {
    let mut buf = [0u8; PARTITION_TABLE_MAX_LEN];
    let Ok(pt) = read_partition_table(flash, &mut buf) else {
        return "tidak_diketahui";
    };
    let Ok(Some(booted)) = pt.booted_partition() else {
        return "factory";
    };
    match booted.partition_type() {
        PartitionType::App(AppPartitionSubType::Factory) => "factory",
        PartitionType::App(AppPartitionSubType::Ota0) => "A",
        PartitionType::App(AppPartitionSubType::Ota1) => "B",
        _ => "tidak_diketahui",
    }
}

/// Pembungkus penyimpanan OTA nyata pada flash ESP32-S3 (`ota_0` / `ota_1` + `otadata`).
pub struct SlotFlashEsp<'d> {
    flash: FlashStorage<'d>,
    aktif_nama: &'static str,
    pasif_nama: &'static str,
}

impl<'d> SlotFlashEsp<'d> {
    pub fn new(flash_periph: FLASH<'d>) -> Self {
        let mut flash = FlashStorage::new(flash_periph).multicore_auto_park();
        let aktif_nama = deteksi_slot_aktif(&mut flash);
        let pasif_nama = match aktif_nama {
            "A" => "B",
            "B" | "factory" => "A",
            _ => "A",
        };
        Self {
            flash,
            aktif_nama,
            pasif_nama,
        }
    }

    pub fn periksa_pending_verify(&mut self) -> bool {
        let mut buf = [0u8; PARTITION_TABLE_MAX_LEN];
        if let Ok(mut updater) = OtaUpdater::new(&mut self.flash, &mut buf) {
            if let Ok(state) = updater.current_ota_state() {
                return state == OtaImageState::PendingVerify || state == OtaImageState::New;
            }
        }
        false
    }
}

impl PenyimpananSlotOta for SlotFlashEsp<'_> {
    fn kapasitas_slot_byte(&self) -> u32 {
        KAPASITAS_SLOT_OTA_BYTE
    }

    fn slot_aktif_nama(&self) -> &'static str {
        self.aktif_nama
    }

    fn slot_pasif_nama(&self) -> &'static str {
        self.pasif_nama
    }

    fn hapus_slot_pasif(&mut self) -> Result<(), &'static str> {
        let mut buf = [0u8; PARTITION_TABLE_MAX_LEN];
        let mut updater = OtaUpdater::new(&mut self.flash, &mut buf)
            .map_err(|_| "partisi_ota_tidak_ditemukan")?;
        let (mut region, _) = updater
            .next_partition()
            .map_err(|_| "slot_pasif_tidak_ditemukan")?;
        // Tulis sektor pertama 0xFF sebagai penanda bersih (penulisan per potongan menimpa penuh tiap offset)
        let kosong = [0xffu8; 256];
        region.write(0, &kosong).map_err(|_| "tulis_flash_gagal")
    }

    fn tulis_potongan(&mut self, offset: u32, data: &[u8]) -> Result<(), &'static str> {
        let mut buf = [0u8; PARTITION_TABLE_MAX_LEN];
        let mut updater = OtaUpdater::new(&mut self.flash, &mut buf)
            .map_err(|_| "partisi_ota_tidak_ditemukan")?;
        let (mut region, _) = updater
            .next_partition()
            .map_err(|_| "slot_pasif_tidak_ditemukan")?;
        region.write(offset, data).map_err(|_| "tulis_flash_gagal")
    }

    fn hitung_sha256_slot(&mut self, total_len: u32) -> Result<[u8; 32], &'static str> {
        let mut buf = [0u8; PARTITION_TABLE_MAX_LEN];
        let mut updater = OtaUpdater::new(&mut self.flash, &mut buf)
            .map_err(|_| "partisi_ota_tidak_ditemukan")?;
        let (mut region, _) = updater
            .next_partition()
            .map_err(|_| "slot_pasif_tidak_ditemukan")?;
        let mut hasher = Sha256::new();
        let mut chunk = [0u8; 512];
        let mut offset = 0u32;
        while offset < total_len {
            let n = ((total_len - offset) as usize).min(chunk.len());
            region
                .read(offset, &mut chunk[..n])
                .map_err(|_| "baca_flash_gagal")?;
            hasher.update(&chunk[..n]);
            offset += n as u32;
        }
        Ok(hasher.finalize().into())
    }

    fn tandai_siap_boot(&mut self) -> Result<(), &'static str> {
        let mut buf = [0u8; PARTITION_TABLE_MAX_LEN];
        let mut updater = OtaUpdater::new(&mut self.flash, &mut buf)
            .map_err(|_| "partisi_ota_tidak_ditemukan")?;
        updater
            .activate_next_partition()
            .map_err(|_| "aktivasi_slot_gagal")?;
        updater
            .set_current_ota_state(OtaImageState::PendingVerify)
            .map_err(|_| "set_pending_verify_gagal")
    }

    fn konfirmasi_slot_aktif(&mut self) -> Result<(), &'static str> {
        let mut buf = [0u8; PARTITION_TABLE_MAX_LEN];
        let mut updater = OtaUpdater::new(&mut self.flash, &mut buf)
            .map_err(|_| "partisi_ota_tidak_ditemukan")?;
        updater
            .set_current_ota_state(OtaImageState::Valid)
            .map_err(|_| "konfirmasi_slot_gagal")
    }

    fn rollback_ke_slot_lama(&mut self) -> Result<(), &'static str> {
        let mut buf = [0u8; PARTITION_TABLE_MAX_LEN];
        let mut updater = OtaUpdater::new(&mut self.flash, &mut buf)
            .map_err(|_| "partisi_ota_tidak_ditemukan")?;
        updater
            .set_current_ota_state(OtaImageState::Invalid)
            .map_err(|_| "rollback_slot_gagal")
    }
}
