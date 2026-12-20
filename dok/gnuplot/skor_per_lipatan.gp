# Masukan: dok/dat/skor_per_lipatan.dat
# Kolom: 1 lipatan 2 macro_f1 3 balanced_acc 4 f1_garis_dasar
load "umum.gp"
set output "../gbr/skor_per_lipatan.pdf"

set xlabel "Lipatan validasi silang (GroupKFold batch)"
set ylabel "Skor (0-1)"
set yrange [0:1.05]
set xrange [-0.2:4.2]
set xtics ("B0 (D1m)" 0, "B1 (D3m)" 1, "B2 (D2m)" 2, "B3 (D2a)" 3, "B4 (D4a)" 4)
set key bottom left

plot "../dat/skor_per_lipatan.dat" using 1:2 with linespoints ls 1 title "LDA Macro-F1", \
     "" using 1:3 with linespoints ls 2 title "LDA Balanced Acc.", \
     "" using 1:4 with linespoints ls 9 title "Garis Dasar LogReg F1"
