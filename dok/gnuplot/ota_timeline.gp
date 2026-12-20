# Masukan: dok/dat/ota_timeline.dat
# Kolom: 1 skenario_idx 2 t_mulai 3 t_selesai 4 kode_keadaan
# 1 OFFERED 2 DOWNLOADING 3 VERIFYING 4 READY_TO_BOOT 5 REBOOTING 6 SELF_TEST 7 CONFIRMED 8 FAILED 9 ROLLED_BACK
load "umum.gp"
set terminal pdfcairo noenhanced font "Sans,10" size 13.5cm,8.5cm
set output "../gbr/ota_timeline.pdf"

set rmargin 18
set xlabel "Tahap transisi mesin keadaan (indeks langkah)"
set ylabel "Skenario uji OTA"
set yrange [-0.5:6.5]
set xrange [0:7.5]
set xtics 1
set ytics ("T-OTA-01" 0, "T-OTA-02" 1, "T-OTA-03" 2, "T-OTA-04" 3, "T-OTA-05" 4, "T-OTA-06" 5, "T-OTA-07" 6)
unset grid
set style fill solid 0.85 border lc rgb "#6E6E6E"

set palette defined (1 "#F1C40F", 2 "#3498DB", 3 "#2980B9", 4 "#1ABC9C", 5 "#8E44AD", 6 "#E67E22", 7 "#2ECC71", 8 "#E74C3C", 9 "#C0392B")
set cbrange [1:9]
set cbtics ("OFFERED" 1, "DOWNLOAD" 2, "VERIFY" 3, "READY" 4, "REBOOT" 5, "SELF_TEST" 6, "CONFIRMED" 7, "FAILED" 8, "ROLLED_BACK" 9) font "Sans,8"

plot "../dat/ota_timeline.dat" using (($2+$3)/2):1:(($3-$2)/2):(0.35):4 with boxxyerror lc palette notitle
