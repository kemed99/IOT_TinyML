"""Evaluasi rinci model P1/D1 per lipatan, per kelas, serta simulasi kuantisasi int8."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import balanced_accuracy_score, f1_score, accuracy_score

from latih import softmax_logits
from muat import LABEL_P1, muat_features


def kuantisasi_simetris_per_kelas(coef: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Kuantisasi int8 simetris per baris kelas: W_q[c, j] in [-127, 127]."""
    scales = np.zeros(coef.shape[0], dtype=np.float64)
    w_q = np.zeros_like(coef, dtype=np.int8)
    for c in range(coef.shape[0]):
        max_abs = float(np.max(np.abs(coef[c])))
        s = max_abs / 127.0 if max_abs > 1e-12 else 1.0
        scales[c] = s
        w_q[c] = np.clip(np.rint(coef[c] / s), -127, 127).astype(np.int8)
    return w_q, scales


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluasi rinci model P1 dan dampak kuantisasi")
    parser.add_argument("--konfig", type=Path, default=Path("src/konfigurasi.yaml"))
    args = parser.parse_args()

    cfg = yaml.safe_load(args.konfig.read_text(encoding="utf-8"))
    hasil_dir = Path(cfg["jalur"]["hasil_dir"])
    data_dir = Path(cfg["jalur"]["data_dir"])

    ringkasan = json.loads((hasil_dir / "metrik_ringkasan_P1.json").read_text(encoding="utf-8"))
    terpilih_nama = ringkasan["model_terpilih"]
    slug = "garis_dasar" if terpilih_nama == "LogisticRegression" else ("linearsvc_calibrated" if terpilih_nama == "LinearSVC_Calibrated" else terpilih_nama.lower())
    metrik_path = hasil_dir / f"metrik_{slug}.json"
    metrik = json.loads(metrik_path.read_text(encoding="utf-8"))

    print(f"=== EVALUASI DETAIL: {terpilih_nama} ({ringkasan['model_id']}) ===")
    for r in metrik["lipatan"]:
        print(
            f"Lipatan {r['lipatan']} ({r['batch_uji'][0]:15s}, n={r['jumlah_uji']:2d}): "
            f"Macro-F1={r['macro_f1']:.4f}, BalAcc={r['balanced_accuracy']:.4f}, "
            f"Acc={r['accuracy']:.4f}, Param={r['param_terpilih']}, "
            f"Kelas absen={len(r['kelas_absen_nama'])}"
        )

    print("\n=== PERforma PER KELAS (OOF 58 sampel) ===")
    per_kelas = metrik["oof_agregat"]["per_kelas"]
    for lbl in LABEL_P1:
        info = per_kelas[lbl]
        print(
            f"  {lbl:16s} | P={info['precision']:.3f} R={info['recall']:.3f} "
            f"F1={info['f1-score']:.3f} (n={int(info['support'])})"
        )

    # Uji simulasi dampak kuantisasi int8 terhadap model final (f32 vs int8 di Python)
    art = joblib.load(hasil_dir / "model_terpilih.pkl")
    pipe = art["pipeline"]
    df, feat_cols, _ = muat_features(data_dir, verify=True)
    X = df[feat_cols].to_numpy(dtype=np.float64)
    y = df["label_idx"].to_numpy(dtype=int)

    scaler = pipe.named_steps["scaler"]
    clf = pipe.named_steps["clf"]
    X_z_f32 = scaler.transform(X).astype(np.float32)

    coef = np.asarray(clf.coef_, dtype=np.float64)
    intercept = np.asarray(clf.intercept_, dtype=np.float64)
    logits_f32 = X_z_f32 @ coef.astype(np.float32).T + intercept.astype(np.float32)
    probs_f32 = softmax_logits(logits_f32)
    pred_f32 = np.argmax(probs_f32, axis=1)

    w_q, w_scale = kuantisasi_simetris_per_kelas(coef)
    rerata_f32 = scaler.rerata_.astype(np.float32)
    skala_f32 = scaler.skala_.astype(np.float32)
    klip = np.float32(scaler.klip_z_maks)
    x_f32 = X.astype(np.float32)
    z_hw = np.clip((x_f32 - rerata_f32) / skala_f32, -klip, klip)
    logits_q = (z_hw @ w_q.astype(np.float32).T) * w_scale.astype(np.float32) + intercept.astype(np.float32)
    probs_q = softmax_logits(logits_q)
    pred_q = np.argmax(probs_q, axis=1)

    max_delta_prob = float(np.max(np.abs(probs_f32 - probs_q)))
    beda_label = int(np.sum(pred_f32 != pred_q))
    f1_f32 = float(f1_score(y, pred_f32, average="macro", zero_division=0))
    f1_q = float(f1_score(y, pred_q, average="macro", zero_division=0))
    bal_f32 = float(balanced_accuracy_score(y, pred_f32))
    bal_q = float(balanced_accuracy_score(y, pred_q))

    eval_kuant = {
        "python_f32": {
            "macro_f1_train_full": f1_f32,
            "balanced_acc_train_full": bal_f32,
            "accuracy_train_full": float(accuracy_score(y, pred_f32)),
        },
        "simulasi_int8": {
            "macro_f1_train_full": f1_q,
            "balanced_acc_train_full": bal_q,
            "accuracy_train_full": float(accuracy_score(y, pred_q)),
            "selisih_prob_maks_vs_f32": max_delta_prob,
            "beda_label_vs_f32": beda_label,
        },
    }
    (hasil_dir / "evaluasi_kuantisasi_python.json").write_text(
        json.dumps(eval_kuant, indent=2) + "\n", encoding="utf-8"
    )
    print(f"\nSimulasi kuantisasi int8 (58 sampel): max_delta_prob={max_delta_prob:.6f}, beda_label={beda_label}")


if __name__ == "__main__":
    main()
