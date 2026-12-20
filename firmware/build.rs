use std::collections::HashMap;
use std::fs;
use std::path::Path;

fn parse_env_file(path: &Path, map: &mut HashMap<String, String>) {
    if let Ok(content) = fs::read_to_string(path) {
        for raw_line in content.lines() {
            let line = raw_line.trim();
            if line.is_empty() || line.starts_with('#') {
                continue;
            }
            if let Some((k, v)) = line.split_once('=') {
                let key = k.trim().to_string();
                let mut val = v.trim().to_string();
                if (val.starts_with('"') && val.ends_with('"') && val.len() >= 2)
                    || (val.starts_with('\'') && val.ends_with('\'') && val.len() >= 2)
                {
                    val = val[1..val.len() - 1].to_string();
                }
                map.insert(key, val);
            }
        }
    }
}

fn main() {
    println!("cargo:rerun-if-changed=../.env");
    println!("cargo:rerun-if-changed=.env");

    let mut cfg = HashMap::new();
    parse_env_file(Path::new("../.env"), &mut cfg);
    parse_env_file(Path::new(".env"), &mut cfg);

    let keys = [
        ("WIFI_SSID", ""),
        ("WIFI_PASS", ""),
        ("MQTT_BROKER_HOST", "84aec46d41534b009368ec20fc74362c.s1.eu.hivemq.cloud"),
        ("MQTT_BROKER_PORT", "8883"),
        ("MQTT_TLS", "true"),
        ("MQTT_USER", ""),
        ("MQTT_PASS", ""),
        ("IOT_TENANT", "a1-c3"),
        ("IOT_DEVICE_ID", "g01-b01"),
    ];

    for (key, default) in keys {
        println!("cargo:rerun-if-env-changed={key}");
        let val = std::env::var(key)
            .ok()
            .filter(|s| !s.is_empty())
            .or_else(|| cfg.get(key).cloned())
            .unwrap_or_else(|| default.to_string());
        println!("cargo:rustc-env=BUILD_{key}={val}");
    }
}
