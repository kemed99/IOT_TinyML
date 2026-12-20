"""Pembekuan manifes himpunan uji sebelum penyetelan model dimulai (Bagian 6.4 & T-VAL-02)."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
from pathlib import Path

import yaml
from sklearn.model_selection import GroupKFold

from muat import LABEL_P1, muat_features


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Bekukan manifes uji D1 sebelum penyetelan")
    parser.add_argument("--konfig", type=Path, default=Path("src/konfigurasi.yaml"))
    args = parser.parse_args()

    cfg = yaml.safe_load(args.konfig.read_text(encoding="utf-8"))
    data_dir = Path(cfg["jalur"]["data_dir"])
    hasil_dir = Path(cfg["jalur"]["hasil_dir"])
    hasil_dir.mkdir(parents=True, exist_ok=True)

    df, feat_cols, _ = muat_features(data_dir, verify=True)
    groups = df[cfg["praproses"]["kolom_grup"]].to_numpy()
    n_splits = int(cfg["validasi"]["n_splits_luar"])

    gkf = GroupKFold(n_splits=n_splits)
    lipatan = []
    for fold_idx, (train_idx, test_idx) in enumerate(gkf.split(df[feat_cols], df["label_idx"], groups)):
        test_batches = sorted(set(groups[test_idx].tolist()))
        train_batches = sorted(set(groups[train_idx].tolist()))
        present_labels = sorted(set(df.iloc[test_idx]["lab"].tolist()), key=lambda l: LABEL_P1.index(l))
        absent_labels = [l for l in LABEL_P1 if l not in present_labels]
        lipatan.append(
            {
                "lipatan": fold_idx,
                "batch_latih": train_batches,
                "batch_uji": test_batches,
                "exp_latih": [int(x) for x in df.iloc[train_idx]["exp"].tolist()],
                "exp_uji": [int(x) for x in df.iloc[test_idx]["exp"].tolist()],
                "jumlah_baris_latih": int(len(train_idx)),
                "jumlah_baris_uji": int(len(test_idx)),
                "kelas_uji_hadir": present_labels,
                "kelas_uji_absen": absent_labels,
            }
        )

    manifes = {
        "schema_version": "1.0",
        "dataset": cfg["proyek"]["dataset"],
        "dataset_doi": cfg["proyek"]["dataset_doi"],
        "tugas": cfg["proyek"]["tugas"],
        "protokol": cfg["validasi"]["protokol"],
        "variabel_kelompok": cfg["praproses"]["kolom_grup"],
        "jumlah_total_sampel": int(len(df)),
        "jumlah_fitur": len(feat_cols),
        "jumlah_kelas": len(LABEL_P1),
        "seed": int(cfg["proyek"]["seed"]),
        "batch_holdout_utama": cfg["validasi"]["batch_holdout_utama"],
        "dibekukan_pada": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "lipatan_luar": lipatan,
        "catatan": "Manifes ini dibekukan dan di-commit sebelum penyetelan hiperparameter dimulai (Bagian 6.4).",
    }

    manifes_path = hasil_dir / "manifes_uji.json"
    manifes_path.write_text(json.dumps(manifes, indent=2) + "\n", encoding="utf-8")
    digest = sha256_file(manifes_path)
    (hasil_dir / "manifes_uji.json.sha256").write_text(
        f"{digest}  manifes_uji.json\n", encoding="utf-8"
    )
    print(f"Manifes dibekukan: {manifes_path} (sha256={digest})")


if __name__ == "__main__":
    main()
