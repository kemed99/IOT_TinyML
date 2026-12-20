"""Pembangkit otomatis berkas bobot terkuantisasi firmware/src/model.rs (Bagian 7.3 & T-MOD-03)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from evaluasi import kuantisasi_simetris_per_kelas  # noqa: E402
from muat import LABEL_P1  # noqa: E402


def fmt_f32_slice(vals: np.ndarray, per_line: int = 8) -> str:
    items = [f"{float(v):.8e}_f32" for v in vals]
    lines = []
    for i in range(0, len(items), per_line):
        lines.append("    " + ", ".join(items[i : i + per_line]))
    return ",\n".join(lines)


def fmt_i8_slice(vals: np.ndarray, per_line: int = 16) -> str:
    items = [f"{int(v)}" for v in vals]
    lines = []
    for i in range(0, len(items), per_line):
        lines.append("        " + ", ".join(items[i : i + per_line]))
    return ",\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Ekspor bobot model Python ke Rust int8")
    parser.add_argument("--konfig", type=Path, default=Path("src/konfigurasi.yaml"))
    args = parser.parse_args()

    cfg = yaml.safe_load(args.konfig.read_text(encoding="utf-8"))
    hasil_dir = Path(cfg["jalur"]["hasil_dir"])
    out_rs = Path(cfg["jalur"]["firmware_model_rs"])
    out_rs.parent.mkdir(parents=True, exist_ok=True)

    art = joblib.load(hasil_dir / "model_terpilih.pkl")
    pipe = art["pipeline"]
    scaler = pipe.named_steps["scaler"]
    clf = pipe.named_steps["clf"]

    rerata = np.asarray(scaler.rerata_, dtype=np.float32)
    skala = np.asarray(scaler.skala_, dtype=np.float32)
    klip = float(scaler.klip_z_maks)
    coef = np.asarray(clf.coef_, dtype=np.float64)
    intercept = np.asarray(clf.intercept_, dtype=np.float32)

    n_kelas, n_fitur = coef.shape
    assert n_kelas == len(LABEL_P1), f"Jumlah kelas {n_kelas} != {len(LABEL_P1)}"

    w_q, w_scale = kuantisasi_simetris_per_kelas(coef)
    w_scale_f32 = w_scale.astype(np.float32)

    # Anggaran memori (T-MOD-03)
    bobot_q_bytes = int(w_q.nbytes)
    bobot_skala_bytes = int(w_scale_f32.nbytes)
    bias_bytes = int(intercept.nbytes)
    rerata_bytes = int(rerata.nbytes)
    skala_bytes = int(skala.nbytes)
    total_bobot_bytes = bobot_q_bytes + bobot_skala_bytes + bias_bytes + rerata_bytes + skala_bytes
    penyangga_bytes = n_fitur * 4 + n_kelas * 4 * 2  # z[432] + logits[12] + probs[12]

    bobot_maks = int(cfg["anggaran_perangkat"]["bobot_maks_byte"])
    penyangga_maks = int(cfg["anggaran_perangkat"]["penyangga_kerja_maks_byte"])
    if total_bobot_bytes > bobot_maks:
        raise RuntimeError(f"GAGAL G3: ukuran bobot {total_bobot_bytes} B > {bobot_maks} B")
    if penyangga_bytes > penyangga_maks:
        raise RuntimeError(f"GAGAL G3: ukuran penyangga {penyangga_bytes} B > {penyangga_maks} B")

    # Hash deterministik dari parameter terkuantisasi
    export_obj = {
        "schema_version": "1.0",
        "model_id": art["model_id"],
        "model_nama": art["model_nama"],
        "seed": int(art["seed"]),
        "jumlah_fitur": n_fitur,
        "jumlah_kelas": n_kelas,
        "klip_z_maks": klip,
        "fitur_rerata": [float(x) for x in rerata],
        "fitur_skala": [float(x) for x in skala],
        "bobot_q": w_q.tolist(),
        "bobot_skala": [float(x) for x in w_scale_f32],
        "bias": [float(x) for x in intercept],
        "ukuran_byte": {
            "bobot_q": bobot_q_bytes,
            "bobot_skala": bobot_skala_bytes,
            "bias": bias_bytes,
            "fitur_rerata": rerata_bytes,
            "fitur_skala": skala_bytes,
            "total_bobot": total_bobot_bytes,
            "penyangga_kerja": penyangga_bytes,
        },
    }
    canonical_bytes = json.dumps(export_obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    model_sha256 = hashlib.sha256(canonical_bytes).hexdigest()
    export_obj["model_sha256"] = model_sha256

    bobot_json = hasil_dir / "bobot_terkuantisasi.json"
    bobot_json.write_text(json.dumps(export_obj, indent=2) + "\n", encoding="utf-8")
    (hasil_dir / "bobot_terkuantisasi.json.sha256").write_text(
        f"{hashlib.sha256(bobot_json.read_bytes()).hexdigest()}  bobot_terkuantisasi.json\n",
        encoding="utf-8",
    )

    # Bangkitkan firmware/src/model.rs
    labels_rs = ",\n".join(f'    "{lbl}"' for lbl in LABEL_P1)
    w_rows_rs = ",\n".join(
        "    [\n" + fmt_i8_slice(w_q[c]) + "\n    ]" for c in range(n_kelas)
    )
    rs_src = f"""// DIBANGKITKAN OTOMATIS OLEH tools/ekspor_bobot.py -- JANGAN DIEDIT MANUAL.
// sumber_model  : hasil/model_terpilih.pkl
// model_nama    : {art["model_nama"]}
// seed          : {art["seed"]}
// skema         : {cfg["kuantisasi"]["skema"]}
// total_bobot   : {total_bobot_bytes} byte (anggaran maks {bobot_maks} byte)
// penyangga     : {penyangga_bytes} byte (anggaran maks {penyangga_maks} byte)

pub const MODEL_ID: &str = "{art["model_id"]}";
pub const MODEL_SHA256: &str = "{model_sha256}";

pub const JUMLAH_FITUR: usize = {n_fitur};
pub const JUMLAH_KELAS: usize = {n_kelas};
pub const KLIP_Z_MAKS: f32 = {klip:.6e}_f32;
pub const UKURAN_BOBOT_BYTE: usize = {total_bobot_bytes};
pub const UKURAN_PENYANGGA_BYTE: usize = {penyangga_bytes};

pub const LABEL_KELAS: [&str; JUMLAH_KELAS] = [
{labels_rs},
];

pub const FITUR_RERATA: [f32; JUMLAH_FITUR] = [
{fmt_f32_slice(rerata)},
];

pub const FITUR_SKALA: [f32; JUMLAH_FITUR] = [
{fmt_f32_slice(skala)},
];

pub const BOBOT_Q: [[i8; JUMLAH_FITUR]; JUMLAH_KELAS] = [
{w_rows_rs},
];

pub const BOBOT_SKALA: [f32; JUMLAH_KELAS] = [
{fmt_f32_slice(w_scale_f32)},
];

pub const BIAS: [f32; JUMLAH_KELAS] = [
{fmt_f32_slice(intercept)},
];
"""
    out_rs.write_text(rs_src, encoding="utf-8")
    rs_sha = hashlib.sha256(out_rs.read_bytes()).hexdigest()
    (hasil_dir / "model_rs.sha256").write_text(f"{rs_sha}  model.rs\n", encoding="utf-8")

    print(
        f"Ekspor selesai -> {out_rs}\n"
        f"  model_id={art['model_id']}, model_sha256={model_sha256}\n"
        f"  total_bobot={total_bobot_bytes} B (<= {bobot_maks} B), "
        f"penyangga={penyangga_bytes} B (<= {penyangga_maks} B)\n"
        f"  model.rs sha256={rs_sha}"
    )


if __name__ == "__main__":
    main()
