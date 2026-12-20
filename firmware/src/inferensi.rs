// Modul inferensi TinyML murni (#![no_std]) -- terpisah dari akuisisi & jaringan (Gambar 7.1).

use crate::model::{
    BIAS, BOBOT_Q, BOBOT_SKALA, FITUR_RERATA, FITUR_SKALA, JUMLAH_FITUR, JUMLAH_KELAS,
    KLIP_Z_MAKS, LABEL_KELAS,
};

#[derive(Clone, Debug)]
pub struct HasilInferensi {
    pub label_idx: usize,
    pub label: &'static str,
    pub skor: [f32; JUMLAH_KELAS],
    pub skor_maks: f32,
}

/// Menjalankan penskalaan fitur identik dengan Python, perkalian bobot terkuantisasi int8,
/// dekuantisasi per kelas, dan softmax.
pub fn inferensi(masukan: &[f32; JUMLAH_FITUR]) -> HasilInferensi {
    let mut z = [0.0_f32; JUMLAH_FITUR];
    for j in 0..JUMLAH_FITUR {
        let mut val = (masukan[j] - FITUR_RERATA[j]) / FITUR_SKALA[j];
        if val > KLIP_Z_MAKS {
            val = KLIP_Z_MAKS;
        } else if val < -KLIP_Z_MAKS {
            val = -KLIP_Z_MAKS;
        }
        z[j] = val;
    }

    let mut logits = [0.0_f32; JUMLAH_KELAS];
    let mut max_logit = f32::NEG_INFINITY;

    for c in 0..JUMLAH_KELAS {
        let w_row = &BOBOT_Q[c];
        let mut acc = 0.0_f32;
        for j in 0..JUMLAH_FITUR {
            acc += z[j] * (w_row[j] as f32);
        }
        let logit = acc * BOBOT_SKALA[c] + BIAS[c];
        logits[c] = logit;
        if logit > max_logit {
            max_logit = logit;
        }
    }

    let mut skor = [0.0_f32; JUMLAH_KELAS];
    let mut sum_exp = 0.0_f32;
    for c in 0..JUMLAH_KELAS {
        let e = libm::expf(logits[c] - max_logit);
        skor[c] = e;
        sum_exp += e;
    }

    let inv_sum = if sum_exp > 0.0_f32 { 1.0_f32 / sum_exp } else { 1.0_f32 / (JUMLAH_KELAS as f32) };
    let mut best_idx = 0usize;
    let mut best_prob = -1.0_f32;
    for c in 0..JUMLAH_KELAS {
        let p = skor[c] * inv_sum;
        skor[c] = p;
        if p > best_prob {
            best_prob = p;
            best_idx = c;
        }
    }

    HasilInferensi {
        label_idx: best_idx,
        label: LABEL_KELAS[best_idx],
        skor,
        skor_maks: best_prob,
    }
}
