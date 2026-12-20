# Masukan: dok/dat/waktu_inferensi_cdf.dat
# Kolom: 1 latensi_ms 2 proporsi_kumulatif
load "umum.gp"
set output "../gbr/waktu_inferensi_cdf.pdf"

set xlabel "Waktu inferensi di papan ESP32-S3 (ms)"
set ylabel "Proporsi kumulatif"
set yrange [0:1.02]
set xrange [0:*]
set key bottom right

plot "../dat/waktu_inferensi_cdf.dat" using 1:2 ls 1 with lines title "CDF empiris (N=1000)"
