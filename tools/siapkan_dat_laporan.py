"""Pembangkit berkas .dat untuk gnuplot dan nilai.tex dari hasil pengujian nyata."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


def main() -> None:
    parser = argparse.ArgumentParser(description="Bangkitkan berkas .dat dan nilai.tex")
    parser.add_argument("--hasil-dir", type=Path, default=Path("hasil"))
    parser.add_argument("--dok-dir", type=Path, default=Path("dok"))
    parser.add_argument("--hanya-dat", action="store_true")
    args = parser.parse_args()

    dat_dir = args.dok_dir / "dat"
    dat_dir.mkdir(parents=True, exist_ok=True)

    # 1. skor_per_lipatan.dat
    df_fold = pd.read_csv(args.hasil_dir / "skor_per_lipatan.csv")
    with (dat_dir / "skor_per_lipatan.dat").open("w", encoding="utf-8") as f:
        f.write("# lipatan macro_f1 balanced_acc f1_garis_dasar\n")
        for _, r in df_fold.iterrows():
            f.write(
                f"{int(r['lipatan'])} {r['macro_f1']:.6f} "
                f"{r['balanced_accuracy']:.6f} {r['f1_garis_dasar']:.6f}\n"
            )

    # 1b. per_kelas_f1.dat
    metrik_lda = json.loads((args.hasil_dir / "metrik_lineardiscriminantanalysis.json").read_text(encoding="utf-8"))
    per_kelas = metrik_lda["oof_agregat"]["per_kelas"]
    labels_p1 = [
        "eth-0.1", "eth-0.3", "eth-1", "ace-0.1", "ace-0.3", "ace-1",
        "ace-0.1-eth-0.1", "ace-0.1-eth-0.3", "ace-0.3-eth-0.1",
        "ace-0.1-eth-1", "ace-1-eth-0.1", "air",
    ]
    with (dat_dir / "per_kelas_f1.dat").open("w", encoding="utf-8") as f:
        f.write("# idx label f1_oof support\n")
        for idx, lbl in enumerate(labels_p1):
            info = per_kelas[lbl]
            f.write(f"{idx} {lbl} {info['f1-score']:.6f} {int(info['support'])}\n")

    if args.hanya_dat:
        print("Berkas skor_per_lipatan.dat dan per_kelas_f1.dat ditulis.")
        return

    # 2. Baca hasil nyata pelatihan, ekspor bobot, dan pengujian papan
    audit = json.loads((args.hasil_dir / "audit_data_D1.json").read_text(encoding="utf-8"))
    ringkasan_ml = json.loads((args.hasil_dir / "metrik_ringkasan_P1.json").read_text(encoding="utf-8"))
    bobot = json.loads((args.hasil_dir / "bobot_terkuantisasi.json").read_text(encoding="utf-8"))
    eval_q = json.loads((args.hasil_dir / "evaluasi_kuantisasi_python.json").read_text(encoding="utf-8"))
    papan = json.loads((args.hasil_dir / "ringkasan_papan.json").read_text(encoding="utf-8"))
    fw_info_path = args.hasil_dir / "firmware_bin_info.json"
    fw_info = json.loads(fw_info_path.read_text(encoding="utf-8")) if fw_info_path.exists() else {}
    live_df = pd.read_csv(args.hasil_dir / "live_rekaman.csv")

    lda = ringkasan_ml["perbandingan"]["LinearDiscriminantAnalysis"]
    logreg = ringkasan_ml["perbandingan"]["LogisticRegression"]
    ridge = ringkasan_ml["perbandingan"]["RidgeClassifier"]
    svc = ringkasan_ml["perbandingan"]["LinearSVC_Calibrated"]

    lip_names = ["Nol", "Satu", "Dua", "Tiga", "Empat"]
    fold_cmds = []
    for i, r in df_fold.iterrows():
        nm = lip_names[int(r["lipatan"])]
        fold_cmds.append(f"\\newcommand{{\\fold{nm}MacroF}}{{{r['macro_f1']:.4f}}}")
        fold_cmds.append(f"\\newcommand{{\\fold{nm}BalAcc}}{{{r['balanced_accuracy']:.4f}}}")
        fold_cmds.append(f"\\newcommand{{\\fold{nm}Acc}}{{{r['accuracy']:.4f}}}")
        fold_cmds.append(f"\\newcommand{{\\fold{nm}BaseF}}{{{r['f1_garis_dasar']:.4f}}}")

    nilai_lines = [
        "% DIBANGKITKAN OTOMATIS OLEH tools/siapkan_dat_laporan.py -- JANGAN DIEDIT MANUAL.",
        f"\\newcommand{{\\dSatuJumlahSampel}}{{{audit['features_baris']}}}",
        f"\\newcommand{{\\dSatuJumlahKolom}}{{{audit['features_kolom_total']}}}",
        f"\\newcommand{{\\dSatuJumlahFitur}}{{{audit['features_kolom_fitur']}}}",
        f"\\newcommand{{\\dSatuRawBaris}}{{{audit['rawdata']['total_baris_data']}}}",
        f"\\newcommand{{\\dSatuRawKolom}}{{{audit['rawdata']['jumlah_kolom']}}}",
        f"\\newcommand{{\\dSatuRawKolomSinyal}}{{{audit['rawdata']['kolom_sinyal']}}}",
        f"\\newcommand{{\\ldaFoldMacroF}}{{{lda['macro_f1_rerata']:.4f}}}",
        f"\\newcommand{{\\ldaFoldMacroFStd}}{{{lda['macro_f1_std']:.4f}}}",
        f"\\newcommand{{\\ldaFoldBalAcc}}{{{lda['balanced_acc_rerata']:.4f}}}",
        f"\\newcommand{{\\ldaFoldBalAccStd}}{{{lda['balanced_acc_std']:.4f}}}",
        f"\\newcommand{{\\ldaFoldAcc}}{{{lda['accuracy_rerata']:.4f}}}",
        f"\\newcommand{{\\ldaFoldAccStd}}{{{lda['accuracy_std']:.4f}}}",
        f"\\newcommand{{\\ldaOOFMacroF}}{{{lda['oof_macro_f1']:.4f}}}",
        f"\\newcommand{{\\ldaOOFBalAcc}}{{{lda['oof_balanced_accuracy']:.4f}}}",
        f"\\newcommand{{\\ldaOOFAcc}}{{{lda['oof_accuracy']:.4f}}}",
        f"\\newcommand{{\\baseFoldMacroF}}{{{logreg['macro_f1_rerata']:.4f}}}",
        f"\\newcommand{{\\baseFoldMacroFStd}}{{{logreg['macro_f1_std']:.4f}}}",
        f"\\newcommand{{\\baseFoldBalAcc}}{{{logreg['balanced_acc_rerata']:.4f}}}",
        f"\\newcommand{{\\baseOOFMacroF}}{{{logreg['oof_macro_f1']:.4f}}}",
        f"\\newcommand{{\\ridgeFoldMacroF}}{{{ridge['macro_f1_rerata']:.4f}}}",
        f"\\newcommand{{\\ridgeFoldMacroFStd}}{{{ridge['macro_f1_std']:.4f}}}",
        f"\\newcommand{{\\ridgeFoldBalAcc}}{{{ridge['balanced_acc_rerata']:.4f}}}",
        f"\\newcommand{{\\ridgeOOFMacroF}}{{{ridge['oof_macro_f1']:.4f}}}",
        f"\\newcommand{{\\svcFoldMacroF}}{{{svc['macro_f1_rerata']:.4f}}}",
        f"\\newcommand{{\\svcFoldMacroFStd}}{{{svc['macro_f1_std']:.4f}}}",
        f"\\newcommand{{\\svcFoldBalAcc}}{{{svc['balanced_acc_rerata']:.4f}}}",
        f"\\newcommand{{\\svcOOFMacroF}}{{{svc['oof_macro_f1']:.4f}}}",
        *fold_cmds,
        f"\\newcommand{{\\bobotTotalByte}}{{{bobot['ukuran_byte']['total_bobot']}}}",
        f"\\newcommand{{\\penyanggaByte}}{{{bobot['ukuran_byte']['penyangga_kerja']}}}",
        f"\\newcommand{{\\simIntDeltaMaks}}{{{eval_q['simulasi_int8']['selisih_prob_maks_vs_f32']:.2e}}}",
        f"\\newcommand{{\\simIntBedaLabel}}{{{eval_q['simulasi_int8']['beda_label_vs_f32']}}}",
        f"\\newcommand{{\\papanJumlahVektor}}{{{papan['uji_acuan']['jumlah_vektor']}}}",
        f"\\newcommand{{\\papanSelisihMaks}}{{{papan['uji_acuan']['selisih_maks']:.2e}}}",
        f"\\newcommand{{\\papanSelisihRerata}}{{{papan['uji_acuan']['selisih_rerata']:.2e}}}",
        f"\\newcommand{{\\papanBedaLabel}}{{{papan['uji_acuan']['beda_label']}}}",
        f"\\newcommand{{\\papanJumlahIterasi}}{{{papan['waktu_inferensi']['jumlah_pengulangan']}}}",
        f"\\newcommand{{\\papanLatensiMinMs}}{{{papan['waktu_inferensi']['min_ms']:.3f}}}",
        f"\\newcommand{{\\papanLatensiMedianMs}}{{{papan['waktu_inferensi']['median_ms']:.4f}}}",
        f"\\newcommand{{\\papanLatensiPsembilanlimaMs}}{{{papan['waktu_inferensi']['p95_ms']:.3f}}}",
        f"\\newcommand{{\\papanLatensiMaksMs}}{{{papan['waktu_inferensi']['maks_ms']:.3f}}}",
        f"\\newcommand{{\\replayJumlah}}{{{papan['replay']['jumlah_cuplikan']}}}",
        f"\\newcommand{{\\replayCocok}}{{{papan['replay']['cocok']}}}",
        f"\\newcommand{{\\replayAkurasi}}{{{papan['replay']['akurasi_replay_data_latih_dan_uji']*100:.2f}}}",
        f"\\newcommand{{\\liveJumlahSampel}}{{{papan['live']['jumlah_sampel']}}}",
        f"\\newcommand{{\\liveSZeroMean}}{{{live_df['adc_s00_lsb'].mean():.2f}}}",
        f"\\newcommand{{\\liveSZeroMin}}{{{int(live_df['adc_s00_lsb'].min())}}}",
        f"\\newcommand{{\\liveSZeroMax}}{{{int(live_df['adc_s00_lsb'].max())}}}",
        f"\\newcommand{{\\liveSOneMean}}{{{live_df['adc_s01_lsb'].mean():.2f}}}",
        f"\\newcommand{{\\liveSOneMin}}{{{int(live_df['adc_s01_lsb'].min())}}}",
        f"\\newcommand{{\\liveSOneMax}}{{{int(live_df['adc_s01_lsb'].max())}}}",
        f"\\newcommand{{\\fwSizeByte}}{{{fw_info.get('bin_size_byte', 0)}}}",
        f"\\newcommand{{\\fwShaPenuh}}{{{fw_info.get('bin_sha256', '')}}}",
    ]
    (args.dok_dir / "nilai.tex").write_text("\n".join(nilai_lines) + "\n", encoding="utf-8")
    print("nilai.tex dan berkas .dat berhasil dibangkitkan.")


if __name__ == "__main__":
    main()
