# SPK KIP Kuliah Universitas Lembah Dempo (FDSS)

Jalankan: `pip install -r requirements.txt` lalu `streamlit run app.py`
Link Streamlit: (isi setelah deploy)

## Arsitektur
- `fdss_engine.py`: cleaning, 15 kriteria, fuzzy Mamdani 4 dimensi (81 aturan, Centroid), peringkat, batch re-evaluasi
- `rules_config.json`: bobot, ambang batas, bobot dimensi
- `app.py`: portal Publik, Pendaftar, Operator (What-If), Admin
- `data_kip_persisten.db`: dibuat notebook (SQLite WAL); salin ke repo sebelum deploy

Catatan: data simulasi. Ganti password bawaan sebelum dipakai nyata.
