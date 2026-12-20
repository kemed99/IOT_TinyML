# Masukan: dok/dat/per_kelas_f1.dat
# Kolom: 1 idx 2 label 3 f1_oof 4 support
load "umum.gp"
set terminal pdfcairo enhanced font "Sans,10" size 13.5cm,9cm
set output "../gbr/per_kelas_f1.pdf"

set bmargin 7.5
set xlabel "Kelas Target P1 (12 Kelas Gas D1)" offset 0,-1.5
set ylabel "F1-Score OOF (0-1)"
set yrange [0:1.12]
set xrange [-0.6:11.6]
set xtics rotate by 45 right font "Sans,8"
set style fill solid 0.85 border lc rgb "#265C91"
set boxwidth 0.65
set key top right

plot "../dat/per_kelas_f1.dat" using 1:3:xtic(2) with boxes lc rgb "#265C91" title "F1-Score OOF per kelas (58 sampel)"
