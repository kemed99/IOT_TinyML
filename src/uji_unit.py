"""Uji unit pencegahan kebocoran data dan reproduktibilitas (T-VAL-01, T-VAL-03, T-VAL-04)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import numpy as np
import yaml

from muat import muat_features
from praproses import PenyekalaFitur


class UjiPencegahanKebocoran(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = yaml.safe_load(Path("src/konfigurasi.yaml").read_text(encoding="utf-8"))
        self.manifes = json.loads(Path("hasil/manifes_uji.json").read_text(encoding="utf-8"))

    def test_manifes_grup_terpisah(self) -> None:
        """T-VAL-01: Tidak ada batch atau exp yang berada di latih dan uji sekaligus."""
        for lip in self.manifes["lipatan_luar"]:
            self.assertTrue(set(lip["batch_latih"]).isdisjoint(set(lip["batch_uji"])))
            self.assertTrue(set(lip["exp_latih"]).isdisjoint(set(lip["exp_uji"])))
            self.assertEqual(
                lip["jumlah_baris_latih"] + lip["jumlah_baris_uji"],
                self.manifes["jumlah_total_sampel"],
            )

    def test_penyekalaan_hanya_lihat_latih(self) -> None:
        """T-VAL-03: Mengubah ekstrem data uji tidak memengaruhi parameter penskalaan latih."""
        rng = np.random.default_rng(self.cfg["proyek"]["seed"])
        X_train = rng.normal(loc=2.0, scale=0.5, size=(30, 16))
        X_test_a = rng.normal(loc=-5.0, scale=1.0, size=(10, 16))
        X_test_b = X_test_a * 1000.0 + 99999.0

        s1 = PenyekalaFitur().fit(X_train)
        s2 = PenyekalaFitur().fit(X_train)
        _ = s1.transform(X_test_a)
        _ = s2.transform(X_test_b)

        np.testing.assert_allclose(s1.rerata_, np.mean(X_train, axis=0), rtol=1e-12)
        np.testing.assert_allclose(s1.skala_, np.std(X_train, axis=0), rtol=1e-12)
        np.testing.assert_allclose(s1.rerata_, s2.rerata_, rtol=0.0, atol=0.0)
        np.testing.assert_allclose(s1.skala_, s2.skala_, rtol=0.0, atol=0.0)

    def test_dataset_d1_cocok_dengan_manifes(self) -> None:
        df, feat_cols, summary = muat_features(Path("data"), verify=True)
        self.assertEqual(summary["features_baris"], 58)
        self.assertEqual(len(feat_cols), 432)
        self.assertEqual(summary["features_nan"], 0)
        self.assertEqual(len(df), self.manifes["jumlah_total_sampel"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
