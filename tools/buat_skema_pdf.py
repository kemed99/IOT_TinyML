"""Pembangkit diagram vektor skema pengkondisian sinyal ESP32-S3 (dok/skema_pengkondisian.pdf)."""

from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches

def main() -> None:
    fig, ax = plt.subplots(figsize=(11, 5.2))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 5.2)
    ax.axis("off")

    ax.text(5.5, 4.85, "Rancangan Pengkondisian Sinyal & Jalur Akuisisi ESP32-S3 (Device 1 / g01-b01)",
            ha="center", va="center", fontsize=12, fontweight="bold", color="#1A2639")

    def box(x, y, w, h, title, body, fc="#EDF2F7", ec="#265C91"):
        p = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.08", facecolor=fc, edgecolor=ec, linewidth=1.5)
        ax.add_patch(p)
        ax.text(x + w/2, y + h*0.68, title, ha="center", va="center", fontsize=9.5, fontweight="bold", color="#102A43")
        ax.text(x + w/2, y + h*0.30, body, ha="center", va="center", fontsize=8.0, color="#334E68")

    # Mode Replay block
    box(0.35, 3.0, 2.65, 1.3, "Mode Replay (Aktif COM13)", "58 Cuplikan UCI D1\n(features.csv: 432 fitur)\nTersimpan di Flash (replay_data.rs)", fc="#EBF8FF", ec="#2B6CB0")

    # Mode Live block
    box(0.35, 0.7, 2.65, 1.5, "Mode Live (Rancangan Sensor)", "Larik Sensor Gas MOX 5V\n(Opsi: Figaro TGS / MQ)\natau ADS1115 I2C / ADC1", fc="#F0FFF4", ec="#2F855A")

    # Signal Conditioning block
    box(3.55, 0.7, 2.35, 1.5, "Pengkondisian Sinyal", "Pembagi Tegangan 10k / 20k\n(Batasi Vin <= 3.3V)\nPreheat >= 180 s | Tapis RC", fc="#FEFCBF", ec="#B7791F")

    # ESP32-S3 Acquisition block
    box(6.85, 1.6, 3.85, 2.7, "ESP32-S3 (Revision v0.2, 16 MB Flash)",
        "ADC1 (12-bit, 11dB): GPIO1 (s00) & GPIO2 (s01)\n"
        "Modul inferensi.rs: Penskalaan -> int8 LDA -> Softmax\n"
        "Partisi A/B OTA: factory / ota_0 / ota_1 (2 MB/slot)\n"
        "Komunikasi: USB-JTAG (COM13) + Wi-Fi/TLS MQTT", fc="#F7FAFC", ec="#1A365D")

    # Arrows
    ax.annotate("", xy=(6.77, 3.65), xytext=(3.08, 3.65), arrowprops=dict(arrowstyle="->", lw=1.8, color="#2B6CB0"))
    ax.text(4.92, 3.85, "432 fitur f32", ha="center", fontsize=8, color="#2B6CB0")

    ax.annotate("", xy=(3.47, 1.45), xytext=(3.08, 1.45), arrowprops=dict(arrowstyle="->", lw=1.8, color="#2F855A"))
    ax.annotate("", xy=(6.77, 2.15), xytext=(5.98, 1.55), arrowprops=dict(arrowstyle="->", lw=1.8, color="#B7791F"))
    ax.text(6.38, 1.32, "0 - 3.3 V", ha="center", va="top", fontsize=8, color="#B7791F")

    ax.text(5.5, 0.2, "Catatan status COM13 saat ini: mode replay aktif (58/58 cocok), mode live membaca ADC1 internal GPIO1/GPIO2 tanpa sensor MOX terpasang.",
            ha="center", va="center", fontsize=8, style="italic", color="#4A5568")

    out = Path("dok/skema_pengkondisian.pdf")
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, format="pdf", bbox_inches="tight")
    plt.close(fig)
    print(f"Disimpan: {out} ({out.stat().st_size} byte)")

if __name__ == "__main__":
    main()
