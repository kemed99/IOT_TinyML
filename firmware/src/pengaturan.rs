// Konfigurasi perangkat & injeksi build-time (kredensial tidak pernah di-hardcode di repo).

pub const FW_VERSION: &str = env!("CARGO_PKG_VERSION");
pub const FW_VERSION_CODE: u32 = 0;

pub const WIFI_SSID: &str = env!("BUILD_WIFI_SSID");
pub const WIFI_PASS: &str = env!("BUILD_WIFI_PASS");

pub const MQTT_BROKER_HOST: &str = env!("BUILD_MQTT_BROKER_HOST");
pub const MQTT_BROKER_PORT_STR: &str = env!("BUILD_MQTT_BROKER_PORT");
pub const MQTT_TLS_STR: &str = env!("BUILD_MQTT_TLS");
pub const MQTT_USER: &str = env!("BUILD_MQTT_USER");
pub const MQTT_PASS: &str = env!("BUILD_MQTT_PASS");

pub const TENANT: &str = env!("BUILD_IOT_TENANT");
pub const DEVICE_ID: &str = env!("BUILD_IOT_DEVICE_ID");

/// Flag uji kegagalan uji mandiri (normal: false; hanya true saat membangun varian T-OTA-04).
pub const PAKSA_GAGAL_UJI_MANDIRI: bool = false;

/// Kapasitas maksimum satu slot app OTA pada partisi.csv (2 MB = 2_097_152 byte).
pub const KAPASITAS_SLOT_OTA_BYTE: u32 = 0x20_0000;

/// Batas laju telemetri sesuai kontrak_mqtt_v1.0.md
pub const INTERVAL_INFERENCE_MS: u64 = 1000;
pub const INTERVAL_HEALTH_MS: u64 = 30_000;
#[allow(dead_code)]
pub const INTERVAL_RAW_MS: u64 = 100;
pub const JEDA_ALARM_MIN_MS: u64 = 10_000;

/// Ambang uji kesetaraan yang ditetapkan sebelum pengujian pada papan (Bagian 7.4).
pub const AMBANG_SELISIH_SKOR_MAKS: f32 = 0.02;
pub const AMBANG_BEDA_LABEL_MAKS: u32 = 1;

pub fn mqtt_port() -> u16 {
    let mut acc: u16 = 0;
    for b in MQTT_BROKER_PORT_STR.as_bytes() {
        if b.is_ascii_digit() {
            acc = acc.saturating_mul(10).saturating_add((b - b'0') as u16);
        }
    }
    if acc == 0 { 8883 } else { acc }
}

pub fn mqtt_use_tls() -> bool {
    MQTT_TLS_STR.eq_ignore_ascii_case("true") || MQTT_TLS_STR == "1"
}

pub fn kredensial_jaringan_tersedia() -> bool {
    !WIFI_SSID.is_empty()
}
