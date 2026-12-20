#![no_std]
#![no_main]

extern crate alloc;

mod akuisisi;
mod diagnostik;
mod inferensi;
mod jaringan;
mod model;
mod ota;
mod pengaturan;
mod replay_data;
mod telemetri;
mod vektor_acuan;

use alloc::format;
use embassy_executor::Spawner;
use embassy_time::{Duration, Timer};
use esp_hal::clock::CpuClock;
use esp_hal::interrupt::software::SoftwareInterruptControl;
use esp_hal::rng::Rng;
use esp_hal::rtc_cntl::SocResetReason;
use esp_hal::system::reset_reason;
use esp_hal::timer::timg::TimerGroup;
use esp_println::{self as _, println};

use akuisisi::{AkuisisiAdc, SlotFlashEsp};
use model::{MODEL_ID, MODEL_SHA256, UKURAN_BOBOT_BYTE, UKURAN_PENYANGGA_BYTE};
use ota::PenyimpananSlotOta;
use pengaturan::{DEVICE_ID, FW_VERSION, TENANT, kredensial_jaringan_tersedia};

esp_bootloader_esp_idf::esp_app_desc!();

#[panic_handler]
fn panic(info: &core::panic::PanicInfo) -> ! {
    println!("[PANIC] {}", info);
    loop {}
}

fn nama_reset_reason() -> &'static str {
    match reset_reason() {
        Some(SocResetReason::ChipPowerOn) => "ChipPowerOn",
        Some(SocResetReason::CoreSw) => "CoreSw",
        Some(SocResetReason::CoreDeepSleep) => "CoreDeepSleep",
        Some(SocResetReason::SysBrownOut) => "SysBrownOut",
        Some(SocResetReason::CoreRtcWdt) | Some(SocResetReason::SysRtcWdt) => "RtcWdt",
        Some(SocResetReason::CoreMwdt0) | Some(SocResetReason::CoreMwdt1) => "Mwdt",
        Some(SocResetReason::CoreUsbJtag) | Some(SocResetReason::CoreUsbUart) => "UsbReset",
        _ => "Lainnya",
    }
}

#[esp_rtos::main]
async fn main(spawner: Spawner) {
    let config = esp_hal::Config::default().with_cpu_clock(CpuClock::max());
    let peripherals = esp_hal::init(config);

    // Alokasi heap internal 128 KB (64 KB reclaimed + 64 KB DRAM)
    esp_alloc::heap_allocator!(#[esp_hal::ram(reclaimed)] size: 64 * 1024);
    esp_alloc::heap_allocator!(size: 64 * 1024);

    let timg0 = TimerGroup::new(peripherals.TIMG0);
    let sw_int = SoftwareInterruptControl::new(peripherals.SW_INTERRUPT);
    esp_rtos::start(timg0.timer0, sw_int.software_interrupt0);

    // Tunggu sebentar agar USB-Serial JTAG host siap menangkap log awal
    Timer::after(Duration::from_millis(1500)).await;

    let rng = Rng::new();
    let boot_id_hex = format!("{:08x}", rng.random());
    let reset_str = nama_reset_reason();
    let mut slot_flash = SlotFlashEsp::new(peripherals.FLASH);

    println!("============================================================");
    println!(
        "IoT5 Kelas 5A | Device 1 / D1 (P1) | device_id={} | tenant={}",
        DEVICE_ID, TENANT
    );
    println!(
        "FW={} | slot_aktif={} | reset={} | boot_id={}",
        FW_VERSION,
        slot_flash.slot_aktif_nama(),
        reset_str,
        boot_id_hex
    );
    println!(
        "Model={} | sha256={} | bobot={} B | penyangga={} B | heap_bebas={} B",
        MODEL_ID,
        MODEL_SHA256,
        UKURAN_BOBOT_BYTE,
        UKURAN_PENYANGGA_BYTE,
        esp_alloc::HEAP.free()
    );
    println!("============================================================");

    // 1. Uji 100 vektor acuan (T-INF-01, T-INF-02) tanpa menyalakan jaringan
    let (_maks, _rerata, _beda, uji_acuan_lulus) = diagnostik::jalankan_uji_acuan();

    // 2. Benchmark >= 1000 pengulangan waktu inferensi (T-INF-03)
    let _ = diagnostik::jalankan_benchmark_latensi(1000);

    // 3. Mode replay penuh atas 58 cuplikan UCI D1 berlabel (T-RPL-01)
    diagnostik::jalankan_mode_replay_lokal();

    // 4. Mode live pembacaan ADC1 internal GPIO1 & GPIO2 (T-LIV-01)
    let mut adc = AkuisisiAdc::new(peripherals.ADC1, peripherals.GPIO1, peripherals.GPIO2);
    diagnostik::jalankan_mode_live_lokal(&mut adc, 20);

    // 5. Uji mesin keadaan OTA 10 state & rollback T-OTA-01..07 pada papan
    diagnostik::jalankan_uji_ota_simulasi();

    println!("=== DIAGNOSTIK_AWAL_SELESAI ===");

    // 6. Jalankan mode jaringan (Wi-Fi + TLS + MQTT) bila kredensial disuntikkan via .env
    if kredensial_jaringan_tersedia() {
        jaringan::jalankan_siklus_mqtt(
            spawner,
            peripherals.WIFI,
            &mut slot_flash,
            reset_str,
            &boot_id_hex,
            uji_acuan_lulus,
        )
        .await;
    } else {
        println!("[JARINGAN] Kredensial Wi-Fi (.env) belum diisi; perangkat masuk mode replay/live serial berkala.");
        let mut idx = 0usize;
        let mut seq = 1u32;
        loop {
            let cuplikan = &replay_data::DATA_REPLAY[idx % replay_data::JUMLAH_REPLAY];
            idx = (idx + 1) % replay_data::JUMLAH_REPLAY;
            let t0 = esp_hal::time::Instant::now();
            let hasil = inferensi::inferensi(&cuplikan.fitur);
            let lat_us = t0.elapsed().as_micros();
            let [a0, a1] = adc.baca_lsb();
            println!(
                "[TELEMETRI_LOKAL] seq={} sumber={} pred={} ({:.4}) lat={}us adc=[{},{}]",
                seq, cuplikan.sumber, hasil.label, hasil.skor_maks, lat_us, a0, a1
            );
            seq = seq.wrapping_add(1);
            Timer::after(Duration::from_secs(2)).await;
        }
    }
}
