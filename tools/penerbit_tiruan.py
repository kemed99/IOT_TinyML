"""Penerbit tiruan Kelas 5A (Bagian 1.5 & Bagian 9.5).

Mengirim muatan sesuai kontrak MQTT v1.0 dengan penanda wajib "synthetic": true
untuk pengujian platform 5C sebelum/selama integrasi perangkat.
Kredensial dibaca dari variabel lingkungan atau berkas rahasia.toml (.gitignore).
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import random
import ssl
import sys
import time
import uuid
from pathlib import Path

try:
    import tomllib
except ImportError:
    tomllib = None

import paho.mqtt.client as mqtt

LABEL_P1 = [
    "eth-0.1", "eth-0.3", "eth-1", "ace-0.1", "ace-0.3", "ace-1",
    "ace-0.1-eth-0.1", "ace-0.1-eth-0.3", "ace-0.3-eth-0.1",
    "ace-0.1-eth-1", "ace-1-eth-0.1", "air",
]


def load_credentials(secret_file: Path) -> tuple[str, str]:
    user = os.environ.get("MQTT_USER", "").strip()
    pw = os.environ.get("MQTT_PASS", "").strip()
    if (not user or not pw) and secret_file.exists() and tomllib is not None:
        data = tomllib.loads(secret_file.read_text(encoding="utf-8"))
        user = user or str(data.get("mqtt_user", "")).strip()
        pw = pw or str(data.get("mqtt_pass", "")).strip()
    return user, pw


def utc_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_common(device_id: str, boot_id: str, seq: int, fw_version: str) -> dict:
    return {
        "schema_version": "1.0",
        "device_id": device_id,
        "msg_id": f"{device_id}-{boot_id}-{seq:09d}",
        "ts": utc_iso(),
        "ts_sync": True,
        "uptime_ms": int((time.monotonic() * 1000) % 1_000_000_000),
        "fw_version": fw_version,
        "mode": "replay",
        "synthetic": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Penerbit tiruan MQTT 5A (synthetic=true)")
    parser.add_argument("--host", default=os.environ.get("MQTT_BROKER_HOST", "84aec46d41534b009368ec20fc74362c.s1.eu.hivemq.cloud"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("MQTT_BROKER_PORT", "8883")))
    parser.add_argument("--tls", action="store_true", default=True)
    parser.add_argument("--no-tls", dest="tls", action="store_false")
    parser.add_argument("--tenant", default=os.environ.get("IOT_TENANT", "a1-c3"))
    parser.add_argument("--device-id", default=os.environ.get("IOT_DEVICE_ID", "g01-b01"))
    parser.add_argument("--fw-version", default="1.0.0")
    parser.add_argument("--jumlah", type=int, default=5)
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--secret-file", type=Path, default=Path("rahasia.toml"))
    parser.add_argument("--dry-run", action="store_true", help="Cetak muatan JSON tanpa koneksi broker")
    args = parser.parse_args()

    boot_id = uuid.uuid4().hex[:8]
    seq = 1
    rng = random.Random(20262027)
    base_topic = f"iot5/{args.tenant}/{args.device_id}"

    online_msg = {
        **make_common(args.device_id, boot_id, seq, args.fw_version),
        "status": "online",
        "alasan": "boot",
        "slot_aktif": "factory",
    }
    seq += 1

    if args.dry_run:
        print(f"[DRY-RUN] {base_topic}/state/online")
        print(json.dumps(online_msg))
        for i in range(args.jumlah):
            idx = i % len(LABEL_P1)
            skor = [0.005] * 12
            skor[idx] = 0.945
            inf_msg = {
                **make_common(args.device_id, boot_id, seq, args.fw_version),
                "model_id": "P1-lda-v1",
                "model_sha256": "0" * 64,
                "tugas": "klasifikasi",
                "label": LABEL_P1[idx],
                "label_idx": idx,
                "skor": skor,
                "nilai": None,
                "nilai_satuan": None,
                "latensi_inferensi_us": 620 + rng.randint(0, 80),
                "sumber_cuplikan": f"D1:sintetis:sim{i:03d}",
                "label_acuan": LABEL_P1[idx],
                "cuplikan_uji": True,
            }
            seq += 1
            print(f"[DRY-RUN] {base_topic}/telemetry/inference")
            print(json.dumps(inf_msg))
        return

    user, pw = load_credentials(args.secret_file)
    if not user or not pw:
        print("Kredensial MQTT kosong. Isi MQTT_USER/MQTT_PASS atau rahasia.toml, atau gunakan --dry-run.", file=sys.stderr)
        sys.exit(2)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"tiruan-{args.device_id}-{boot_id}")
    client.username_pw_set(user, pw)
    if args.tls:
        client.tls_set(tls_version=ssl.PROTOCOL_TLS_CLIENT)

    will_msg = {
        **make_common(args.device_id, boot_id, 0, args.fw_version),
        "status": "offline",
        "alasan": "will",
        "slot_aktif": "factory",
    }
    client.will_set(f"{base_topic}/state/online", json.dumps(will_msg), qos=1, retain=True)
    client.connect(args.host, args.port, keepalive=60)
    client.loop_start()

    client.publish(f"{base_topic}/state/online", json.dumps(online_msg), qos=1, retain=True).wait_for_publish()
    for i in range(args.jumlah):
        idx = i % len(LABEL_P1)
        skor = [0.005] * 12
        skor[idx] = 0.945
        inf_msg = {
            **make_common(args.device_id, boot_id, seq, args.fw_version),
            "model_id": "P1-lda-v1",
            "model_sha256": "0" * 64,
            "tugas": "klasifikasi",
            "label": LABEL_P1[idx],
            "label_idx": idx,
            "skor": skor,
            "nilai": None,
            "nilai_satuan": None,
            "latensi_inferensi_us": 620 + rng.randint(0, 80),
            "sumber_cuplikan": f"D1:sintetis:sim{i:03d}",
            "label_acuan": LABEL_P1[idx],
            "cuplikan_uji": True,
        }
        seq += 1
        client.publish(f"{base_topic}/telemetry/inference", json.dumps(inf_msg), qos=1).wait_for_publish()
        time.sleep(max(1.0, args.interval))

    shutdown_msg = {
        **make_common(args.device_id, boot_id, seq, args.fw_version),
        "status": "offline",
        "alasan": "shutdown",
        "slot_aktif": "factory",
    }
    client.publish(f"{base_topic}/state/online", json.dumps(shutdown_msg), qos=1, retain=True).wait_for_publish()
    client.loop_stop()
    client.disconnect()
    print(f"Selesai menerbitkan {args.jumlah} pesan inferensi tiruan (synthetic=true).")


if __name__ == "__main__":
    main()
