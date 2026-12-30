# Laporan Evaluasi dan Rekomendasi UAS SPK

## A. Audit
- Konstanta 115 dan 810 tidak ikut berubah saat bobot atau kriteria di rules_config.json diubah, sehingga indeks bisa terpotong di 1 atau bergeser.
- SKOR_MAX = B_dtsen + B_kip + B_kks + max(B_desil) + jumlah atas kriteria j dari max(B_p), p termasuk level kriteria j.
- SKOR_MIN = jumlah atas kriteria j dari min(B_p); bobot khusus minimum 0. Semua bobot dikali faktor pengali bila ada. Nilai saat ini: 140 dan 840.
- Data kosong dan ejaan tidak baku dibersihkan tanpa menghapus baris; peringkat kembar memakai method='min'.
- FDSS lebih sesuai daripada SAW/TOPSIS murni untuk batas yang kabur (penghasilan, kondisi hunian) karena satu nilai dapat menjadi anggota sebagian dari dua himpunan. Catatan: input penghasilan di data ini berupa kategori, jadi kekaburan diterapkan pada skor dimensi, bukan pada rupiah.

## D. Sensitivitas
|  | S1 Baseline | S2 Ekonomi | S3 Pelosok |
|---|---|---|---|
| 1 | KIP2026-0076 (#1) | KIP2026-0076 (#1) | KIP2026-0076 (#1) |
| 2 | KIP2026-0024 (#2) | KIP2026-0001 (#2) | KIP2026-0024 (#2) |
| 3 | KIP2026-0001 (#3) | KIP2026-0048 (#3) | KIP2026-0048 (#3) |
| 4 | KIP2026-0048 (#4) | KIP2026-0024 (#4) | KIP2026-0001 (#4) |
| 5 | KIP2026-0055 (#5) | KIP2026-0004 (#5) | KIP2026-0025 (#5) |
| 6 | KIP2026-0004 (#6) | KIP2026-0029 (#6) | KIP2026-0055 (#6) |
| 7 | KIP2026-0067 (#7) | KIP2026-0067 (#7) | KIP2026-0067 (#7) |
| 8 | KIP2026-0075 (#8) | KIP2026-0055 (#8) | KIP2026-0061 (#8) |
| 9 | KIP2026-0025 (#9) | KIP2026-0030 (#9) | KIP2026-0004 (#9) |
| 10 | KIP2026-0020 (#10) | KIP2026-0025 (#10) | KIP2026-0020 (#10) |

Korelasi Spearman:

|  | S1 Baseline | S2 Ekonomi | S3 Pelosok |
|---|---|---|---|
| S1 Baseline | 1.0 | 0.9427 | 0.9739 |
| S2 Ekonomi | 0.9427 | 1.0 | 0.9101 |
| S3 Pelosok | 0.9739 | 0.9101 | 1.0 |

## FDSS vs SAW
- KIP2026-0008: peringkat FDSS 29, SAW 3. Poin per dimensi: {'C1 Administrasi & Desil': 450, 'C2 Ekonomi Ortu': 60, 'C3 Hunian & Sanitasi': 160, 'C4 Tanggungan, Prestasi, Jarak': 45}. SAW menjumlahkan kriteria secara linear, sedangkan FDSS menilai tingkat tiap dimensi lewat aturan IF-THEN dengan bobot dimensi 35/30/20/15 persen. Penilaian mana yang lebih adil perlu dikonfirmasi lewat visitasi.
- KIP2026-0002: peringkat FDSS 27, SAW 2. Poin per dimensi: {'C1 Administrasi & Desil': 450, 'C2 Ekonomi Ortu': 65, 'C3 Hunian & Sanitasi': 140, 'C4 Tanggungan, Prestasi, Jarak': 60}. SAW menjumlahkan kriteria secara linear, sedangkan FDSS menilai tingkat tiap dimensi lewat aturan IF-THEN dengan bobot dimensi 35/30/20/15 persen. Penilaian mana yang lebih adil perlu dikonfirmasi lewat visitasi.

## Ringkasan Eksekutif
Kepada Rektor dan Wakil Rektor Bidang Kemahasiswaan Universitas Lembah Dempo. Dari 80 pendaftar, 64 lolos syarat desil, dengan 10 Sangat Layak, 33 Layak, dan 19 Dipertimbangkan.

Kuota yang disarankan adalah 43 orang (seluruh kategori Sangat Layak dan Layak), disesuaikan dengan pagu resmi. Bila pagu lebih kecil, gunakan urutan peringkat dan periksa skor kembar di batas kuota.

Sebanyak 19 kandidat Dipertimbangkan sebaiknya divisitasi: cek kondisi rumah, listrik, air, sanitasi, jarak, serta bukti penghasilan sebelum diputuskan.

Korelasi terendah terhadap baseline adalah 0.943. Perubahan bobot sebaiknya ditetapkan sebelum seleksi dibuka dan dicatat.

Keterbatasan: data ini simulasi, termasuk Jarak Pusat Kota. Fungsi keanggotaan dan bobot dimensi adalah asumsi yang perlu divalidasi pakar.
