"""Validasi lokal skema muatan MQTT terhadap kontrak/muatan_v1.0.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import jsonschema

SUBTOPIK_TO_DEF = {
    "telemetry/inference": "inference",
    "telemetry/health": "health",
    "telemetry/raw": "raw",
    "state/online": "state",
    "event/alarm": "alarm",
    "ota/status": "ota_status",
}


def load_validators(schema_path: Path) -> dict[str, jsonschema.Draft202012Validator]:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    defs = schema["$defs"]
    validators = {}
    for sub, def_name in SUBTOPIK_TO_DEF.items():
        sub_schema = {"$ref": f"#/$defs/{def_name}", "$defs": defs}
        validators[sub] = jsonschema.Draft202012Validator(sub_schema)
    return validators


def main() -> None:
    schema_path = Path("kontrak/muatan_v1.0.json")
    validators = load_validators(schema_path)

    contoh = {
        "state/online": {
            "schema_version": "1.0",
            "device_id": "g01-b01",
            "msg_id": "g01-b01-0123abcd-000000001",
            "ts": None,
            "ts_sync": False,
            "uptime_ms": 1200,
            "fw_version": "1.0.0",
            "mode": "replay",
            "synthetic": False,
            "status": "online",
            "alasan": "boot",
            "slot_aktif": "factory",
        },
        "telemetry/inference": {
            "schema_version": "1.0",
            "device_id": "g01-b01",
            "msg_id": "g01-b01-0123abcd-000000002",
            "ts": None,
            "ts_sync": False,
            "uptime_ms": 1500,
            "fw_version": "1.0.0",
            "mode": "replay",
            "synthetic": False,
            "model_id": "P1-lda-v1",
            "model_sha256": "a" * 64,
            "tugas": "klasifikasi",
            "label": "eth-0.1",
            "label_idx": 0,
            "skor": [0.95] + [0.0045] * 11,
            "nilai": None,
            "nilai_satuan": None,
            "latensi_inferensi_us": 650,
            "sumber_cuplikan": "D1:day-4-afternoon:167",
            "label_acuan": "eth-0.1",
            "cuplikan_uji": True,
        },
        "telemetry/health": {
            "schema_version": "1.0",
            "device_id": "g01-b01",
            "msg_id": "g01-b01-0123abcd-000000003",
            "ts": None,
            "ts_sync": False,
            "uptime_ms": 30000,
            "fw_version": "1.0.0",
            "mode": "replay",
            "synthetic": False,
            "heap_bebas_byte": 80000,
            "rssi_dbm": -55,
            "reconnect_count": 0,
            "publish_gagal_count": 0,
            "inferensi_count": 29,
            "reset_reason": "ChipPowerOn",
            "slot_aktif": "factory",
        },
        "telemetry/raw": {
            "schema_version": "1.0",
            "device_id": "g01-b01",
            "msg_id": "g01-b01-0123abcd-000000004",
            "ts": None,
            "ts_sync": False,
            "uptime_ms": 31000,
            "fw_version": "1.0.0",
            "mode": "live",
            "synthetic": False,
            "kanal": ["s00", "s01", "s02", "s03"],
            "nilai_adc": [1024, 1100, 980, 1050],
            "nilai_satuan": "LSB",
        },
        "event/alarm": {
            "schema_version": "1.0",
            "device_id": "g01-b01",
            "msg_id": "g01-b01-0123abcd-000000005",
            "ts": None,
            "ts_sync": False,
            "uptime_ms": 32000,
            "fw_version": "1.0.0",
            "mode": "live",
            "synthetic": False,
            "jenis": "skor_rendah",
            "tingkat": "peringatan",
            "nilai_pemicu": 0.35,
            "ambang": 0.50,
            "pesan": "Skor keyakinan inferensi di bawah ambang",
        },
        "ota/status": {
            "schema_version": "1.0",
            "device_id": "g01-b01",
            "msg_id": "g01-b01-ota-000000001",
            "ts": None,
            "ts_sync": False,
            "uptime_ms": 33000,
            "campaign_id": "ota-20261220-01",
            "state": "DOWNLOADING",
            "state_sebelumnya": "OFFERED",
            "alasan": None,
            "chunk_diterima": 10,
            "chunk_total": 100,
            "fw_version_berjalan": "1.0.0",
            "fw_version_sasaran": "1.0.1",
        },
    }

    all_ok = True
    for sub, payload in contoh.items():
        raw = json.dumps(payload)
        assert len(raw.encode("utf-8")) <= 4096, f"{sub} > 4096 byte"
        errs = list(validators[sub].iter_errors(payload))
        if errs:
            all_ok = False
            print(f"[GAGAL] {sub}: {errs[0].message}")
        else:
            print(f"[LULUS] {sub} ({len(raw)} byte)")

    if not all_ok:
        sys.exit(1)
    print("Semua skema muatan v1.0 tervalidasi 100%.")


if __name__ == "__main__":
    main()
