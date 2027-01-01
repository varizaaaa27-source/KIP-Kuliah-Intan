import hashlib
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from fdss_engine import (
    evaluate_dataframe,
    load_rules,
    saw_ranking,
    sensitivity_analysis,
)

BASE = Path(__file__).parent
DB = BASE / "data_kip_persisten.db"
DATA = BASE / "data" / "pendaftar_penelitian.csv"
RULES = BASE / "rules_config.json"
BACKUP = BASE / "05_SISTEM_UPDATE_AMAN" / "backup_otomatis"

st.set_page_config(
    page_title="SPK FDSS KIP Kuliah | UNIVED",
    page_icon="🎓",
    layout="wide",
)

st.markdown(
    """<style>
:root { --navy: #102b52; --blue: #1d4ed8; --gold: #e8b44c; }
.block-container { padding-top: 1.5rem; max-width: 1450px; }
.hero {
    padding: 28px;
    border-radius: 18px;
    background: linear-gradient(120deg, #102b52, #1d4ed8);
    color: white;
    margin-bottom: 18px;
}
.hero h1 { color: white; margin: 0; }
.hero p { color: #e5efff; margin: 6px 0 0; }
div[data-testid="stMetric"] {
    background: #f5f8ff;
    padding: 14px;
    border-radius: 12px;
    border: 1px solid #e4ebf7;
    color: #102b52;
}
div[data-testid="stMetric"] label,
div[data-testid="stMetric"] [data-testid="stMetricValue"] {
    color: #102b52 !important;
}
section[data-testid="stSidebar"] { background: #f4f7fc; }
/* Khusus empat kartu statistik Portal Publik; bagian lain tidak disentuh. */
.kip-stat-card {
    background: #f5f8ff;
    border: 1px solid #e4ebf7;
    border-top: 4px solid var(--card-accent, #1d4ed8);
    border-radius: 14px;
    padding: 15px 12px 13px;
    min-height: 174px;
    text-align: center;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    box-shadow: 0 3px 10px rgba(16, 43, 82, 0.05);
}
.kip-stat-card.compact {
    min-height: 150px;
    padding: 11px 10px;
}
.kip-stat-icon { font-size: 31px; line-height: 1.1; margin-bottom: 8px; }
.kip-stat-card.compact .kip-stat-icon { font-size: 25px; margin-bottom: 6px; }
.kip-stat-label {
    color: #536174; font-size: 12px; line-height: 1.35; font-weight: 750;
    letter-spacing: 0.7px; min-height: 33px; display: flex;
    align-items: center; justify-content: center;
}
.kip-stat-value {
    color: var(--card-number, #102b52); font-size: 35px; line-height: 1.05;
    font-weight: 850; margin-top: 5px;
}
.kip-stat-card.compact .kip-stat-value { font-size: 30px; margin-top: 3px; }
@media (max-width: 700px) {
    .kip-stat-card, .kip-stat-card.compact { min-height: 140px; padding: 10px 7px; }
    .kip-stat-label { font-size: 10px; }
    .kip-stat-value { font-size: 28px; }
}
</style>""",
    unsafe_allow_html=True,
)

st.markdown(
    '<div class="hero"><h1>🎓 SPK KIP KULIAH</h1>'
    "<p>Universitas Lembah Dempo · Fuzzy Decision Support System · Your Decision, Backed by Data</p></div>",
    unsafe_allow_html=True,
)

PRODI_LIST = [
    "Informatika",
    "Sistem Informasi",
    "Manajemen",
    "Akuntansi",
    "Bisnis Digital",
]

COLUMN_RENAME = {
    "no_pendaftaran": "No_Pendaftaran",
    "aktif_dtsen": "Aktif DTSEN",
    "desil_dtsen": "Desil DTSEN",
    "no_kip": "No. KIP",
    "no_kks": "No. KKS",
    "pekerjaan_ayah": "Pekerjaan Ayah",
    "pekerjaan_ibu": "Pekerjaan Ibu",
    "penghasilan_ayah": "Penghasilan Ayah",
    "penghasilan_ibu": "Penghasilan Ibu",
    "kepemilikan_rumah": "Kepemilikan Rumah",
    "sumber_listrik": "Sumber Listrik",
    "luas_tanah": "Luas Tanah",
    "luas_bangunan": "Luas Bangunan",
    "sumber_air": "Sumber Air",
    "mck": "MCK",
    "prestasi_siswa": "Prestasi Siswa",
    "jumlah_tanggungan": "Jumlah Tanggungan",
    "jarak_pusat_kota": "Jarak Pusat Kota (KM)",
    "nama_siswa": "Nama Siswa",
    "prodi": "Pilihan Prodi 1",
}


def connect():
    c = sqlite3.connect(DB, timeout=30, check_same_thread=False)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    return c


def pwd(s: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", s.encode(), b"unived-kip-2026", 120000).hex()


def get_frame(c):
    return pd.read_sql_query("SELECT * FROM calon_pendaftar", c)


def reevaluate(c=None, cfg=None):
    own = c is None
    if own:
        c = connect()
    try:
        cfg = cfg or load_rules(RULES)
        df = get_frame(c)
        if df.empty:
            return pd.DataFrame()
        ev, _ = evaluate_dataframe(df.rename(columns=COLUMN_RENAME), cfg)
        now = datetime.now().isoformat(timespec="seconds")
        for _, r in ev.iterrows():
            c.execute(
                """INSERT INTO hasil_evaluasi_fdss VALUES(?,?,?,?,?,?,?,?)
                   ON CONFLICT(no_pendaftaran) DO UPDATE SET
                   skor_pakar=excluded.skor_pakar,
                   indeks_fuzzy=excluded.indeks_fuzzy,
                   kategori_keputusan=excluded.kategori_keputusan,
                   flag_gugur=excluded.flag_gugur,
                   keterangan=excluded.keterangan,
                   rincian_json=excluded.rincian_json,
                   evaluated_at=excluded.evaluated_at""",
                (
                    r["No_Pendaftaran"],
                    float(r["Skor_Pakar"]),
                    float(r["Indeks_Fuzzy"]),
                    str(r["Kategori_FDSS"]),
                    int(r["Flag_Gugur"]),
                    str(r["Keterangan_Pakar"]),
                    str(r["Rincian_JSON"]),
                    now,
                ),
            )
        c.execute(
            "INSERT INTO audit_trail(aktor,aksi,detail,waktu) VALUES(?,?,?,?)",
            (
                st.session_state.get("username", "system"),
                "BATCH_RE_EVALUATION",
                f"{len(ev)} pendaftar dievaluasi",
                now,
            ),
        )
        if own:
            c.commit()
        return ev
    finally:
        if own:
            c.close()


def init_db():
    with connect() as c:
        c.executescript(
            """CREATE TABLE IF NOT EXISTS users(
                username TEXT PRIMARY KEY,
                password_hash TEXT,
                full_name TEXT,
                role TEXT,
                no_pendaftaran TEXT
            );
            CREATE TABLE IF NOT EXISTS calon_pendaftar(
                no_pendaftaran TEXT PRIMARY KEY,
                nik TEXT,
                nama_siswa TEXT,
                asal_sekolah TEXT,
                prodi TEXT,
                aktif_dtsen TEXT DEFAULT 'Tidak Aktif',
                desil_dtsen TEXT DEFAULT 'Desil 4',
                no_kip TEXT DEFAULT '-',
                no_kks TEXT DEFAULT '-',
                pekerjaan_ayah TEXT DEFAULT 'Tidak Diketahui',
                pekerjaan_ibu TEXT DEFAULT 'Tidak Diketahui',
                penghasilan_ayah TEXT DEFAULT 'Tidak Diketahui',
                penghasilan_ibu TEXT DEFAULT 'Tidak Diketahui',
                kepemilikan_rumah TEXT DEFAULT 'Tidak Diketahui',
                sumber_listrik TEXT DEFAULT 'Tidak Diketahui',
                luas_tanah TEXT DEFAULT 'Tidak Diketahui',
                luas_bangunan TEXT DEFAULT 'Tidak Diketahui',
                sumber_air TEXT DEFAULT 'Tidak Diketahui',
                mck TEXT DEFAULT 'Tidak Diketahui',
                prestasi_siswa TEXT DEFAULT 'Tidak Ada Prestasi',
                jumlah_tanggungan TEXT DEFAULT '1',
                jarak_pusat_kota REAL DEFAULT 1.0,
                status_verifikasi TEXT DEFAULT 'Menunggu Verifikasi',
                catatan_operator TEXT DEFAULT '',
                updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS hasil_evaluasi_fdss(
                no_pendaftaran TEXT PRIMARY KEY,
                skor_pakar REAL,
                indeks_fuzzy REAL,
                kategori_keputusan TEXT,
                flag_gugur INTEGER,
                keterangan TEXT,
                rincian_json TEXT,
                evaluated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS calon_penerima(
                no_pendaftaran TEXT PRIMARY KEY,
                nama_siswa TEXT,
                prodi TEXT,
                indeks_fuzzy REAL,
                peringkat INTEGER,
                diverifikasi_oleh TEXT,
                tanggal_nominasi TEXT,
                status_rekomendasi TEXT
            );
            CREATE TABLE IF NOT EXISTS penetapan_final(
                no_pendaftaran TEXT PRIMARY KEY,
                nomor_sk TEXT,
                nama_siswa TEXT,
                asal_sekolah TEXT,
                prodi TEXT,
                indeks_fuzzy REAL,
                status_penetapan TEXT,
                ditetapkan_oleh TEXT,
                tanggal_penetapan TEXT
            );
            CREATE TABLE IF NOT EXISTS audit_trail(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                aktor TEXT,
                aksi TEXT,
                detail TEXT,
                waktu TEXT
            );"""
        )
        for u, p, n, r in [
            ("admin", "adminunived2026", "Administrator Utama", "admin"),
            ("operator", "unived2026", "Operator Kemahasiswaan", "operator"),
        ]:
            c.execute(
                "INSERT OR IGNORE INTO users VALUES(?,?,?,?,NULL)",
                (u, pwd(p), n, r),
            )
        count = c.execute("SELECT COUNT(*) FROM calon_pendaftar").fetchone()[0]
        if count == 0 and DATA.exists():
            df = pd.read_csv(DATA).fillna("Tidak Diketahui")
            mapping = {
                "Aktif DTSEN": "aktif_dtsen",
                "Desil DTSEN": "desil_dtsen",
                "No. KIP": "no_kip",
                "No. KKS": "no_kks",
                "Pekerjaan Ayah": "pekerjaan_ayah",
                "Pekerjaan Ibu": "pekerjaan_ibu",
                "Penghasilan Ayah": "penghasilan_ayah",
                "Penghasilan Ibu": "penghasilan_ibu",
                "Kepemilikan Rumah": "kepemilikan_rumah",
                "Sumber Listrik": "sumber_listrik",
                "Luas Tanah": "luas_tanah",
                "Luas Bangunan": "luas_bangunan",
                "Sumber Air": "sumber_air",
                "MCK": "mck",
                "Prestasi Siswa": "prestasi_siswa",
                "Jumlah Tanggungan": "jumlah_tanggungan",
                "Jarak Pusat Kota (KM)": "jarak_pusat_kota",
            }
            for _, x in df.iterrows():
                no = str(x["No_Pendaftaran"])
                vals = [
                    no,
                    str(x.get("NIK", "")),
                    str(x.get("Nama Siswa", "")),
                    str(x.get("Asal Sekolah", "")),
                    str(x.get("Pilihan Prodi 1", "")),
                ]
                fields = ["no_pendaftaran", "nik", "nama_siswa", "asal_sekolah", "prodi"]
                for src, dst in mapping.items():
                    fields.append(dst)
                    vals.append(x.get(src, "Tidak Diketahui"))
                fields += ["status_verifikasi", "updated_at"]
                vals += [
                    "Menunggu Verifikasi",
                    datetime.now().isoformat(timespec="seconds"),
                ]
                c.execute(
                    f"INSERT OR IGNORE INTO calon_pendaftar({','.join(fields)}) VALUES({','.join(['?'] * len(vals))})",
                    vals,
                )
                c.execute(
                    "INSERT OR IGNORE INTO users VALUES(?,?,?,?,?)",
                    (no, pwd("123456"), str(x.get("Nama Siswa", "Pendaftar")), "pendaftar", no),
                )
            reevaluate(c)


def load_joined():
    with connect() as c:
        return pd.read_sql_query(
            """SELECT p.*, e.skor_pakar, e.indeks_fuzzy, e.kategori_keputusan,
                      e.flag_gugur, e.evaluated_at
               FROM calon_pendaftar p
               LEFT JOIN hasil_evaluasi_fdss e USING(no_pendaftaran)""",
            c,
        )


def load_source_for_analysis():
    if DATA.exists():
        return pd.read_csv(DATA)
    with connect() as c:
        df = get_frame(c)
    return df.rename(columns=COLUMN_RENAME)


def log_action(action: str, detail: str):
    with connect() as c:
        c.execute(
            "INSERT INTO audit_trail(aktor,aksi,detail,waktu) VALUES(?,?,?,?)",
            (
                st.session_state.get("username", "system"),
                action,
                detail,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )


init_db()

with st.sidebar:
    st.markdown("### Navigasi Sistem")
    pages = [
        "Portal Publik",
        "Login / Registrasi",
        "Portal Calon Pendaftar",
        "Portal Operator",
        "Administrator",
    ]
    page = st.radio("Pilih portal", pages, label_visibility="collapsed")
    st.divider()
    st.caption("UAS Capstone · MPP215205")
    if st.session_state.get("logged_in"):
        st.success(f"Masuk: {st.session_state['full_name']} ({st.session_state['role']})")
        if st.button("Keluar"):
            st.session_state.clear()
            st.rerun()

df_all = load_joined()

if page == "Portal Publik":
    st.subheader("Transparansi Seleksi & Informasi Hasil")
    total = len(df_all)
    eligible = int((df_all["flag_gugur"].fillna(1) == 0).sum()) if total else 0
    with connect() as c:
        sk_count = c.execute("SELECT COUNT(*) FROM penetapan_final").fetchone()[0]
    a, b, c1, d = st.columns(4)
    stat_cards = [
        (a, "compact", "#367fb5", "#102b52", "👥", "TOTAL PENDAFTAR<br>MASUK", total),
        (b, "compact", "#4c9874", "#2563a6", "✓", "BERKAS<br>TERVERIFIKASI", eligible),
        (c1, "", "#c18a24", "#25834d", "🏅", "PENERIMA DITETAPKAN<br>SK", sk_count),
        (d, "", "#397d78", "#a46a3b", "🎓", "PROGRAM STUDI<br>TERLIBAT", df_all["prodi"].dropna().nunique() if total else 0),
    ]
    for col, size_class, accent, number_color, icon, label, value in stat_cards:
        with col:
            st.markdown(
                f'''<div class="kip-stat-card {size_class}" style="--card-accent:{accent};--card-number:{number_color};">
                    <div class="kip-stat-icon">{icon}</div>
                    <div class="kip-stat-label">{label}</div>
                    <div class="kip-stat-value">{value}</div>
                </div>''',
                unsafe_allow_html=True,
            )

    if total:
        left, right = st.columns(2)
        with left:
            chart_df = df_all.copy()
            chart_df["kategori_keputusan"] = chart_df["kategori_keputusan"].fillna("BELUM DIEVALUASI")
            st.plotly_chart(
                px.histogram(
                    chart_df,
                    x="kategori_keputusan",
                    color="kategori_keputusan",
                    title="Distribusi Keputusan FDSS",
                ),
                use_container_width=True,
            )
        with right:
            pie_df = df_all.copy()
            pie_df["prodi"] = pie_df["prodi"].fillna("Belum Dipilih")
            st.plotly_chart(
                px.pie(
                    pie_df,
                    names="prodi",
                    hole=0.45,
                    title="Sebaran Pendaftar per Program Studi",
                ),
                use_container_width=True,
            )

        st.markdown("#### Pencarian Status Pendaftaran")
        no = st.text_input(
            "Nomor pendaftaran",
            placeholder="Contoh: KIP2026-0001",
            key="public_no",
        )
        if st.button("Periksa Status"):
            row = df_all[
                df_all["no_pendaftaran"].fillna("").str.upper() == no.strip().upper()
            ]
            if row.empty:
                st.error("Nomor pendaftaran tidak ditemukan.")
            else:
                r = row.iloc[0]
                idx_str = f"{float(r.indeks_fuzzy):.4f}" if pd.notna(r.indeks_fuzzy) else "Belum dihitung"
                kat_str = r.kategori_keputusan if pd.notna(r.kategori_keputusan) else "BELUM DIEVALUASI"
                st.info(
                    f"Status: **{kat_str}** · Indeks FDSS: **{idx_str}** · Verifikasi: **{r.status_verifikasi}**"
                )
                st.caption("NIK tidak ditampilkan pada portal publik untuk menjaga privasi.")
    else:
        st.info("Belum ada data pendaftar.")

elif page == "Login / Registrasi":
    left, right = st.columns(2)
    with left:
        st.subheader("Masuk ke Sistem")
        with st.form("login"):
            u = st.text_input("Username / Nomor Pendaftaran")
            p = st.text_input("Password", type="password")
            ok = st.form_submit_button("Masuk", use_container_width=True)
        if ok:
            with connect() as c:
                r = c.execute(
                    "SELECT username,full_name,role,no_pendaftaran FROM users WHERE username=? AND password_hash=?",
                    (u.strip(), pwd(p)),
                ).fetchone()
            if r:
                st.session_state.update(
                    logged_in=True,
                    username=r[0],
                    full_name=r[1],
                    role=r[2],
                    no_pendaftaran=r[3],
                )
                st.success("Login berhasil. Buka portal sesuai peran.")
                st.rerun()
            else:
                st.error("Username atau password salah.")

    with right:
        st.subheader("Registrasi Calon Pendaftar")
        with st.form("register"):
            nama = st.text_input("Nama lengkap")
            nik = st.text_input("NIK (disimpan privat)")
            password = st.text_input("Password baru", type="password")
            submit = st.form_submit_button("Daftar")
        if submit:
            if not nama.strip() or len(password) < 6:
                st.error("Nama wajib diisi dan password minimal 6 karakter.")
            else:
                max_num = pd.to_numeric(
                    df_all["no_pendaftaran"].fillna("").str.extract(r"(\d+)$")[0],
                    errors="coerce",
                ).max()
                no = f"KIP2026-{int(0 if pd.isna(max_num) else max_num) + 1:04d}"
                now = datetime.now().isoformat(timespec="seconds")
                with connect() as c:
                    c.execute(
                        "INSERT INTO calon_pendaftar(no_pendaftaran,nik,nama_siswa,updated_at) VALUES(?,?,?,?)",
                        (no, nik.strip(), nama.strip(), now),
                    )
                    c.execute(
                        "INSERT INTO users VALUES(?,?,?,?,?)",
                        (no, pwd(password), nama.strip(), "pendaftar", no),
                    )
                    reevaluate(c)
                    c.commit()
                st.success(f"Registrasi berhasil. Nomor pendaftaran Anda: {no}")

elif page == "Portal Calon Pendaftar":
    if not st.session_state.get("logged_in") or st.session_state.get("role") != "pendaftar":
        st.warning("Silakan login menggunakan akun calon pendaftar.")
        st.stop()
    no = st.session_state["no_pendaftaran"]
    row = df_all[df_all["no_pendaftaran"] == no]
    if row.empty:
        st.error("Data akun tidak ditemukan.")
        st.stop()
    r = row.iloc[0]
    st.subheader(f"Formulir & Hasil Seleksi · {no}")
    with st.form("profile"):
        nama = st.text_input("Nama lengkap", r.nama_siswa or "")
        sekolah = st.text_input("Asal sekolah", r.asal_sekolah or "")
        prodi_idx = PRODI_LIST.index(r.prodi) if r.prodi in PRODI_LIST else 0
        prodi = st.selectbox("Program studi", PRODI_LIST, index=prodi_idx)
        d1, d2 = st.columns(2)
        desil_digits = "".join(filter(str.isdigit, str(r.desil_dtsen or "")))
        desil_idx = max(0, min(9, int(desil_digits or "1") - 1))
        desil = d1.selectbox("Desil DTSEN", [f"Desil {i}" for i in range(1, 11)], index=desil_idx)
        aktif = d2.selectbox("Status DTSEN", ["Aktif", "Tidak Aktif"], index=0 if r.aktif_dtsen == "Aktif" else 1)
        kip = st.text_input("Nomor KIP", r.no_kip or "")
        kks = st.text_input("Nomor KKS", r.no_kks or "")
        joba = st.text_input("Pekerjaan Ayah", r.pekerjaan_ayah or "")
        jobi = st.text_input("Pekerjaan Ibu", r.pekerjaan_ibu or "")
        inc_a = st.text_input("Penghasilan Ayah", r.penghasilan_ayah or "")
        inc_i = st.text_input("Penghasilan Ibu", r.penghasilan_ibu or "")
        house = st.text_input("Kepemilikan Rumah", r.kepemilikan_rumah or "")
        electric = st.text_input("Sumber Listrik", r.sumber_listrik or "")
        land = st.text_input("Luas Tanah", r.luas_tanah or "")
        building = st.text_input("Luas Bangunan", r.luas_bangunan or "")
        water = st.text_input("Sumber Air", r.sumber_air or "")
        mck = st.text_input("MCK", r.mck or "")
        prest = st.text_input("Prestasi Siswa", r.prestasi_siswa or "")
        tang = st.text_input("Jumlah Tanggungan", r.jumlah_tanggungan or "")
        jarak_val = float(r.jarak_pusat_kota) if pd.notna(r.jarak_pusat_kota) else 1.0
        jarak = st.number_input("Jarak Pusat Kota (KM)", 1.0, 60.0, max(1.0, min(60.0, jarak_val)))
        proof = st.file_uploader("Unggah dokumen pendukung (PDF/JPG/PNG)", type=["pdf", "jpg", "jpeg", "png"])
        save = st.form_submit_button("Simpan & Hitung Ulang")

    if save:
        vals = [
            nama, sekolah, prodi, aktif, desil, kip, kks, joba, jobi,
            inc_a, inc_i, house, electric, land, building, water, mck,
            prest, tang, jarak, datetime.now().isoformat(timespec="seconds"),
        ]
        cols = (
            "nama_siswa=?,asal_sekolah=?,prodi=?,aktif_dtsen=?,desil_dtsen=?,"
            "no_kip=?,no_kks=?,pekerjaan_ayah=?,pekerjaan_ibu=?,penghasilan_ayah=?,"
            "penghasilan_ibu=?,kepemilikan_rumah=?,sumber_listrik=?,luas_tanah=?,"
            "luas_bangunan=?,sumber_air=?,mck=?,prestasi_siswa=?,jumlah_tanggungan=?,"
            "jarak_pusat_kota=?,updated_at=?"
        )
        with connect() as c:
            c.execute(f"UPDATE calon_pendaftar SET {cols} WHERE no_pendaftaran=?", vals + [no])
            reevaluate(c)
            c.commit()
        if proof is not None:
            folder = BASE / "uploads"
            folder.mkdir(exist_ok=True)
            (folder / f"{no}_{Path(proof.name).name}").write_bytes(proof.getbuffer())
        st.success("Profil tersimpan dan FDSS dihitung ulang.")
        st.rerun()

    idx_str = f"{float(r.indeks_fuzzy):.4f}" if pd.notna(r.indeks_fuzzy) else "Belum dihitung"
    kat_str = r.kategori_keputusan if pd.notna(r.kategori_keputusan) else "BELUM DIEVALUASI"
    st.metric("Indeks FDSS", idx_str)
    st.info(f"Keputusan: **{kat_str}** · Status berkas: **{r.status_verifikasi}**")

elif page == "Portal Operator":
    if not st.session_state.get("logged_in") or st.session_state.get("role") not in ["operator", "admin"]:
        st.warning("Login sebagai Operator atau Admin diperlukan.")
        st.stop()
    st.subheader("Panel Operator Kemahasiswaan")
    tab1, tab2, tab3, tab4 = st.tabs(
        ["Verifikasi Berkas", "What-If Analysis", "Ekspor Nominasi", "Sensitivitas & SAW"]
    )
    with tab1:
        pending = df_all[df_all["status_verifikasi"] != "Terverifikasi"]
        st.dataframe(
            pending[["no_pendaftaran", "nama_siswa", "prodi", "desil_dtsen", "status_verifikasi"]],
            use_container_width=True,
            hide_index=True,
        )
        no = st.selectbox("Pilih nomor pendaftaran", df_all["no_pendaftaran"].tolist() if len(df_all) else [])
        note = st.text_input("Catatan verifikasi")
        col1, col2 = st.columns(2)
        if col1.button("Tandai Terverifikasi") and no:
            with connect() as c:
                c.execute(
                    "UPDATE calon_pendaftar SET status_verifikasi='Terverifikasi',catatan_operator=?,updated_at=? WHERE no_pendaftaran=?",
                    (note, datetime.now().isoformat(timespec="seconds"), no),
                )
            log_action("VERIFIKASI", no)
            st.success("Berkas terverifikasi.")
            st.rerun()
        if col2.button("Minta Perbaikan") and no:
            with connect() as c:
                c.execute(
                    "UPDATE calon_pendaftar SET status_verifikasi='Perlu Perbaikan',catatan_operator=? WHERE no_pendaftaran=?",
                    (note, no),
                )
            log_action("PERBAIKAN", no)
            st.warning("Status diperbarui.")
            st.rerun()

    with tab2:
        threshold = st.slider("Ambang batas indeks fuzzy", 0.0, 1.0, 0.55, 0.01)
        quota = st.number_input("Simulasi kuota", 1, 500, 15)
        eligible = df_all[
            (df_all["flag_gugur"].fillna(1) == 0)
            & (df_all["indeks_fuzzy"].fillna(0.0) >= threshold)
        ].sort_values("indeks_fuzzy", ascending=False)
        st.metric("Kandidat memenuhi ambang", len(eligible))
        st.metric("Kandidat sesuai kuota", min(len(eligible), int(quota)))
        st.dataframe(
            eligible[["no_pendaftaran", "nama_siswa", "indeks_fuzzy", "kategori_keputusan"]].head(int(quota)),
            use_container_width=True,
            hide_index=True,
        )

    with tab3:
        quota = st.number_input("Jumlah nominasi", 1, 500, 15, key="nomquota")
        nominees = (
            df_all[df_all["flag_gugur"].fillna(1) == 0]
            .sort_values(["indeks_fuzzy", "skor_pakar"], ascending=False)
            .head(int(quota))
        )
        st.dataframe(
            nominees[["no_pendaftaran", "nama_siswa", "prodi", "indeks_fuzzy"]],
            use_container_width=True,
            hide_index=True,
        )
        st.download_button(
            "Unduh Nominasi CSV",
            nominees[["no_pendaftaran", "nama_siswa", "prodi", "indeks_fuzzy"]].to_csv(index=False).encode("utf-8-sig"),
            "nominasi_calon_penerima.csv",
            "text/csv",
        )
        if st.button("Simpan Nominasi ke Database"):
            now = datetime.now().isoformat(timespec="seconds")
            with connect() as c:
                for i, rr in enumerate(nominees.itertuples(), 1):
                    c.execute(
                        "INSERT OR REPLACE INTO calon_penerima VALUES(?,?,?,?,?,?,?,?)",
                        (rr.no_pendaftaran, rr.nama_siswa, rr.prodi, float(rr.indeks_fuzzy), i, st.session_state.username, now, "Direkomendasikan"),
                    )
            log_action("SIMPAN_NOMINASI", f"{len(nominees)} kandidat")
            st.success("Nominasi tersimpan.")

    with tab4:
        st.markdown("#### Tiga skenario sensitivitas dan korelasi Spearman")
        source = load_source_for_analysis()
        if st.button("Jalankan Analisis Sensitivitas"):
            scenarios, corr = sensitivity_analysis(source, load_rules(RULES))
            st.dataframe(
                pd.DataFrame({"Skenario": list(corr.keys()), "Spearman ρ": [round(v, 4) for v in corr.values()]}),
                use_container_width=True,
                hide_index=True,
            )
            for label, table in scenarios.items():
                with st.expander(label):
                    st.dataframe(table.head(10), use_container_width=True, hide_index=True)

        st.markdown("#### Komparasi FDSS vs SAW")
        if not source.empty:
            cfg_now = load_rules(RULES)
            fdss, _ = evaluate_dataframe(source.copy(), cfg_now)
            saw = saw_ranking(source.copy(), cfg_now)
            fdss_valid = fdss[~fdss["Flag_Gugur"]][["No_Pendaftaran", "Nama Siswa", "Indeks_Fuzzy", "Peringkat"]]
            comparison = fdss_valid.merge(saw[["No_Pendaftaran", "SAW_Rank"]], on="No_Pendaftaran", how="inner").sort_values("Peringkat")
            st.dataframe(comparison.head(10), use_container_width=True, hide_index=True)
            st.download_button(
                "Unduh Komparasi CSV",
                comparison.to_csv(index=False).encode("utf-8-sig"),
                "komparasi_fdss_saw.csv",
                "text/csv",
            )
        else:
            st.info("Belum ada data untuk dibandingkan.")

elif page == "Administrator":
    if not st.session_state.get("logged_in") or st.session_state.get("role") != "admin":
        st.warning("Login sebagai Administrator diperlukan.")
        st.stop()
    st.subheader("Administrator Utama")
    tab1, tab2, tab3, tab4 = st.tabs(
        ["Konfigurasi Bobot", "Batch Re-Evaluation", "Penetapan SK", "Audit Trail"]
    )
    with tab1:
        cfg = load_rules(RULES)
        st.json(cfg["bobot_kriteria"])
        vals = {
            k: st.slider(k.replace("_", " ").title(), 0.1, 3.0, float(v), 0.05)
            for k, v in cfg["bobot_kriteria"].items()
        }
        if st.button("Simpan Perubahan Bobot"):
            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.copy2(RULES, BACKUP / f"rules_config_{datetime.now():%Y%m%d_%H%M%S}.json")
            cfg["bobot_kriteria"] = vals
            cfg["last_updated"] = datetime.now().isoformat(timespec="seconds")
            RULES.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
            log_action("UBAH_RULES", "Bobot kriteria diperbarui")
            st.success("Aturan tersimpan dan backup dibuat.")

    with tab2:
        st.write("Jalankan evaluasi ulang seluruh data menggunakan rules_config.json terbaru.")
        if st.button("Jalankan Batch Re-Evaluation"):
            ev = reevaluate()
            st.success(f"{len(ev)} data berhasil dievaluasi ulang.")

    with tab3:
        with connect() as c:
            noms = pd.read_sql_query("SELECT * FROM calon_penerima ORDER BY peringkat", c)
        st.dataframe(noms, use_container_width=True, hide_index=True)
        skno = st.text_input("Nomor SK", "SK/042/UNIVED-KIP/2026")
        skquota = st.number_input("Kuota penetapan SK", 1, 500, 15)
        if st.button("Terbitkan SK untuk Kuota Terpilih"):
            chosen = (
                df_all[df_all["flag_gugur"].fillna(1) == 0]
                .sort_values(["indeks_fuzzy", "skor_pakar"], ascending=False)
                .head(int(skquota))
            )
            now = datetime.now().isoformat(timespec="seconds")
            with connect() as c:
                for rr in chosen.itertuples():
                    c.execute(
                        "INSERT OR REPLACE INTO penetapan_final VALUES(?,?,?,?,?,?,?,?,?)",
                        (
                            rr.no_pendaftaran,
                            skno,
                            rr.nama_siswa,
                            rr.asal_sekolah,
                            rr.prodi,
                            float(rr.indeks_fuzzy),
                            "DITETAPKAN SEBAGAI PENERIMA KIP KULIAH",
                            st.session_state.username,
                            now,
                        ),
                    )
            log_action("TERBITKAN_SK", f"{skno}: {len(chosen)} penerima")
            st.success("Penetapan SK berhasil disimpan.")

    with tab4:
        with connect() as c:
            audit = pd.read_sql_query("SELECT * FROM audit_trail ORDER BY id DESC LIMIT 200", c)
        st.dataframe(audit, use_container_width=True, hide_index=True)

st.divider()
st.caption(
    "SPK-FDSS-KIP-UNIVED · Prototipe akademik UAS · Data demo/simulasi diberi keterangan pada README dan laporan."
)
