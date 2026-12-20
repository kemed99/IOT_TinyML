"""Penangkap dan pengurai keluaran serial nyata dari ESP32-S3 pada COM13.

Menghasilkan berkas keluaran resmi Kelas 5A langsung dari papan:
- hasil/log_serial_papan.txt (+ sha256)
- hasil/uji_acuan_papan.csv
- hasil/waktu_inferensi.csv
- hasil/replay_hasil.csv
- hasil/live_rekaman.csv
- hasil/ota_status_T-OTA-01.log .. T-OTA-07.log
- hasil/ringkasan_papan.json
- dok/dat/waktu_inferensi_cdf.dat
- dok/dat/ota_timeline.dat
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from pathlib import Path

import pandas as pd
import serial


def reset_esp32s3_usb_jtag(ser: serial.Serial) -> None:
    """Pulsa RTS/DTR standar untuk mereset ESP32-S3 melalui USB-Serial/JTAG."""
    ser.dtr = False
    ser.rts = True
    time.sleep(0.1)
    ser.rts = False
    ser.dtr = False
    time.sleep(0.05)


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_vals[int(k)]
    return sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f)


def capture_from_port(port: str, baud: int, timeout_s: float) -> list[str]:
    lines: list[str] = []
    ser = serial.Serial(port, baudrate=baud, timeout=0.5)
    try:
        ser.reset_input_buffer()
        reset_esp32s3_usb_jtag(ser)
        deadline = time.monotonic() + timeout_s
        saw_done = False
        telemetri_extra = 0
        while time.monotonic() < deadline:
            raw = ser.readline()
            if not raw:
                if saw_done and telemetri_extra >= 2:
                    break
                continue
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            if line:
                lines.append(line)
                if "=== DIAGNOSTIK_AWAL_SELESAI ===" in line:
                    saw_done = True
                elif saw_done and "[TELEMETRI_LOKAL]" in line:
                    telemetri_extra += 1
                    if telemetri_extra >= 2:
                        break
    finally:
        ser.close()
    return lines


def parse_and_save(lines: list[str], hasil_dir: Path, dok_dat_dir: Path) -> dict:
    hasil_dir.mkdir(parents=True, exist_ok=True)
    dok_dat_dir.mkdir(parents=True, exist_ok=True)

    log_path = hasil_dir / "log_serial_papan.txt"
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (hasil_dir / "log_serial_papan.txt.sha256").write_text(
        f"{hashlib.sha256(log_path.read_bytes()).hexdigest()}  log_serial_papan.txt\n",
        encoding="utf-8",
    )

    uji_acuan_rows = []
    waktu_rows = []
    replay_rows = []
    live_rows = []
    ota_logs: dict[str, list[str]] = {f"T-OTA-0{i}": [] for i in range(1, 8)}
    ringkasan_lines: dict[str, str] = {}

    for line in lines:
        if line.startswith("UJI_ACUAN,"):
            p = line.split(",")
            uji_acuan_rows.append(
                {
                    "idx": int(p[1]),
                    "sumber": p[2],
                    "pred_idx": int(p[3]),
                    "pred_label": p[4],
                    "acuan_idx": int(p[5]),
                    "acuan_label": p[6],
                    "skor_maks": float(p[7]),
                    "selisih_prob_maks": float(p[8]),
                    "latensi_us": int(p[9]),
                }
            )
        elif line.startswith("WAKTU_INFERENSI,"):
            p = line.split(",")
            waktu_rows.append({"iterasi": int(p[1]), "latensi_us": int(p[2]), "latensi_ms": int(p[2]) / 1000.0})
        elif line.startswith("REPLAY_HASIL,"):
            p = line.split(",")
            replay_rows.append(
                {
                    "idx": int(p[1]),
                    "sumber": p[2],
                    "cuplikan_uji": p[3] == "true",
                    "acuan_idx": int(p[4]),
                    "acuan_label": p[5],
                    "pred_idx": int(p[6]),
                    "pred_label": p[7],
                    "skor_maks": float(p[8]),
                    "latensi_us": int(p[9]),
                    "cocok": p[10] == "true",
                }
            )
        elif line.startswith("LIVE_REKAMAN,"):
            p = line.split(",")
            live_rows.append(
                {
                    "idx": int(p[1]),
                    "uptime_ms": int(p[2]),
                    "adc_s00_lsb": int(p[3]),
                    "adc_s01_lsb": int(p[4]),
                    "tegangan_s00_mv": int(p[5]),
                    "tegangan_s01_mv": int(p[6]),
                }
            )
        elif line.startswith("OTA_LOG,"):
            p = line.split(",")
            kode = p[1]
            if kode in ota_logs:
                ota_logs[kode].append(line)
        elif line.startswith("RINGKASAN_"):
            k, _, v = line.partition(",")
            ringkasan_lines[k] = v

    if uji_acuan_rows:
        pd.DataFrame(uji_acuan_rows).to_csv(hasil_dir / "uji_acuan_papan.csv", index=False)
    if waktu_rows:
        pd.DataFrame(waktu_rows).to_csv(hasil_dir / "waktu_inferensi.csv", index=False)
    if replay_rows:
        pd.DataFrame(replay_rows).to_csv(hasil_dir / "replay_hasil.csv", index=False)
    if live_rows:
        pd.DataFrame(live_rows).to_csv(hasil_dir / "live_rekaman.csv", index=False)

    for kode, ota_lines in ota_logs.items():
        header = "jenis,skenario,state_sebelumnya,state,alasan,chunk_diterima,chunk_total,slot_aktif,fw_berjalan"
        (hasil_dir / f"ota_status_{kode}.log").write_text(
            header + "\n" + "\n".join(ota_lines) + "\n", encoding="utf-8"
        )

    # Bangkitkan dok/dat/waktu_inferensi_cdf.dat untuk gnuplot
    lat_ms_sorted = sorted(r["latensi_ms"] for r in waktu_rows)
    n_lat = len(lat_ms_sorted)
    if n_lat > 0:
        with (dok_dat_dir / "waktu_inferensi_cdf.dat").open("w", encoding="utf-8") as f:
            f.write("# latensi_ms proporsi_kumulatif\n")
            for idx, val in enumerate(lat_ms_sorted, start=1):
                f.write(f"{val:.4f} {idx / n_lat:.6f}\n")

    # Bangkitkan dok/dat/ota_timeline.dat untuk gnuplot dari T-OTA-01..07 (durasi sintetis indeks langkah)
    state_code = {
        "OFFERED": 1,
        "DOWNLOADING": 2,
        "VERIFYING": 3,
        "READY_TO_BOOT": 4,
        "REBOOTING": 5,
        "SELF_TEST": 6,
        "CONFIRMED": 7,
        "FAILED": 8,
        "ROLLED_BACK": 9,
    }
    with (dok_dat_dir / "ota_timeline.dat").open("w", encoding="utf-8") as f:
        f.write("# skenario_idx t_mulai_langkah t_selesai_langkah kode_keadaan\n")
        for s_idx, kode in enumerate(sorted(ota_logs.keys()), start=0):
            t_cur = 0.0
            for ln in ota_logs[kode]:
                st = ln.split(",")[3]
                if st in state_code:
                    f.write(f"{s_idx} {t_cur:.2f} {t_cur + 1.0:.2f} {state_code[st]}\n")
                    t_cur += 1.0

    selisih_list = [r["selisih_prob_maks"] for r in uji_acuan_rows]
    beda_count = sum(1 for r in uji_acuan_rows if r["pred_idx"] != r["acuan_idx"])
    replay_cocok = sum(1 for r in replay_rows if r["cocok"])

    summary = {
        "jumlah_baris_serial": len(lines),
        "uji_acuan": {
            "jumlah_vektor": len(uji_acuan_rows),
            "selisih_maks": max(selisih_list) if selisih_list else None,
            "selisih_rerata": sum(selisih_list) / len(selisih_list) if selisih_list else None,
            "beda_label": beda_count,
        },
        "waktu_inferensi": {
            "jumlah_pengulangan": n_lat,
            "min_ms": lat_ms_sorted[0] if n_lat else None,
            "median_ms": percentile(lat_ms_sorted, 0.50) if n_lat else None,
            "p95_ms": percentile(lat_ms_sorted, 0.95) if n_lat else None,
            "maks_ms": lat_ms_sorted[-1] if n_lat else None,
            "cache": "panas (setelah 1 pemanasan)",
            "cpu_mhz": 240,
        },
        "replay": {
            "jumlah_cuplikan": len(replay_rows),
            "cocok": replay_cocok,
            "akurasi_replay_data_latih_dan_uji": (replay_cocok / len(replay_rows)) if replay_rows else None,
        },
        "live": {
            "jumlah_sampel": len(live_rows),
        },
        "ota_onboard": {k: len(v) for k, v in ota_logs.items()},
        "ringkasan_papan_raw": ringkasan_lines,
    }
    (hasil_dir / "ringkasan_papan.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Tangkap dan urai log ESP32-S3 dari port serial")
    parser.add_argument("--port", default="COM13")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--timeout", type=float, default=45.0)
    parser.add_argument("--hasil-dir", type=Path, default=Path("hasil"))
    parser.add_argument("--dok-dat-dir", type=Path, default=Path("dok/dat"))
    args = parser.parse_args()

    lines = capture_from_port(args.port, args.baud, args.timeout)
    summary = parse_and_save(lines, args.hasil_dir, args.dok_dat_dir)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
