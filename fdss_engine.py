import re, json, copy, itertools, sqlite3
from datetime import datetime
import numpy as np
import pandas as pd

LEVEL = {"pekerjaan_ayah":["P1","P2","P3","P4","P5","P6"], "pekerjaan_ibu":["P1","P2","P3","P4","P5","P6"],
 "penghasilan_ayah":["P1","P2","P3","P4","P5"], "penghasilan_ibu":["P1","P2","P3","P4","P5"],
 "rumah":["P1","P2","P3","P4"], "listrik":["P1","P2","P3","P4"], "tanah":["P1","P2","P3","P4","P5"],
 "bangunan":["P1","P2","P3","P4","P5"], "air":["P1","P2","P3","P4"], "mck":["P1","P2","P3"],
 "prestasi":["P1","P2","P3","P4","P5"], "tanggungan":["P1","P2","P3","P4","P5","P6"], "jarak":["P1","P2","P3","P4","P5"]}
DIMENSI = {"C1":["aktif_dtsen","desil","no_kip","no_kks"],
 "C2":["pekerjaan_ayah","pekerjaan_ibu","penghasilan_ayah","penghasilan_ibu"],
 "C3":["rumah","listrik","tanah","bangunan","air","mck"], "C4":["tanggungan","prestasi","jarak"]}
NAMA_DIM = {"C1":"C1 Administrasi & Desil","C2":"C2 Ekonomi Ortu","C3":"C3 Hunian & Sanitasi","C4":"C4 Tanggungan, Prestasi, Jarak"}
KOLOM_DB = {"Aktif DTSEN":"aktif_dtsen","Desil DTSEN":"desil_dtsen","No. KIP":"no_kip","No. KKS":"no_kks",
 "Pekerjaan Ayah":"pekerjaan_ayah","Pekerjaan Ibu":"pekerjaan_ibu","Penghasilan Ayah":"penghasilan_ayah",
 "Penghasilan Ibu":"penghasilan_ibu","Kepemilikan Rumah":"kepemilikan_rumah","Sumber Listrik":"sumber_listrik",
 "Luas Tanah":"luas_tanah","Luas Bangunan":"luas_bangunan","Sumber Air":"sumber_air","MCK":"mck",
 "Prestasi Siswa":"prestasi_siswa","Jumlah Tanggungan":"jumlah_tanggungan","Jarak Pusat Kota (KM)":"jarak_km"}

def load_rules(config_path="rules_config.json"):
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)

def bersihkan_teks(v):
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return "Tidak Diketahui"
    t = " ".join(str(v).split())
    t = re.sub("provensi", "Provinsi", t, flags=re.I)
    return t or "Tidak Diketahui"

def bersihkan_data(df):
    df = df.copy()
    df.columns = [" ".join(str(c).split()) for c in df.columns]
    for c in df.columns:
        if c == "Jarak Pusat Kota (KM)":
            df[c] = pd.to_numeric(df[c], errors="coerce")
        elif c == "Jumlah Tanggungan" or not pd.api.types.is_numeric_dtype(df[c]):
            s = df[c].map(bersihkan_teks)
            baku = s.groupby(s.str.lower()).agg(lambda x: x.mode().iloc[0])
            df[c] = s.str.lower().map(baku)
    return df

def bobot_khusus(cfg, k):
    g = cfg.get("pengali", {})
    bk = cfg["bobot_khusus"]
    if k == "desil":
        return [v*g.get("desil", 1) for v in bk["desil"].values()]
    return [bk[k]*g.get(k, 1)]

def rentang(cfg, k):
    """(min, maks) poin satu kriteria, dibaca langsung dari cfg."""
    if k in DIMENSI["C1"]:
        return 0, max(bobot_khusus(cfg, k))
    g = cfg.get("pengali", {}).get(k.split("_")[0], 1)
    nilai = [cfg["bobot_prioritas_umum"][p]*g for p in LEVEL[k]]
    return min(nilai), max(nilai)

def rentang_skor(cfg):
    semua = [rentang(cfg, k) for d in DIMENSI.values() for k in d]
    return sum(a for a, _ in semua), sum(b for _, b in semua)

def trap(x, a, b, c, d):
    x = np.asarray(x, dtype=float)
    naik = np.ones_like(x) if b == a else (x-a)/(b-a)
    turun = np.ones_like(x) if d == c else (d-x)/(d-c)
    return np.clip(np.minimum(naik, turun), 0, 1)

def trimf(x, a, b, c):
    return trap(x, a, b, b, c)

U = np.linspace(0, 1, 201)

def inferensi_mamdani(x, w):
    """81 aturan (rendah/sedang/tinggi ^ 4), AND=min, agregasi=max, defuzzifikasi Centroid."""
    mu = [[float(trap(v, 0, 0, .2, .45)), float(trimf(v, .25, .5, .75)), float(trap(v, .55, .8, 1, 1))] for v in x]
    agregat = np.zeros_like(U)
    for combo in itertools.product(range(3), repeat=4):
        kuat = min(mu[d][lv] for d, lv in enumerate(combo))
        if kuat > 0:
            z = sum(w[d]*lv/2 for d, lv in enumerate(combo)) / sum(w)
            agregat = np.maximum(agregat, np.minimum(kuat, trimf(U, z-.2, z, z+.2)))
    return float((U*agregat).sum()/agregat.sum()) if agregat.sum() else 0.0

def kategori(idx, fm):
    if idx >= fm["sangat_layak_min"]: return "SANGAT LAYAK"
    if idx >= fm["layak_min"]: return "LAYAK"
    if idx >= fm["dipertimbangkan_min"]: return "DIPERTIMBANGKAN"
    return "KURANG LAYAK"

def peringkat_adil(df):
    """Skor kembar mendapat peringkat sama; kandidat gugur = 0."""
    valid = ~df["Flag_Gugur"].astype(bool)
    kunci = df.loc[valid, "Indeks_Fuzzy"].astype(float).round(4)*1e7 + df.loc[valid, "Skor_Pakar"].astype(float)
    hasil = pd.Series(0, index=df.index)
    hasil.loc[valid] = kunci.rank(ascending=False, method="min").astype(int)
    return hasil

def evaluate_applicant(row, cfg):
    skor = 0
    gagal_mutlak = False
    alasan_gugur = []
    detail = {}

    bk = cfg["bobot_khusus"]
    bu = cfg["bobot_prioritas_umum"]

    row = {k: (v if k == "Jarak Pusat Kota (KM)" else bersihkan_teks(v)) for k, v in dict(row).items()}
    kali = lambda k: cfg.get("pengali", {}).get(k, 1)
    # 1. Aktif DTSEN (+100)
    t_dtsen = str(row.get("Aktif DTSEN", "")).lower().strip()
    if "aktif" in t_dtsen and "tidak" not in t_dtsen:
        skor += bk["aktif_dtsen"]
        detail["Aktif DTSEN"] = bk["aktif_dtsen"]
    else:
        detail["Aktif DTSEN"] = 0

    # 2. Desil DTSEN (1=150, 2=100, 3=70, 4=30, 5-10=Gugur Mutlak)
    match = re.search(r"\d+", str(row.get("Desil DTSEN", "")))
    if match:
        d = int(match.group())
        if str(d) in bk["desil"]:
            skor += bk["desil"][str(d)]
            detail["Desil DTSEN"] = bk["desil"][str(d)]
        elif d >= 5:
            gagal_mutlak = True
            alasan_gugur.append(f"Terdeteksi pada Desil {d} (Aturan: Desil 5-10 Tidak Memenuhi Syarat)")
            detail["Desil DTSEN"] = 0
    else:
        detail["Desil DTSEN"] = 0

    # 3. No. KIP (+100)
    t_kip = str(row.get("No. KIP", "")).strip()
    if t_kip not in ["-", "", "0", "nan", "None", "Tidak Diketahui", "Tidak Ada"]:
        skor += bk["no_kip"]
        detail["No. KIP"] = bk["no_kip"]
    else:
        detail["No. KIP"] = 0

    # 4. No. KKS (+100)
    t_kks = str(row.get("No. KKS", "")).strip()
    if t_kks not in ["-", "", "0", "nan", "None", "Tidak Diketahui", "Tidak Ada"]:
        skor += bk["no_kks"]
        detail["No. KKS"] = bk["no_kks"]
    else:
        detail["No. KKS"] = 0

    # 5. Pekerjaan Ayah & Ibu
    def kasta_pekerjaan(teks, is_ibu=False):
        t = str(teks).lower().strip()
        if any(k in t for k in ["belum", "tidak bekerja"]):
            return bu["P1"]
        if is_ibu and "ibu rumah tangga" in t:
            return bu["P1"]
        if any(k in t for k in ["buruh", "harian lepas", "pembantu"]):
            return bu["P2"]
        if any(k in t for k in [
            "tukang", "tabib", "paraji", "mekanik", "sopir", "pandai besi",
            "penata", "seniman", "ustadz", "mubaligh"
        ]):
            return bu["P3"]
        if any(k in t for k in [
            "perdagangan", "pedagang", "petani", "pekebun", "peternak",
            "nelayan", "perikanan", "industri", "konstruksi", "transportasi"
        ]):
            return bu["P4"]
        if any(k in t for k in [
            "guru", "perawat", "bidan", "karyawan", "swasta", "honorer",
            "tata usaha", "operator", "wartawan", "pensiunan"
        ]):
            return bu["P5"]
        return bu["P6"]

    p_ayah = kasta_pekerjaan(row.get("Pekerjaan Ayah", ""), False)
    p_ibu = kasta_pekerjaan(row.get("Pekerjaan Ibu", ""), True)
    p_ayah, p_ibu = p_ayah*kali('pekerjaan'), p_ibu*kali('pekerjaan')
    skor += (p_ayah + p_ibu)
    detail["Pekerjaan Ortu"] = p_ayah + p_ibu

    # 6. Tingkat Penghasilan Ayah & Ibu
    def kasta_penghasilan(teks):
        t = str(teks).lower().strip()
        if "tidak berpenghasilan" in t:
            return bu["P1"]
        elif "<" in t or "kurang" in t or ("1.000.000" in t and "–" not in t and "-" not in t):
            return bu["P2"]
        elif "1.000.000" in t and "2.500.000" in t:
            return bu["P3"]
        elif "2.500.001" in t:
            return bu["P4"]
        elif ">" in t or "4.000.000" in t:
            return bu["P5"]
        return bu["P5"]

    g_ayah = kasta_penghasilan(row.get("Penghasilan Ayah", ""))
    g_ibu = kasta_penghasilan(row.get("Penghasilan Ibu", ""))
    g_ayah, g_ibu = g_ayah*kali('penghasilan'), g_ibu*kali('penghasilan')
    skor += (g_ayah + g_ibu)
    detail["Penghasilan Ortu"] = g_ayah + g_ibu

    # 7. Kepemilikan Rumah
    t_rumah = str(row.get("Kepemilikan Rumah", "")).lower()
    if "bebas sewa" in t_rumah or "menumpang" in t_rumah: p_rumah = bu["P1"]
    elif "kontrak" in t_rumah or "sewa" in t_rumah: p_rumah = bu["P2"]
    elif "milik sendiri" in t_rumah: p_rumah = bu["P3"]
    else: p_rumah = bu["P4"]
    skor += p_rumah

    # 8. Sumber Listrik
    t_listrik = str(row.get("Sumber Listrik", "")).lower()
    if "tidak ada" in t_listrik: p_listrik = bu["P1"]
    elif "menumpang" in t_listrik: p_listrik = bu["P2"]
    elif "genset" in t_listrik or "mandiri" in t_listrik: p_listrik = bu["P3"]
    else: p_listrik = bu["P4"]
    skor += p_listrik

    # 9. Luas Tanah
    t_tanah = str(row.get("Luas Tanah", "")).lower()
    if "tidak memiliki" in t_tanah or "0 m2" in t_tanah: p_tanah = bu["P1"]
    elif "< 50" in t_tanah or "sempit" in t_tanah: p_tanah = bu["P2"]
    elif "50-100" in t_tanah or "sederhana" in t_tanah: p_tanah = bu["P3"]
    elif "101-200" in t_tanah or "menengah" in t_tanah: p_tanah = bu["P4"]
    else: p_tanah = bu["P5"]
    skor += p_tanah

    # 10. Luas / Sumber Bangunan
    col_b = "Luas Bangunan" if "Luas Bangunan" in row else "Sumber Bangunan"
    t_bangunan = str(row.get(col_b, "")).lower()
    if "< 21" in t_bangunan or "sangat sempit" in t_bangunan or "darurat" in t_bangunan: p_bangunan = bu["P1"]
    elif "21 - 36" in t_bangunan or "21-36" in t_bangunan or "kecil" in t_bangunan: p_bangunan = bu["P2"]
    elif "37-60" in t_bangunan or "sederhana" in t_bangunan: p_bangunan = bu["P3"]
    elif "61-100" in t_bangunan or "menengah" in t_bangunan: p_bangunan = bu["P4"]
    else: p_bangunan = bu["P5"]
    skor += p_bangunan

    # 11. Sumber Air
    t_air = str(row.get("Sumber Air", "")).lower()
    if any(w in t_air for w in ["mata air", "sungai", "danau", "waduk", "hujan"]): p_air = bu["P1"]
    elif "sumur gali" in t_air or "terlindung" in t_air: p_air = bu["P2"]
    elif "bor" in t_air or "pompa" in t_air or "isi ulang" in t_air: p_air = bu["P3"]
    else: p_air = bu["P4"]
    skor += p_air

    # 12. MCK
    t_mck = str(row.get("MCK", "")).lower()
    if "berbagi" in t_mck: p_mck = bu["P1"]
    elif "diluar" in t_mck: p_mck = bu["P2"]
    else: p_mck = bu["P3"]
    skor += p_mck

    detail["Rumah & Sanitasi"] = p_rumah + p_listrik + p_tanah + p_bangunan + p_air + p_mck

    # 13. Prestasi Siswa
    t_prestasi = str(row.get("Prestasi Siswa", "")).lower()
    if "nasional" in t_prestasi: p_prestasi = bu["P1"]
    elif "provinsi" in t_prestasi or "provensi" in t_prestasi: p_prestasi = bu["P2"]
    elif "kabupaten" in t_prestasi or "kota" in t_prestasi: p_prestasi = bu["P3"]
    elif "sekolah" in t_prestasi: p_prestasi = bu["P4"]
    else: p_prestasi = bu["P5"]
    skor += p_prestasi

    # 14. Jumlah Tanggungan
    t_tanggungan = str(row.get("Jumlah Tanggungan", "")).lower().strip()
    if ">6" in t_tanggungan or "6" in t_tanggungan: p_tanggungan = bu["P1"]
    elif "5" in t_tanggungan: p_tanggungan = bu["P2"]
    elif "4" in t_tanggungan: p_tanggungan = bu["P3"]
    elif "3" in t_tanggungan: p_tanggungan = bu["P4"]
    elif "2" in t_tanggungan: p_tanggungan = bu["P5"]
    else: p_tanggungan = bu["P6"]
    skor += p_tanggungan

    detail["Prestasi & Tanggungan"] = p_prestasi + p_tanggungan

    # 15. Jarak Pusat Kota (KM)
    km = pd.to_numeric(row.get("Jarak Pusat Kota (KM)"), errors="coerce")
    if pd.isna(km): p_jarak = bu["P5"]
    elif km > 30: p_jarak = bu["P1"]
    elif km > 20: p_jarak = bu["P2"]
    elif km > 10: p_jarak = bu["P3"]
    elif km >= 5: p_jarak = bu["P4"]
    else: p_jarak = bu["P5"]

    g_u = lambda k: kali(k)
    poin = {"aktif_dtsen": detail["Aktif DTSEN"]*g_u("aktif_dtsen"), "desil": detail.get("Desil DTSEN", 0)*g_u("desil"),
        "no_kip": detail["No. KIP"]*g_u("no_kip"), "no_kks": detail["No. KKS"]*g_u("no_kks"),
        "pekerjaan_ayah": p_ayah, "pekerjaan_ibu": p_ibu, "penghasilan_ayah": g_ayah, "penghasilan_ibu": g_ibu}
    for k, v in zip(["rumah","listrik","tanah","bangunan","air","mck","prestasi","tanggungan","jarak"],
                    [p_rumah,p_listrik,p_tanah,p_bangunan,p_air,p_mck,p_prestasi,p_tanggungan,p_jarak]):
        poin[k] = v*kali(k)
    skor = sum(poin.values())

    x, w, rinci = [], [], {}
    for d, anggota in DIMENSI.items():
        s = sum(poin[k] for k in anggota)
        lo = sum(rentang(cfg, k)[0] for k in anggota)
        hi = sum(rentang(cfg, k)[1] for k in anggota)
        x.append(float(np.clip((s-lo)/(hi-lo), 0, 1)) if hi > lo else 0.0)
        # pengaruh dimensi naik/turun mengikuti perubahan bobot terhadap acuan
        w.append(cfg["bobot_dimensi"][d]*hi/cfg["acuan_maks_dimensi"][d])
        rinci[NAMA_DIM[d]] = round(s, 2)

    indeks = 0.0 if gagal_mutlak else inferensi_mamdani(x, w)
    return {"Skor_Pakar": round(float(skor), 2), "Indeks_Fuzzy": round(indeks, 4),
        "Kategori_Keputusan": "GUGUR ADMINISTRATIF" if gagal_mutlak else kategori(indeks, cfg["fuzzy_membership"]),
        "Flag_Gugur": gagal_mutlak,
        "Keterangan": "; ".join(alasan_gugur) if alasan_gugur else "Memenuhi Syarat Administratif",
        "Detail_Poin": rinci, "Poin_Kriteria": poin}

def siapkan_db(conn):
    kolom = [c[1] for c in conn.execute("PRAGMA table_info(calon_pendaftar)")]
    if "jarak_km" not in kolom:
        conn.execute("ALTER TABLE calon_pendaftar ADD COLUMN jarak_km REAL")
    conn.commit()

def batch_reevaluate(conn, cfg):
    waktu = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    df = pd.read_sql_query("SELECT * FROM calon_pendaftar WHERE aktif_dtsen IS NOT NULL", conn)
    for _, r in df.iterrows():
        res = evaluate_applicant({k: r[v] for k, v in KOLOM_DB.items()}, cfg)
        conn.execute("""INSERT OR REPLACE INTO hasil_evaluasi_fdss (no_pendaftaran, skor_pakar, indeks_fuzzy,
            kategori_keputusan, flag_gugur, keterangan, rincian_json, evaluated_at) VALUES (?,?,?,?,?,?,?,?)""",
            (r["no_pendaftaran"], res["Skor_Pakar"], res["Indeks_Fuzzy"], res["Kategori_Keputusan"],
             int(res["Flag_Gugur"]), res["Keterangan"], json.dumps(res["Detail_Poin"]), waktu))
        for t in ("calon_penerima", "penetapan_final"):
            if res["Flag_Gugur"]:
                conn.execute(f"DELETE FROM {t} WHERE no_pendaftaran=?", (r["no_pendaftaran"],))
            else:
                conn.execute(f"UPDATE {t} SET indeks_fuzzy=? WHERE no_pendaftaran=?", (res["Indeks_Fuzzy"], r["no_pendaftaran"]))
    conn.commit()
    return len(df)
