// Modul jaringan: Wi-Fi STA (esp-radio) + embassy-net + TLS (embedded-tls) + MQTT v5 (rust-mqtt).
// Terpisah sepenuhnya dari modul inferensi (Gambar 7.1).

use alloc::format;
use alloc::vec;
use core::num::NonZero;
use embassy_executor::Spawner;
use embassy_futures::select::{Either, select};
use embassy_net::dns::DnsQueryType;
use embassy_net::tcp::TcpSocket;
use embassy_net::{Config as NetConfig, Runner, StackResources};
use embassy_time::{Duration, Timer};
use embedded_tls::{Aes128GcmSha256, TlsConfig, TlsConnection, TlsContext, UnsecureProvider};
use esp_hal::peripherals::WIFI;
use esp_hal::rng::Rng;
use esp_hal::system::software_reset;
use esp_hal::time::Instant as HalInstant;
use esp_println::println;
use esp_radio::wifi::sta::StationConfig;
use esp_radio::wifi::{Config as WifiConfig, ControllerConfig, WifiController};
use rand_core::{CryptoRng, Error as RngError, RngCore};
use rust_mqtt::buffer::AllocBuffer;
use rust_mqtt::client::Client;
use rust_mqtt::client::event::Event as MqttEvent;
use rust_mqtt::client::options::{
    ConnectOptions, PublicationOptions, SubscriptionOptions, TopicReference, WillOptions,
};
use rust_mqtt::config::{KeepAlive, SessionExpiryInterval};
use rust_mqtt::types::{MqttBinary, MqttString, TopicFilter, TopicName};
use static_cell::StaticCell;

use crate::akuisisi::SlotFlashEsp;
use crate::inferensi::inferensi;
use crate::ota::{MesinOta, PenyimpananSlotOta, StateOta};
use crate::pengaturan::{
    DEVICE_ID, MQTT_BROKER_HOST, MQTT_PASS, MQTT_USER, PAKSA_GAGAL_UJI_MANDIRI, TENANT,
    WIFI_PASS, WIFI_SSID, mqtt_port, mqtt_use_tls,
};
use crate::replay_data::{DATA_REPLAY, JUMLAH_REPLAY};
use crate::telemetri::{
    ModeOperasi, PembatasLaju, susun_alarm_json, susun_health_json, susun_inference_json,
    susun_state_online_json, topik,
};

struct HalCryptoRng(Rng);

impl RngCore for HalCryptoRng {
    fn next_u32(&mut self) -> u32 {
        self.0.random()
    }
    fn next_u64(&mut self) -> u64 {
        let mut b = [0u8; 8];
        self.0.read(&mut b);
        u64::from_le_bytes(b)
    }
    fn fill_bytes(&mut self, dest: &mut [u8]) {
        self.0.read(dest);
    }
    fn try_fill_bytes(&mut self, dest: &mut [u8]) -> Result<(), RngError> {
        self.0.read(dest);
        Ok(())
    }
}

impl CryptoRng for HalCryptoRng {}

static STACK_RESOURCES: StaticCell<StackResources<4>> = StaticCell::new();

#[embassy_executor::task]
async fn net_task(mut runner: Runner<'static, esp_radio::wifi::Interface<'static>>) {
    runner.run().await
}

#[embassy_executor::task]
async fn wifi_task(mut controller: WifiController<'static>) {
    loop {
        let sta_cfg = StationConfig::default()
            .with_ssid(WIFI_SSID)
            .with_password(WIFI_PASS.into());
        let cfg = WifiConfig::Station(sta_cfg);
        if let Err(e) = controller.set_config(&cfg) {
            println!("[WIFI] set_config gagal: {:?}", e);
            Timer::after(Duration::from_secs(5)).await;
            continue;
        }
        println!("[WIFI] Menghubungkan ke SSID {}...", WIFI_SSID);
        match controller.connect_async().await {
            Ok(_) => {
                println!("[WIFI] Tersambung.");
                let _ = controller.wait_for_disconnect_async().await;
                println!("[WIFI] Terputus, mencoba ulang...");
            }
            Err(e) => {
                println!("[WIFI] Gagal sambung: {:?}", e);
            }
        }
        Timer::after(Duration::from_secs(3)).await;
    }
}

pub async fn jalankan_siklus_mqtt(
    spawner: Spawner,
    wifi_periph: WIFI<'static>,
    slot_flash: &mut SlotFlashEsp<'static>,
    reset_reason_str: &str,
    boot_id_hex: &str,
    uji_acuan_lulus: bool,
) {
    let Ok((controller, interfaces)) = esp_radio::wifi::new(wifi_periph, ControllerConfig::default())
    else {
        println!("[WIFI] Gagal inisialisasi driver Wi-Fi.");
        return;
    };

    let rng = Rng::new();
    let seed = ((rng.random() as u64) << 32) | (rng.random() as u64);
    let resources = STACK_RESOURCES.init(StackResources::new());
    let (stack, runner) = embassy_net::new(
        interfaces.station,
        NetConfig::dhcpv4(Default::default()),
        resources,
        seed,
    );

    spawner.spawn(wifi_task(controller).expect("spawn wifi_task"));
    spawner.spawn(net_task(runner).expect("spawn net_task"));

    println!("[NET] Menunggu alamat IP DHCP...");
    stack.wait_config_up().await;
    println!("[NET] IP siap: {:?}", stack.config_v4());

    let mut seq: u32 = 1;
    let mut reconnect_count: u32 = 0;
    let mut publish_gagal_count: u32 = 0;
    let mut inferensi_count: u32 = 0;
    let mut replay_idx: usize = 0;
    let mut pembatas = PembatasLaju::new();
    let mut mesin_ota = MesinOta::new();

    if slot_flash.periksa_pending_verify() {
        let self_test_ok = uji_acuan_lulus && !PAKSA_GAGAL_UJI_MANDIRI;
        mesin_ota.jalankan_self_test(slot_flash, true, self_test_ok, true, false);
        if !self_test_ok {
            println!("[OTA] Uji mandiri gagal setelah boot -> restart ke slot lama...");
            Timer::after(Duration::from_secs(2)).await;
            software_reset();
        }
    }

    loop {
        let addrs = match stack.dns_query(MQTT_BROKER_HOST, DnsQueryType::A).await {
            Ok(a) if !a.is_empty() => a,
            _ => {
                println!("[MQTT] Gagal resolusi DNS {}", MQTT_BROKER_HOST);
                reconnect_count += 1;
                Timer::after(Duration::from_secs(5)).await;
                continue;
            }
        };

        let mut rx_buf = [0u8; 4096];
        let mut tx_buf = [0u8; 4096];
        let mut socket = TcpSocket::new(stack, &mut rx_buf, &mut tx_buf);
        socket.set_timeout(Some(Duration::from_secs(20)));

        let port = mqtt_port();
        if let Err(e) = socket.connect((addrs[0], port)).await {
            println!("[MQTT] TCP gagal ke {}:{}: {:?}", MQTT_BROKER_HOST, port, e);
            reconnect_count += 1;
            Timer::after(Duration::from_secs(5)).await;
            continue;
        }

        if mqtt_use_tls() {
            let mut tls_rx = vec![0u8; 16640];
            let mut tls_tx = vec![0u8; 16640];
            let tls_cfg = TlsConfig::new().with_server_name(MQTT_BROKER_HOST);
            let mut tls = TlsConnection::new(socket, &mut tls_rx, &mut tls_tx);
            let provider = UnsecureProvider::new::<Aes128GcmSha256>(HalCryptoRng(Rng::new()));
            if let Err(e) = tls.open(TlsContext::new(&tls_cfg, provider)).await {
                println!("[TLS] Handshake gagal: {:?}", e);
                reconnect_count += 1;
                Timer::after(Duration::from_secs(5)).await;
                continue;
            }
            jalankan_sesi_mqtt_transport(
                tls,
                slot_flash,
                &mut mesin_ota,
                &mut seq,
                &mut reconnect_count,
                &mut publish_gagal_count,
                &mut inferensi_count,
                &mut replay_idx,
                &mut pembatas,
                reset_reason_str,
                boot_id_hex,
            )
            .await;
        } else {
            jalankan_sesi_mqtt_transport(
                socket,
                slot_flash,
                &mut mesin_ota,
                &mut seq,
                &mut reconnect_count,
                &mut publish_gagal_count,
                &mut inferensi_count,
                &mut replay_idx,
                &mut pembatas,
                reset_reason_str,
                boot_id_hex,
            )
            .await;
        }
        reconnect_count += 1;
        Timer::after(Duration::from_secs(5)).await;
    }
}

async fn jalankan_sesi_mqtt_transport<T>(
    transport: T,
    slot_flash: &mut SlotFlashEsp<'static>,
    mesin_ota: &mut MesinOta,
    seq: &mut u32,
    reconnect_count: &mut u32,
    publish_gagal_count: &mut u32,
    inferensi_count: &mut u32,
    replay_idx: &mut usize,
    pembatas: &mut PembatasLaju,
    reset_reason_str: &str,
    boot_id_hex: &str,
) where
    T: embedded_io_async::Read + embedded_io_async::Write,
{
    let mut buffer = AllocBuffer;
    let mut client = Client::<_, _, 4, 8, 8, 1, 2, 0, 0>::new(&mut buffer);

    let online_topic = topik("state", "online");
    let will_payload = susun_state_online_json(
        boot_id_hex,
        *seq,
        HalInstant::now().duration_since_epoch().as_millis(),
        ModeOperasi::Replay,
        "offline",
        "will",
        slot_flash.slot_aktif_nama(),
    )
    .unwrap_or_default();
    *seq += 1;

    let will_topic = TopicName::new(MqttString::try_from(online_topic.clone()).unwrap()).unwrap();
    let will_opts = WillOptions::new(will_topic, MqttBinary::from_slice(&will_payload).unwrap())
        .at_least_once()
        .retain();

    let mut conn_opts = ConnectOptions::new()
        .clean_start()
        .keep_alive(KeepAlive::Seconds(NonZero::new(60).unwrap()))
        .session_expiry_interval(SessionExpiryInterval::EndOnDisconnect)
        .will(will_opts);

    if !MQTT_USER.is_empty() {
        conn_opts = conn_opts
            .user_name(MqttString::from_str(MQTT_USER).unwrap())
            .password(MqttBinary::from_slice(MQTT_PASS.as_bytes()).unwrap());
    }

    let cid = format!("{}-{}", DEVICE_ID, boot_id_hex);
    if let Err(e) = client
        .connect(transport, &conn_opts, Some(MqttString::try_from(cid).unwrap()))
        .await
    {
        println!("[MQTT] Connect gagal: {:?}", e);
        return;
    }
    println!("[MQTT] Tersambung ke {}:{}", MQTT_BROKER_HOST, mqtt_port());

    let offer_filter = format!("iot5/{TENANT}/{DEVICE_ID}/ota/offer");
    let chunk_filter = format!("iot5/{TENANT}/{DEVICE_ID}/ota/chunk");
    for flt in [&offer_filter, &chunk_filter] {
        if let Some(tf) = TopicFilter::new(MqttString::from_str(flt).unwrap()) {
            let _ = client.subscribe(tf, &SubscriptionOptions::new().at_least_once()).await;
        }
    }

    // Terbitkan state/online retained
    if let Some(payload) = susun_state_online_json(
        boot_id_hex,
        *seq,
        HalInstant::now().duration_since_epoch().as_millis(),
        ModeOperasi::Replay,
        "online",
        if *reconnect_count == 0 { "boot" } else { "reconnect" },
        slot_flash.slot_aktif_nama(),
    ) {
        *seq += 1;
        let tname = TopicName::new(MqttString::from_str(&online_topic).unwrap()).unwrap();
        let popts = PublicationOptions::new(TopicReference::Name(tname)).at_least_once().retain();
        let _ = client.publish(&popts, payload.into()).await;
    }

    // Kirim status OTA tertunda (mis. CONFIRMED / ROLLED_BACK pasca-reboot)
    let ota_status_topic = topik("ota", "status");
    let ota_ack_topic = topik("ota", "ack");
    let inf_topic = topik("telemetry", "inference");
    let health_topic = topik("telemetry", "health");
    let alarm_topic = topik("event", "alarm");

    loop {
        let now_ms = HalInstant::now().duration_since_epoch().as_millis();

        while !mesin_ota.riwayat.is_empty() {
            let log_item = mesin_ota.riwayat.remove(0);
            if let Some(p) = mesin_ota.susun_status_json(
                &log_item,
                now_ms,
                slot_flash.slot_aktif_nama(),
                slot_flash.slot_pasif_nama(),
            ) {
                let tn = TopicName::new(MqttString::from_str(&ota_status_topic).unwrap()).unwrap();
                let popts = PublicationOptions::new(TopicReference::Name(tn)).at_least_once();
                let _ = client.publish(&popts, p.into()).await;
            }
            if log_item.state == StateOta::Rebooting {
                Timer::after(Duration::from_millis(500)).await;
                software_reset();
            }
        }

        if pembatas.boleh_inference(now_ms) {
            let cuplikan = &DATA_REPLAY[*replay_idx % JUMLAH_REPLAY];
            *replay_idx = (*replay_idx + 1) % JUMLAH_REPLAY;
            let t0 = HalInstant::now();
            let hasil = inferensi(&cuplikan.fitur);
            let lat_us = t0.elapsed().as_micros();
            *inferensi_count += 1;

            let acuan_label = crate::model::LABEL_KELAS.get(cuplikan.label_acuan_idx as usize).copied();
            if let Some(payload) = susun_inference_json(
                boot_id_hex,
                *seq,
                now_ms,
                ModeOperasi::Replay,
                &hasil,
                lat_us,
                Some(cuplikan.sumber),
                acuan_label,
                Some(cuplikan.cuplikan_uji),
            ) {
                *seq += 1;
                let tn = TopicName::new(MqttString::from_str(&inf_topic).unwrap()).unwrap();
                let popts = PublicationOptions::new(TopicReference::Name(tn)).at_least_once();
                if client.publish(&popts, payload.into()).await.is_err() {
                    *publish_gagal_count += 1;
                    break;
                }
            }

            if hasil.skor_maks < 0.50 && pembatas.boleh_alarm(now_ms) {
                if let Some(ap) = susun_alarm_json(
                    boot_id_hex,
                    *seq,
                    now_ms,
                    ModeOperasi::Replay,
                    "skor_rendah",
                    "peringatan",
                    hasil.skor_maks,
                    0.50,
                    "Skor keyakinan inferensi di bawah ambang",
                ) {
                    *seq += 1;
                    let tn = TopicName::new(MqttString::from_str(&alarm_topic).unwrap()).unwrap();
                    let popts = PublicationOptions::new(TopicReference::Name(tn)).at_least_once();
                    let _ = client.publish(&popts, ap.into()).await;
                }
            }
        }

        if pembatas.boleh_health(now_ms) {
            let heap_free = esp_alloc::HEAP.free();
            if let Some(hp) = susun_health_json(
                boot_id_hex,
                *seq,
                now_ms,
                ModeOperasi::Replay,
                heap_free,
                None,
                *reconnect_count,
                *publish_gagal_count,
                *inferensi_count,
                reset_reason_str,
                slot_flash.slot_aktif_nama(),
            ) {
                *seq += 1;
                let tn = TopicName::new(MqttString::from_str(&health_topic).unwrap()).unwrap();
                let popts = PublicationOptions::new(TopicReference::Name(tn)).at_least_once();
                if client.publish(&popts, hp.into()).await.is_err() {
                    *publish_gagal_count += 1;
                    break;
                }
            }
        }

        match select(client.poll(), Timer::after(Duration::from_millis(200))).await {
            Either::First(Ok(MqttEvent::Publish(p))) => {
                let topic_str = p.topic.name().map(|t| t.as_ref().as_str()).unwrap_or("");
                if topic_str.ends_with("/ota/offer") {
                    mesin_ota.terima_offer(slot_flash, p.message.as_ref(), now_ms);
                } else if topic_str.ends_with("/ota/chunk") {
                    if let Some(ack) = mesin_ota.terima_chunk(slot_flash, p.message.as_ref()) {
                        if let Ok(ack_bytes) = serde_json::to_vec(&ack) {
                            let tn = TopicName::new(MqttString::from_str(&ota_ack_topic).unwrap()).unwrap();
                            let popts = PublicationOptions::new(TopicReference::Name(tn)).at_least_once();
                            let _ = client.publish(&popts, ack_bytes.into()).await;
                        }
                    }
                }
            }
            Either::First(Err(e)) => {
                println!("[MQTT] Poll error: {:?}", e);
                break;
            }
            _ => {}
        }

        let _ = mesin_ota.periksa_timeout_unduh(now_ms);
    }
}
