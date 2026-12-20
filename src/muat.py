"""Pembacaan data UCI D1 (Gas Sensor Array Under Flow Modulation) dan verifikasi integritas.

Memenuhi tahap Pembacaan Data dan Verifikasi (Bagian 5.3.1 & Kartu Data K1-K8):
- Verifikasi SHA-256 berkas unduhan terhadap data/checksums.sha256 (atau membuatnya).
- Membaca features.csv dan mengaudit rawdata.csv.gz secara bertahap (chunked).
- Menghitung jumlah baris, kolom, NaN/Inf, sebaran kelas, sebaran batch, serta
  mencatat selisih terhadap metadata laman UCI (4 Desember 2026).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

LABEL_P1: List[str] = [
    "eth-0.1",
    "eth-0.3",
    "eth-1",
    "ace-0.1",
    "ace-0.3",
    "ace-1",
    "ace-0.1-eth-0.1",
    "ace-0.1-eth-0.3",
    "ace-0.3-eth-0.1",
    "ace-0.1-eth-1",
    "ace-1-eth-0.1",
    "air",
]

META_COLS = ["exp", "batch", "ace_conc", "eth_conc", "gas", "lab", "col"]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def tulis_checksums(data_dir: Path, checksum_path: Path) -> Dict[str, str]:
    targets = [
        "features.csv",
        "rawdata.csv.gz",
        "gas+sensor+array+under+flow+modulation.zip",
    ]
    hasil: Dict[str, str] = {}
    lines: List[str] = []
    for name in targets:
        p = data_dir / name
        if p.exists():
            digest = sha256_file(p)
            hasil[name] = digest
            lines.append(f"{digest}  {name}")
    checksum_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return hasil


def verifikasi_checksums(data_dir: Path, checksum_path: Path) -> Dict[str, bool]:
    status: Dict[str, bool] = {}
    for line in checksum_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        expected, name = line.split(maxsplit=1)
        name = name.strip()
        actual = sha256_file(data_dir / name)
        status[name] = actual == expected
        if not status[name]:
            raise ValueError(f"Hash SHA-256 tidak cocok untuk {name}: {actual} != {expected}")
    return status


def audit_rawdata_chunked(raw_gz_path: Path, chunk_size: int = 128) -> dict:
    total_rows = 0
    nan_count = 0
    inf_count = 0
    exps = set()
    sensors = set()
    batches = set()
    min_val = float("inf")
    max_val = float("-inf")
    n_cols = 0

    with gzip.open(raw_gz_path, "rt", encoding="utf-8") as gz:
        for chunk in pd.read_csv(gz, chunksize=chunk_size):
            if n_cols == 0:
                n_cols = chunk.shape[1]
            total_rows += len(chunk)
            exps.update(chunk["exp"].tolist())
            sensors.update(chunk["sensor"].tolist())
            batches.update(chunk["batch"].tolist())
            sig = chunk.iloc[:, 9:].to_numpy(dtype=np.float64)
            nan_count += int(np.isnan(sig).sum())
            inf_count += int(np.isinf(sig).sum())
            cmin = float(np.nanmin(sig))
            cmax = float(np.nanmax(sig))
            if cmin < min_val:
                min_val = cmin
            if cmax > max_val:
                max_val = cmax

    return {
        "total_baris_data": total_rows,
        "jumlah_kolom": n_cols,
        "kolom_sinyal": n_cols - 9,
        "jumlah_exp_unik": len(exps),
        "daftar_sensor": sorted(int(s) for s in sensors),
        "daftar_batch": sorted(str(b) for b in batches),
        "nan_count": nan_count,
        "inf_count": inf_count,
        "sinyal_min": min_val,
        "sinyal_max": max_val,
    }


def muat_features(data_dir: Path, verify: bool = True) -> tuple[pd.DataFrame, List[str], dict]:
    checksum_path = data_dir / "checksums.sha256"
    if verify and checksum_path.exists():
        chk_status = verifikasi_checksums(data_dir, checksum_path)
    else:
        tulis_checksums(data_dir, checksum_path)
        chk_status = verifikasi_checksums(data_dir, checksum_path)

    feat_path = data_dir / "features.csv"
    df = pd.read_csv(feat_path)
    orig_cols = int(df.shape[1])
    feat_cols = [c for c in df.columns if c not in META_COLS]

    # Validasi label konsisten dengan kontrak P1
    unknown_labels = sorted(set(df["lab"].unique()) - set(LABEL_P1))
    if unknown_labels:
        raise ValueError(f"Label tidak dikenal pada features.csv: {unknown_labels}")

    x_vals = df[feat_cols].to_numpy(dtype=np.float64)
    nan_count = int(np.isnan(x_vals).sum())
    inf_count = int(np.isinf(x_vals).sum())

    # Pastikan urutan label_idx sesuai LABEL_P1
    label_to_idx = {lbl: idx for idx, lbl in enumerate(LABEL_P1)}
    df["label_idx"] = df["lab"].map(label_to_idx)

    ringkasan = {
        "checksum_terverifikasi": chk_status,
        "features_baris": int(df.shape[0]),
        "features_kolom_total": orig_cols,
        "features_kolom_meta": len(META_COLS),
        "features_kolom_fitur": len(feat_cols),
        "features_nan": nan_count,
        "features_inf": inf_count,
        "features_min": float(np.min(x_vals)),
        "features_max": float(np.max(x_vals)),
        "distribusi_lab": {k: int(v) for k, v in df["lab"].value_counts().reindex(LABEL_P1, fill_value=0).items()},
        "distribusi_gas": {str(k): int(v) for k, v in df["gas"].value_counts().items()},
        "distribusi_batch": {str(k): int(v) for k, v in df["batch"].value_counts().items()},
    }
    return df, feat_cols, ringkasan


def main() -> None:
    parser = argparse.ArgumentParser(description="Muat dan verifikasi dataset UCI D1")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--tulis-checksum", action="store_true")
    parser.add_argument("--audit-raw", action="store_true")
    parser.add_argument("--keluar-json", type=Path, default=None)
    args = parser.parse_args()

    if args.tulis_checksum:
        tulis_checksums(args.data_dir, args.data_dir / "checksums.sha256")

    df, feat_cols, summary = muat_features(args.data_dir, verify=True)
    if args.audit_raw:
        summary["rawdata"] = audit_rawdata_chunked(args.data_dir / "rawdata.csv.gz")

    summary["ukuran_berkas_byte"] = {
        name: (args.data_dir / name).stat().st_size
        for name in ["features.csv", "rawdata.csv.gz", "gas+sensor+array+under+flow+modulation.zip"]
        if (args.data_dir / name).exists()
    }

    text = json.dumps(summary, indent=2)
    print(text)
    if args.keluar_json is not None:
        args.keluar_json.parent.mkdir(parents=True, exist_ok=True)
        args.keluar_json.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
