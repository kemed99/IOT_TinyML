"""Pembangkit >= 100 vektor uji acuan & data replay berlabel untuk ESP32-S3 (Bagian 7.4 & 8.2)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from latih import softmax_logits  # noqa: E402
from muat import LABEL_P1, muat_features  # noqa: E402


def fmt_f32_array(arr: np.ndarray) -> str:
    return ", ".join(f"{float(v):.8e}_f32" for v in arr)


def main() -> None:
    parser = argparse.ArgumentParser(description="Buat >= 100 vektor acuan dan data replay D1")
    parser.add_argument("--konfig", type=Path, default=Path("src/konfigurasi.yaml"))
    args = parser.parse_args()

    cfg = yaml.safe_load(args.konfig.read_text(encoding="utf-8"))
    seed = int(cfg["proyek"]["seed"])
    rng = np.random.default_rng(seed)

    data_dir = Path(cfg["jalur"]["data_dir"])
    hasil_dir = Path(cfg["jalur"]["hasil_dir"])
    bobot_obj = json.loads((hasil_dir / "bobot_terkuantisasi.json").read_text(encoding="utf-8"))
    art = joblib.load(hasil_dir / "model_terpilih.pkl")
    pipe = art["pipeline"]

    df, feat_cols, _ = muat_features(data_dir, verify=True)
    X_all = df[feat_cols].to_numpy(dtype=np.float32)
    y_all = df["label_idx"].to_numpy(dtype=int)

    # Susun urutan replay: dahulukan batch holdout utama (day-4-afternoon), lalu batch lainnya
    holdout_batch = cfg["validasi"]["batch_holdout_utama"]
    holdout_mask = (df["batch"] == holdout_batch).to_numpy()
    ordered_indices = np.concatenate([np.where(holdout_mask)[0], np.where(~holdout_mask)[0]])

    # 1. Seluruh 58 cuplikan nyata UCI D1 (sudah mencakup kelas langka 3 sampel, air, serta min/max nyata)
    vektor_list = []
    meta_list = []
    for idx in ordered_indices:
        row = df.iloc[int(idx)]
        vektor_list.append(X_all[int(idx)])
        meta_list.append(
            {
                "asal": "uci_nyata",
                "sumber_cuplikan": f"D1:{row['batch']}:{int(row['exp'])}",
                "label_data": str(row["lab"]),
                "label_data_idx": int(row["label_idx"]),
                "cuplikan_uji": bool(row["batch"] == holdout_batch),
            }
        )

    # 2. Tambah 42 vektor kasus batas / ekstrem deterministik -> tepat 100 vektor acuan
    x_min = np.min(X_all, axis=0)
    x_max = np.max(X_all, axis=0)
    x_mean = np.mean(X_all, axis=0)
    x_std = np.std(X_all, axis=0)
    x_zero = np.zeros(X_all.shape[1], dtype=np.float32)

    edge_cases = [
        ("batas_ekstrem", "D1:batas:min_fitur", x_min),
        ("batas_ekstrem", "D1:batas:max_fitur", x_max),
        ("batas_ekstrem", "D1:batas:nol_fitur", x_zero),
        ("batas_ekstrem", "D1:batas:rerata_fitur", x_mean),
        ("batas_ekstrem", "D1:batas:minus_5std", x_mean - 5.0 * x_std),
        ("batas_ekstrem", "D1:batas:plus_5std", x_mean + 5.0 * x_std),
        ("batas_ekstrem", "D1:batas:klip_neg_20std", x_mean - 20.0 * x_std),
        ("batas_ekstrem", "D1:batas:klip_pos_20std", x_mean + 20.0 * x_std),
    ]
    for asal, src, vec in edge_cases:
        vektor_list.append(vec.astype(np.float32))
        meta_list.append(
            {
                "asal": asal,
                "sumber_cuplikan": src,
                "label_data": "NA",
                "label_data_idx": 255,
                "cuplikan_uji": False,
            }
        )

    # Sisa 34 vektor dari perturbasi terarah di sekitar kelas terjarang (ace-1, ace-0.1-eth-1, ace-1-eth-0.1, air) & uji acak
    rare_classes = ["ace-1", "ace-0.1-eth-1", "ace-1-eth-0.1", "air", "eth-0.3", "ace-0.1-eth-0.1"]
    rare_pool = df.index[df["lab"].isin(rare_classes)].tolist()
    n_needed = int(cfg["kuantisasi"]["jumlah_vektor_acuan"]) - len(vektor_list)
    for k in range(n_needed):
        base_idx = rare_pool[k % len(rare_pool)] if k < 24 else int(ordered_indices[k % len(ordered_indices)])
        noise_scale = 0.05 if k < 24 else 0.15
        vec = X_all[base_idx] + rng.normal(0.0, noise_scale, size=X_all.shape[1]).astype(np.float32) * np.maximum(x_std, 1e-4)
        row = df.iloc[base_idx]
        vektor_list.append(vec.astype(np.float32))
        meta_list.append(
            {
                "asal": "batas_perturbasi",
                "sumber_cuplikan": f"D1:batas:pert_{k:02d}_exp{int(row['exp'])}",
                "label_data": str(row["lab"]),
                "label_data_idx": int(row["label_idx"]),
                "cuplikan_uji": False,
            }
        )

    X_ref = np.stack(vektor_list, axis=0).astype(np.float32)
    assert X_ref.shape == (100, 432)

    # Keluaran acuan Python f32 (sesuai definisi model terlatih)
    scaler = pipe.named_steps["scaler"]
    clf = pipe.named_steps["clf"]
    z_f32 = np.clip((X_ref - scaler.rerata_.astype(np.float32)) / scaler.skala_.astype(np.float32), -float(scaler.klip_z_maks), float(scaler.klip_z_maks))
    logits_f32 = z_f32 @ clf.coef_.astype(np.float32).T + clf.intercept_.astype(np.float32)
    probs_f32 = softmax_logits(logits_f32)
    pred_f32 = np.argmax(probs_f32, axis=1)

    # Simulasi int8 di Python (menggunakan bobot_terkuantisasi.json)
    w_q = np.asarray(bobot_obj["bobot_q"], dtype=np.float32)
    w_s = np.asarray(bobot_obj["bobot_skala"], dtype=np.float32)
    bias = np.asarray(bobot_obj["bias"], dtype=np.float32)
    logits_q = (z_f32 @ w_q.T) * w_s + bias
    probs_q = softmax_logits(logits_q)
    pred_q = np.argmax(probs_q, axis=1)

    # Tulis hasil/vektor_acuan.csv
    rows = []
    for i in range(len(X_ref)):
        delta = float(np.max(np.abs(probs_f32[i] - probs_q[i])))
        rec = {
            "idx": i,
            "asal": meta_list[i]["asal"],
            "sumber_cuplikan": meta_list[i]["sumber_cuplikan"],
            "label_data": meta_list[i]["label_data"],
            "pred_py_f32_idx": int(pred_f32[i]),
            "pred_py_f32_label": LABEL_P1[int(pred_f32[i])],
            "prob_py_f32_maks": float(np.max(probs_f32[i])),
            "pred_sim_int8_idx": int(pred_q[i]),
            "pred_sim_int8_label": LABEL_P1[int(pred_q[i])],
            "selisih_sim_vs_f32": delta,
        }
        for c in range(len(LABEL_P1)):
            rec[f"prob_f32_c{c}"] = float(probs_f32[i, c])
        rows.append(rec)
    pd.DataFrame(rows).to_csv(hasil_dir / "vektor_acuan.csv", index=False)

    # Tulis firmware/src/vektor_acuan.rs (100 vektor uji acuan)
    out_vektor_rs = Path(cfg["jalur"]["firmware_vektor_rs"])
    out_vektor_rs.parent.mkdir(parents=True, exist_ok=True)
    vec_entries = []
    prob_entries = []
    label_entries = []
    sumber_entries = []
    for i in range(len(X_ref)):
        vec_entries.append(f"    [{fmt_f32_array(X_ref[i])}]")
        prob_entries.append(f"    [{fmt_f32_array(probs_f32[i])}]")
        label_entries.append(f"    {int(pred_f32[i])}")
        sumber_entries.append(f'    "{meta_list[i]["sumber_cuplikan"]}"')

    vec_block = ",\n".join(vec_entries)
    prob_block = ",\n".join(prob_entries)
    label_block = ",\n".join(label_entries)
    sumber_block = ",\n".join(sumber_entries)

    vektor_rs_src = f"""// DIBANGKITKAN OTOMATIS OLEH tools/buat_vektor_acuan.py -- JANGAN DIEDIT MANUAL.
use crate::model::{{JUMLAH_FITUR, JUMLAH_KELAS}};

pub const JUMLAH_VEKTOR_ACUAN: usize = {len(X_ref)};

pub static VEKTOR_UJI: [[f32; JUMLAH_FITUR]; JUMLAH_VEKTOR_ACUAN] = [
{vec_block}
];

pub static KELUARAN_ACUAN_PROB: [[f32; JUMLAH_KELAS]; JUMLAH_VEKTOR_ACUAN] = [
{prob_block}
];

pub const KELUARAN_ACUAN_IDX: [u8; JUMLAH_VEKTOR_ACUAN] = [
{label_block}
];

pub const SUMBER_VEKTOR: [&str; JUMLAH_VEKTOR_ACUAN] = [
{sumber_block}
];
"""
    out_vektor_rs.write_text(vektor_rs_src, encoding="utf-8")

    # Tulis firmware/src/replay_data.rs (58 cuplikan nyata berlabel UCI D1)
    out_replay_rs = Path(cfg["jalur"]["firmware_replay_rs"])
    replay_entries = []
    for i in range(len(df)):
        m = meta_list[i]
        replay_entries.append(
            "    CuplikanReplay {\n"
            f'        sumber: "{m["sumber_cuplikan"]}",\n'
            f'        label_acuan_idx: {m["label_data_idx"]},\n'
            f'        cuplikan_uji: {"true" if m["cuplikan_uji"] else "false"},\n'
            f"        fitur: [{fmt_f32_array(X_ref[i])}],\n"
            "    }"
        )
    replay_block = ",\n".join(replay_entries)
    replay_rs_src = f"""// DIBANGKITKAN OTOMATIS OLEH tools/buat_vektor_acuan.py -- JANGAN DIEDIT MANUAL.
use crate::model::JUMLAH_FITUR;

pub struct CuplikanReplay {{
    pub sumber: &'static str,
    pub label_acuan_idx: u8,
    pub cuplikan_uji: bool,
    pub fitur: [f32; JUMLAH_FITUR],
}}

pub const JUMLAH_REPLAY: usize = {len(df)};

pub static DATA_REPLAY: [CuplikanReplay; JUMLAH_REPLAY] = [
{replay_block}
];
"""
    out_replay_rs.write_text(replay_rs_src, encoding="utf-8")

    max_delta_100 = float(np.max(np.abs(probs_f32 - probs_q)))
    beda_100 = int(np.sum(pred_f32 != pred_q))
    print(
        f"100 vektor acuan dan 58 cuplikan replay ditulis.\n"
        f"  Simulasi int8 vs Python f32 (100 vektor): max_delta={max_delta_100:.6f}, beda_label={beda_100}"
    )


if __name__ == "__main__":
    main()
