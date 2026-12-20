"""Pelatihan dan validasi silang bersarang bebas kebocoran untuk UCI D1 / Tugas P1.

Memenuhi Bagian 5.3.3, 5.3.4, 6.2.1, 6.3, serta T-VAL-01..04 dan T-MOD-01..02.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import random
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
import yaml
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.linear_model import LogisticRegression, RidgeClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from muat import LABEL_P1, muat_features
from praproses import PenyekalaFitur


def softmax_logits(logits: np.ndarray) -> np.ndarray:
    arr = np.asarray(logits, dtype=np.float64)
    if arr.ndim == 1:
        arr = arr[None, :]
    shifted = arr - np.max(arr, axis=1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=1, keepdims=True)


def buat_pipeline(nama_model: str, param: Any, cfg: dict) -> Pipeline:
    seed = int(cfg["proyek"]["seed"])
    eps = float(cfg["praproses"]["eps_skala"])
    klip = float(cfg["praproses"]["klip_z_maks"])
    scaler = PenyekalaFitur(eps_skala=eps, klip_z_maks=klip)

    if nama_model == "LogisticRegression":
        clf = LogisticRegression(
            C=float(param),
            max_iter=int(cfg["model"]["garis_dasar"]["max_iter"]),
            random_state=seed,
        )
    elif nama_model == "LinearDiscriminantAnalysis":
        shrink = param if param == "auto" else float(param)
        clf = LinearDiscriminantAnalysis(solver="lsqr", shrinkage=shrink)
    elif nama_model == "RidgeClassifier":
        clf = RidgeClassifier(alpha=float(param), random_state=seed)
    elif nama_model == "LinearSVC":
        clf = LinearSVC(C=float(param), max_iter=5000, random_state=seed)
    else:
        raise ValueError(f"Model tidak dikenal: {nama_model}")

    return Pipeline([("scaler", scaler), ("clf", clf)])


def hitung_metrik_lipatan(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    present = sorted(set(int(v) for v in y_true))
    absent = [idx for idx in range(len(LABEL_P1)) if idx not in present]
    macro_f1 = float(f1_score(y_true, y_pred, labels=present, average="macro", zero_division=0))
    bal_acc = float(balanced_accuracy_score(y_true, y_pred))
    acc = float(accuracy_score(y_true, y_pred))
    return {
        "macro_f1": macro_f1,
        "balanced_accuracy": bal_acc,
        "accuracy": acc,
        "jumlah_uji": int(len(y_true)),
        "kelas_hadir_idx": present,
        "kelas_absen_idx": absent,
        "kelas_absen_nama": [LABEL_P1[i] for i in absent],
    }


def evaluasi_nested_group_kfold(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    manifes: dict,
    nama_model: str,
    grid_param: List[Any],
    cfg: dict,
) -> dict:
    n_inner = int(cfg["validasi"]["n_splits_dalam"])
    fold_results = []
    oof_true: List[int] = []
    oof_pred: List[int] = []
    oof_prob: List[List[float]] = []
    oof_fold: List[int] = []

    for lip in manifes["lipatan_luar"]:
        fold_idx = int(lip["lipatan"])
        test_batches = set(lip["batch_uji"])
        test_mask = np.isin(groups, list(test_batches))
        train_mask = ~test_mask

        X_tr, y_tr, g_tr = X[train_mask], y[train_mask], groups[train_mask]
        X_te, y_te = X[test_mask], y[test_mask]

        # Validasi silang lingkar dalam (menghormati grup batch)
        inner_gkf = GroupKFold(n_splits=min(n_inner, len(set(g_tr))))
        best_param = grid_param[0]
        best_inner_score = -1.0
        inner_summary = []

        for p in grid_param:
            scores = []
            for itr, iva in inner_gkf.split(X_tr, y_tr, g_tr):
                pipe = buat_pipeline(nama_model, p, cfg)
                pipe.fit(X_tr[itr], y_tr[itr])
                pred_va = pipe.predict(X_tr[iva])
                present_va = sorted(set(int(v) for v in y_tr[iva]))
                sc = float(f1_score(y_tr[iva], pred_va, labels=present_va, average="macro", zero_division=0))
                scores.append(sc)
            mean_sc = float(np.mean(scores))
            inner_summary.append({"param": p, "mean_inner_macro_f1": mean_sc})
            if mean_sc > best_inner_score:
                best_inner_score = mean_sc
                best_param = p

        # Latih ulang pada seluruh latih lipatan luar dengan hiperparameter terbaik
        final_fold_pipe = buat_pipeline(nama_model, best_param, cfg)
        final_fold_pipe.fit(X_tr, y_tr)
        y_pred = final_fold_pipe.predict(X_te)

        if hasattr(final_fold_pipe, "predict_proba"):
            probs = final_fold_pipe.predict_proba(X_te)
        else:
            probs = softmax_logits(final_fold_pipe.decision_function(X_te))

        m = hitung_metrik_lipatan(y_te, y_pred)
        m["lipatan"] = fold_idx
        m["batch_uji"] = lip["batch_uji"]
        m["param_terpilih"] = best_param
        m["inner_best_macro_f1"] = best_inner_score
        m["inner_grid"] = inner_summary
        fold_results.append(m)

        oof_true.extend(int(v) for v in y_te)
        oof_pred.extend(int(v) for v in y_pred)
        oof_prob.extend(probs.tolist())
        oof_fold.extend([fold_idx] * len(y_te))

    macro_f1s = [r["macro_f1"] for r in fold_results]
    bal_accs = [r["balanced_accuracy"] for r in fold_results]
    accs = [r["accuracy"] for r in fold_results]

    oof_true_arr = np.asarray(oof_true, dtype=int)
    oof_pred_arr = np.asarray(oof_pred, dtype=int)
    cm = confusion_matrix(oof_true_arr, oof_pred_arr, labels=list(range(len(LABEL_P1))))

    return {
        "nama_model": nama_model,
        "lipatan": fold_results,
        "ringkasan_luar": {
            "macro_f1_rerata": float(np.mean(macro_f1s)),
            "macro_f1_std": float(np.std(macro_f1s, ddof=1)),
            "balanced_acc_rerata": float(np.mean(bal_accs)),
            "balanced_acc_std": float(np.std(bal_accs, ddof=1)),
            "accuracy_rerata": float(np.mean(accs)),
            "accuracy_std": float(np.std(accs, ddof=1)),
        },
        "oof_agregat": {
            "macro_f1": float(f1_score(oof_true_arr, oof_pred_arr, average="macro", zero_division=0)),
            "balanced_accuracy": float(balanced_accuracy_score(oof_true_arr, oof_pred_arr)),
            "accuracy": float(accuracy_score(oof_true_arr, oof_pred_arr)),
            "per_kelas": classification_report(
                oof_true_arr,
                oof_pred_arr,
                labels=list(range(len(LABEL_P1))),
                target_names=LABEL_P1,
                output_dict=True,
                zero_division=0,
            ),
            "matriks_kerancuan": cm.tolist(),
        },
        "oof_prediksi": [
            {
                "lipatan": int(oof_fold[i]),
                "y_true": int(oof_true[i]),
                "y_pred": int(oof_pred[i]),
                "label_true": LABEL_P1[oof_true[i]],
                "label_pred": LABEL_P1[oof_pred[i]],
                "probs": [round(float(x), 6) for x in oof_prob[i]],
            }
            for i in range(len(oof_true))
        ],
    }


def pilih_param_penuh(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    nama_model: str,
    grid_param: List[Any],
    cfg: dict,
) -> Any:
    gkf = GroupKFold(n_splits=int(cfg["validasi"]["n_splits_luar"]))
    best_p = grid_param[0]
    best_sc = -1.0
    for p in grid_param:
        scores = []
        for tr, va in gkf.split(X, y, groups):
            pipe = buat_pipeline(nama_model, p, cfg)
            pipe.fit(X[tr], y[tr])
            pred = pipe.predict(X[va])
            present = sorted(set(int(v) for v in y[va]))
            scores.append(float(f1_score(y[va], pred, labels=present, average="macro", zero_division=0)))
        m = float(np.mean(scores))
        if m > best_sc:
            best_sc = m
            best_p = p
    return best_p


def tulis_lingkungan(path: Path) -> None:
    pkgs = ["numpy", "pandas", "scipy", "scikit-learn", "PyYAML", "joblib", "paho-mqtt", "pyserial", "matplotlib"]
    lines = [
        f"Python: {platform.python_version()}",
        f"Platform: {platform.platform()}",
    ]
    for p in pkgs:
        try:
            lines.append(f"{p}: {importlib.metadata.version(p)}")
        except importlib.metadata.PackageNotFoundError:
            lines.append(f"{p}: tidak-terpasang")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Pelatihan dan validasi silang bersarang D1/P1")
    parser.add_argument("--konfig", type=Path, default=Path("src/konfigurasi.yaml"))
    args = parser.parse_args()

    cfg = yaml.safe_load(args.konfig.read_text(encoding="utf-8"))
    seed = int(cfg["proyek"]["seed"])
    random.seed(seed)
    np.random.seed(seed)

    data_dir = Path(cfg["jalur"]["data_dir"])
    hasil_dir = Path(cfg["jalur"]["hasil_dir"])
    hasil_dir.mkdir(parents=True, exist_ok=True)

    # Verifikasi hash manifes uji beku
    manifes_path = hasil_dir / "manifes_uji.json"
    manifes_sha_path = hasil_dir / "manifes_uji.json.sha256"
    expected_sha = manifes_sha_path.read_text(encoding="utf-8").split()[0].strip()
    actual_sha = hashlib.sha256(manifes_path.read_bytes()).hexdigest()
    if expected_sha != actual_sha:
        raise ValueError("Hash manifes_uji.json berubah setelah pembekuan!")
    manifes = json.loads(manifes_path.read_text(encoding="utf-8"))

    df, feat_cols, _ = muat_features(data_dir, verify=True)
    X = df[feat_cols].to_numpy(dtype=np.float64)
    y = df["label_idx"].to_numpy(dtype=int)
    groups = df[cfg["praproses"]["kolom_grup"]].to_numpy()

    # 1. Garis dasar (LogisticRegression)
    base_cfg = cfg["model"]["garis_dasar"]
    hasil_baseline = evaluasi_nested_group_kfold(
        X, y, groups, manifes, base_cfg["nama"], base_cfg["grid_C"], cfg
    )
    (hasil_dir / "metrik_garis_dasar.json").write_text(
        json.dumps(hasil_baseline, indent=2) + "\n", encoding="utf-8"
    )

    # 2. Kandidat model TinyML
    semua_kandidat: Dict[str, dict] = {"LogisticRegression": hasil_baseline}
    kandidat_meta = {
        "LogisticRegression": ("P1-logreg-v1", base_cfg["grid_C"]),
    }
    for cand in cfg["model"]["kandidat"]:
        nama = cand["nama"]
        if nama == "LinearDiscriminantAnalysis":
            grid = cand["grid_shrinkage"]
            model_name = "LinearDiscriminantAnalysis"
        elif nama == "RidgeClassifier":
            grid = cand["grid_alpha"]
            model_name = "RidgeClassifier"
        elif nama == "LinearSVC_Calibrated":
            grid = cand["grid_C"]
            model_name = "LinearSVC"
        else:
            raise ValueError(f"Kandidat tidak dikenal: {nama}")
        res = evaluasi_nested_group_kfold(X, y, groups, manifes, model_name, grid, cfg)
        semua_kandidat[nama] = res
        kandidat_meta[nama] = (cand["model_id"], grid)
        slug = nama.lower()
        (hasil_dir / f"metrik_{slug}.json").write_text(
            json.dumps(res, indent=2) + "\n", encoding="utf-8"
        )

    # 3. Pilih model terbaik berdasarkan Macro-F1 luar rata-rata (tie-break: balanced accuracy & OOF Macro-F1)
    # Cek juga anggaran memori bobot (12 * 432 * 1 + 432*4*2 + 12*4 = 8688 byte << 32768 byte)
    bobot_maks = int(cfg["anggaran_perangkat"]["bobot_maks_byte"])
    est_bytes = len(LABEL_P1) * len(feat_cols) + len(feat_cols) * 8 + len(LABEL_P1) * 4
    if est_bytes > bobot_maks:
        raise RuntimeError(f"Estimasi ukuran bobot {est_bytes} B melampaui anggaran {bobot_maks} B")

    terbaik_nama = max(
        semua_kandidat.keys(),
        key=lambda k: (
            semua_kandidat[k]["ringkasan_luar"]["macro_f1_rerata"],
            semua_kandidat[k]["ringkasan_luar"]["balanced_acc_rerata"],
            semua_kandidat[k]["oof_agregat"]["macro_f1"],
        ),
    )
    terbaik_res = semua_kandidat[terbaik_nama]
    terbaik_model_id, terbaik_grid = kandidat_meta[terbaik_nama]
    sklearn_name = "LinearSVC" if terbaik_nama == "LinearSVC_Calibrated" else terbaik_nama

    # Simpan skor per lipatan CSV untuk gnuplot (kolom: lipatan macro_f1 balanced_acc f1_garis_dasar acc_terpilih)
    rows_csv = ["lipatan,batch_uji,macro_f1,balanced_accuracy,accuracy,f1_garis_dasar,bal_acc_garis_dasar,param_terpilih"]
    for i in range(len(terbaik_res["lipatan"])):
        r_best = terbaik_res["lipatan"][i]
        r_base = hasil_baseline["lipatan"][i]
        rows_csv.append(
            f"{r_best['lipatan']},{r_best['batch_uji'][0]},{r_best['macro_f1']:.6f},"
            f"{r_best['balanced_accuracy']:.6f},{r_best['accuracy']:.6f},"
            f"{r_base['macro_f1']:.6f},{r_base['balanced_accuracy']:.6f},{r_best['param_terpilih']}"
        )
    (hasil_dir / "skor_per_lipatan.csv").write_text("\n".join(rows_csv) + "\n", encoding="utf-8")

    # Simpan matriks kerancuan penuh 12x12 untuk model terpilih
    cm = np.asarray(terbaik_res["oof_agregat"]["matriks_kerancuan"], dtype=int)
    cm_df = pd.DataFrame(cm, index=LABEL_P1, columns=LABEL_P1)
    cm_df.to_csv(hasil_dir / "matriks_kerancuan.csv", index_label="label_aktual")

    # Latih artefak final pada seluruh 58 sampel (dengan hiperparameter terbaik dari GroupKFold penuh)
    best_full_param = pilih_param_penuh(X, y, groups, sklearn_name, terbaik_grid, cfg)
    final_pipe = buat_pipeline(sklearn_name, best_full_param, cfg)
    final_pipe.fit(X, y)

    artefak = {
        "pipeline": final_pipe,
        "model_nama": terbaik_nama,
        "model_id": terbaik_model_id,
        "best_full_param": best_full_param,
        "feat_cols": feat_cols,
        "labels": LABEL_P1,
        "seed": seed,
        "manifes_sha256": actual_sha,
        "estimasi_bobot_byte": est_bytes,
    }
    model_pkl = hasil_dir / "model_terpilih.pkl"
    joblib.dump(artefak, model_pkl)

    # Ringkasan perbandingan semua model
    ringkasan = {
        "model_terpilih": terbaik_nama,
        "model_id": terbaik_model_id,
        "param_final": best_full_param,
        "manifes_sha256": actual_sha,
        "model_pkl_sha256": hashlib.sha256(model_pkl.read_bytes()).hexdigest(),
        "perbandingan": {
            k: {
                **v["ringkasan_luar"],
                "oof_macro_f1": v["oof_agregat"]["macro_f1"],
                "oof_balanced_accuracy": v["oof_agregat"]["balanced_accuracy"],
                "oof_accuracy": v["oof_agregat"]["accuracy"],
            }
            for k, v in semua_kandidat.items()
        },
    }
    (hasil_dir / "metrik_ringkasan_P1.json").write_text(
        json.dumps(ringkasan, indent=2) + "\n", encoding="utf-8"
    )
    tulis_lingkungan(hasil_dir / "lingkungan.txt")

    print("=== RINGKASAN NESTED GROUPKFOLD (P1 / D1) ===")
    for k, info in ringkasan["perbandingan"].items():
        print(
            f"{k:28s} | fold Macro-F1={info['macro_f1_rerata']:.4f} +/- {info['macro_f1_std']:.4f} "
            f"| BalAcc={info['balanced_acc_rerata']:.4f} | OOF Macro-F1={info['oof_macro_f1']:.4f}"
        )
    print(f"Model terpilih: {terbaik_nama} ({terbaik_model_id}), param_final={best_full_param}")


if __name__ == "__main__":
    main()
