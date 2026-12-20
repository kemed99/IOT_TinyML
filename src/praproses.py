"""Pra-pemrosesan fitur D1 yang bebas kebocoran data (Bagian 5.3.2 & 6.1).

Penyekalaan (StandardScaler + clipping z-score) dipasang HANYA di dalam lipatan latih
pada Pipeline scikit-learn, dan diekspor persis ke firmware Rust agar identik antara
Python dan perangkat ESP32-S3.
"""

from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin


class PenyekalaFitur(BaseEstimator, TransformerMixin):
    """Penskalaan standar (mean=0, std=1) dengan pelindung eps dan klip z-score."""

    def __init__(self, eps_skala: float = 1e-8, klip_z_maks: float = 12.0) -> None:
        self.eps_skala = float(eps_skala)
        self.klip_z_maks = float(klip_z_maks)

    def fit(self, X: np.ndarray, y: np.ndarray | None = None) -> "PenyekalaFitur":
        arr = np.asarray(X, dtype=np.float64)
        self.rerata_ = np.mean(arr, axis=0)
        std = np.std(arr, axis=0, ddof=0)
        self.skala_ = np.where(std < self.eps_skala, 1.0, std)
        self.n_features_in_ = arr.shape[1]
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        arr = np.asarray(X, dtype=np.float64)
        z = (arr - self.rerata_) / self.skala_
        if self.klip_z_maks > 0:
            z = np.clip(z, -self.klip_z_maks, self.klip_z_maks)
        return z
