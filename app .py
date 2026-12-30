import hashlib
import json
import sqlite3
from datetime import datetime
import pandas as pd
import streamlit as st
from fdss_engine import load_rules, evaluate_applicant

DB_PATH = "data_kip_persisten.db"
RULES_PATH = "rules_config.json"

st.set_page_config(
    page_title="SPK KIP Kuliah FDSS - Universitas Lembah Dempo",
    page_icon="🎓",
    layout="wide"
)


def hash_pwd(pwd: str) -> str:
    return hashlib.sha256(pwd.encode("utf-8")).hexdigest()


def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db_if_missing():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            nama_lengkap TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'operator', 'pendaftar')),
            no_pendaftaran TEXT,
            created_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS calon_pendaftar (
            no_pendaftaran TEXT PRIMARY KEY,
            nik TEXT, nama_siswa TEXT NOT NULL, asal_sekolah TEXT, prodi TEXT,
            aktif_dtsen TEXT, desil_dtsen TEXT, no_kip TEXT, no_kks TEXT,
            pekerjaan_ayah TEXT, pekerjaan_ibu TEXT, penghasilan_ayah TEXT, penghasilan_ibu TEXT,
            kepemilikan_rumah TEXT, sumber_listrik TEXT, luas_tanah TEXT, luas_bangunan TEXT,
            sumber_air TEXT, mck TEXT, prestasi_siswa TEXT, jumlah_tanggungan TEXT,
            status_verifikasi TEXT DEFAULT 'Menunggu Verifikasi',
            catatan_operator TEXT DEFAULT '', updated_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS hasil_evaluasi_fdss (
            eval_id INTEGER PRIMARY KEY AUTOINCREMENT,
            no_pendaftaran TEXT UNIQUE, skor_pakar REAL, indeks_fuzzy REAL,
            kategori_keputusan TEXT, flag_gugur INTEGER, keterangan TEXT,
            rincian_json TEXT, evaluated_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS calon_penerima (
            nominasi_id INTEGER PRIMARY KEY AUTOINCREMENT,
            no_pendaftaran TEXT UNIQUE, nama_siswa TEXT, prodi TEXT,
            indeks_fuzzy REAL, peringkat_prodi INTEGER, diverifikasi_oleh TEXT,
            tanggal_nominasi TEXT, status_rekomendasi TEXT DEFAULT 'Direkomendasikan'
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS penetapan_final (
            sk_id INTEGER PRIMARY KEY AUTOINCREMENT,
            nomor_sk TEXT, no_pendaftaran TEXT UNIQUE, nama_siswa TEXT,
            asal_sekolah TEXT, prodi TEXT, indeks_fuzzy REAL,
            status_penetapan TEXT DEFAULT 'DITETAPKAN SEBAGAI PENERIMA KIP KULIAH',
            ditetapkan_oleh TEXT, tanggal_penetapan TEXT
        )
    """)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute(
        "INSERT OR IGNORE INTO users (username, password_hash, nama_lengkap, role, no_pendaftaran, created_at) VALUES (?, ?, ?, 'admin', NULL, ?)",
        ("admin", hash_pwd("adminunived2026"), "Administrator Utama SPK Unived", now_str),
    )
    c.execute(
        "INSERT OR IGNORE INTO users (username, password_hash, nama_lengkap, role, no_pendaftaran, created_at) VALUES (?, ?, ?, 'operator', NULL, ?)",
        ("operator", hash_pwd("unived2026"), "Operator Seleksi Kemahasiswaan", now_str),
    )
    conn.commit()
    conn.close()


init_db_if_missing()
cfg = load_rules(RULES_PATH)

if "auth_user" not in st.session_state:
    st.session_state.auth_user = None

st.title("🎓 SPK KIP Kuliah — Fuzzy Decision Support System (FDSS)")
st.caption(f"{cfg.get('institution', 'Universitas Lembah Dempo')} | Versi {cfg.get('version', '4.0.0')}")

with st.sidebar:
    st.header("Navigasi & Akses")
    portal = st.radio(
        "Pilih Antarmuka Portal:",
        [
            "1. Portal Pendaftar",
            "2. Portal Operator",
            "3. Portal Admin & Penetapan",
            "4. Dashboard Analitik & Audit",
        ],
    )
    st.divider()
    if st.session_state.auth_user is None:
        st.subheader("Login Petugas / Pendaftar")
        u_in = st.text_input("Username / No. Pendaftaran")
        p_in = st.text_input("Password", type="password")
        if st.button("Masuk", use_container_width=True):
            conn = get_conn()
            row = conn.execute(
                "SELECT username, nama_lengkap, role, no_pendaftaran FROM users WHERE username = ? AND password_hash = ?",
                (u_in.strip(), hash_pwd(p_in)),
            ).fetchone()
            conn.close()
            if row:
                st.session_state.auth_user = {
                    "username": row[0],
                    "nama_lengkap": row[1],
                    "role": row[2],
                    "no_pendaftaran": row[3],
                }
                st.rerun()
            else:
                st.error("Username atau password tidak sesuai.")
    else:
        u = st.session_state.auth_user
        st.success(f"Login: {u['nama_lengkap']} ({u['role'].upper()})")
        if st.button("Logout", use_container_width=True):
            st.session_state.auth_user = None
            st.rerun()

if portal == "1. Portal Pendaftar":
    st.subheader("Formulir Pendaftaran & Cek Status Kelayakan FDSS")
    tab_form, tab_cek = st.tabs(["Ajukan / Perbarui Data", "Cek Status Pendaftaran"])

    with tab_form:
        with st.form("form_pendaftar"):
            c1, c2, c3 = st.columns(3)
            no_pend = c1.text_input("No. Pendaftaran", value="KIP2026-0901")
            nik = c2.text_input("NIK", value="1672011234567890")
            nama = c3.text_input("Nama Lengkap Siswa", value="Calon Mahasiswa Baru")

            c4, c5 = st.columns(2)
            sekolah = c4.text_input("Asal Sekolah", value="SMAN 1 Pagar Alam")
            prodi = c5.selectbox("Pilihan Prodi 1", ["Informatika", "Sistem Informasi", "Manajemen", "Akuntansi", "Bisnis Digital"])

            c6, c7, c8, c9 = st.columns(4)
            aktif_dtsen = c6.selectbox("Aktif DTSEN", ["Aktif", "Tidak Aktif"])
            desil_dtsen = c7.selectbox("Desil DTSEN", ["Desil 1", "Desil 2", "Desil 3", "Desil 4", "Desil 5", "Desil 7"])
            no_kip = c8.text_input("No. KIP", value="-")
            no_kks = c9.text_input("No. KKS", value="-")

            c10, c11, c12, c13 = st.columns(4)
            p_ayah = c10.text_input("Pekerjaan Ayah", value="Petani / Pekebun")
            p_ibu = c11.text_input("Pekerjaan Ibu", value="Ibu Rumah Tangga")
            g_ayah = c12.selectbox("Penghasilan Ayah", ["Tidak Berpenghasilan", "< Rp 1.000.000 / bulan", "Rp 1.000.000 - Rp 2.500.000 / bulan", "Rp 2.500.001 - Rp 4.000.000 / bulan", "> Rp 4.000.000 / bulan"])
            g_ibu = c13.selectbox("Penghasilan Ibu", ["Tidak Berpenghasilan", "< Rp 1.000.000 / bulan", "Rp 1.000.000 - Rp 2.500.000 / bulan", "Rp 2.500.001 - Rp 4.000.000 / bulan", "> Rp 4.000.000 / bulan"])

            c14, c15, c16 = st.columns(3)
            rumah = c14.selectbox("Kepemilikan Rumah", ["Bebas Sewa / Menumpang", "Kontrak / Sewa", "Milik Sendiri", "Rumah Dinas"])
            listrik = c15.selectbox("Sumber Listrik", ["Tidak Ada Listrik", "Menumpang (Sambungan dari pihak lain)", "Genset / Mandiri", "PLN"])
            tanah = c16.selectbox("Luas Tanah", ["Tidak Memiliki Tanah (0 M2)", "Sangat Sempit / Padat (< 50 M2)", "Sederhana / Standar Subsidi (50-100 M2)", "Menengah Luas (101-200 M2)", "Sangat Luas (> 200 M2)"])

            c17, c18, c19, c20, c21 = st.columns(5)
            bangunan = c17.selectbox("Luas Bangunan", ["Sangat Sempit / Hunian Darurat (< 21 M2)", "Kecil / Standar MBR (21 - 36 M2)", "Sederhana Menengah (37-60 M2)", "Menengah Luas (61-100 M2)", "Besar (> 100 M2)"])
            air = c18.selectbox("Sumber Air", ["Mata Air", "Sungai / Danau / Waduk", "Air Hujan", "Sumur Gali Terlindung", "Sumur Bor / Pompa Listrik", "Leding / PDAM"])
            mck = c19.selectbox("MCK", ["Berbagi Pakai", "Kepemilikan Sendiri Diluar", "Kepemilikan Sendiri Didalam"])
            prestasi = c20.selectbox("Prestasi Siswa", ["Tingkat Nasional", "Tingkat Provinsi", "Tingkat Kabupaten/Kota", "Tingkat Sekolah", "Tidak Ada Prestasi"])
            tanggungan = c21.selectbox("Jumlah Tanggungan", [">6", "5", "4", "3", "2", "1"])

            submitted = st.form_submit_button("Simpan & Hitung Evaluasi FDSS")
            if submitted and no_pend.strip() and nama.strip():
                row_data = {
                    "Aktif DTSEN": aktif_dtsen, "Desil DTSEN": desil_dtsen,
                    "No. KIP": no_kip, "No. KKS": no_kks,
                    "Pekerjaan Ayah": p_ayah, "Pekerjaan Ibu": p_ibu,
                    "Penghasilan Ayah": g_ayah, "Penghasilan Ibu": g_ibu,
                    "Kepemilikan Rumah": rumah, "Sumber Listrik": listrik,
                    "Luas Tanah": tanah, "Luas Bangunan": bangunan,
                    "Sumber Air": air, "MCK": mck,
                    "Prestasi Siswa": prestasi, "Jumlah Tanggungan": tanggungan,
                }
                ev = evaluate_applicant(row_data, cfg)
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                conn = get_conn()
                c = conn.cursor()
                c.execute("""
                    INSERT OR REPLACE INTO calon_pendaftar (
                        no_pendaftaran, nik, nama_siswa, asal_sekolah, prodi, aktif_dtsen, desil_dtsen,
                        no_kip, no_kks, pekerjaan_ayah, pekerjaan_ibu, penghasilan_ayah, penghasilan_ibu,
                        kepemilikan_rumah, sumber_listrik, luas_tanah, luas_bangunan, sumber_air, mck,
                        prestasi_siswa, jumlah_tanggungan, status_verifikasi, catatan_operator, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Menunggu Verifikasi', '', ?)
                """, (
                    no_pend.strip(), nik.strip(), nama.strip(), sekolah.strip(), prodi,
                    aktif_dtsen, desil_dtsen, no_kip.strip(), no_kks.strip(),
                    p_ayah, p_ibu, g_ayah, g_ibu, rumah, listrik, tanah, bangunan, air, mck,
                    prestasi, tanggungan, now_str
                ))
                c.execute("""
                    INSERT OR REPLACE INTO hasil_evaluasi_fdss (
                        no_pendaftaran, skor_pakar, indeks_fuzzy, kategori_keputusan,
                        flag_gugur, keterangan, rincian_json, evaluated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    no_pend.strip(), ev["skor_pakar"], ev["indeks_fuzzy"],
                    ev["kategori_keputusan"], ev["flag_gugur"], ev["keterangan"],
                    ev["rincian_json"], now_str
                ))
                c.execute(
                    "INSERT OR IGNORE INTO users (username, password_hash, nama_lengkap, role, no_pendaftaran, created_at) VALUES (?, ?, ?, 'pendaftar', ?, ?)",
                    (no_pend.strip(), hash_pwd("123456"), nama.strip(), no_pend.strip(), now_str),
                )
                conn.commit()
                conn.close()
                st.success(f"Data tersimpan! Kategori FDSS sementara: **{ev['kategori_keputusan']}** (Indeks Fuzzy: {ev['indeks_fuzzy']}).")

    with tab_cek:
        cari_no = st.text_input("Masukkan Nomor Pendaftaran untuk mengecek status", value="KIP2026-0001")
        if cari_no:
            conn = get_conn()
            df_status = pd.read_sql_query("""
                SELECT p.no_pendaftaran, p.nama_siswa, p.prodi, p.status_verifikasi,
                       e.skor_pakar, e.indeks_fuzzy, e.kategori_keputusan, e.keterangan,
                       f.status_penetapan, f.nomor_sk
                FROM calon_pendaftar p
                LEFT JOIN hasil_evaluasi_fdss e ON p.no_pendaftaran = e.no_pendaftaran
                LEFT JOIN penetapan_final f ON p.no_pendaftaran = f.no_pendaftaran
                WHERE p.no_pendaftaran = ?
            """, conn, params=(cari_no.strip(),))
            conn.close()
            if df_status.empty:
                st.warning("Nomor pendaftaran tidak ditemukan.")
            else:
                st.dataframe(df_status, use_container_width=True)

elif portal == "2. Portal Operator":
    st.subheader("Verifikasi Berkas & Pengusulan Nominasi Calon Penerima")
    user = st.session_state.auth_user
    if not user or user["role"] not in ["operator", "admin"]:
        st.info("Silakan login menggunakan akun **operator** atau **admin** di panel kiri.")
    else:
        conn = get_conn()
        df_op = pd.read_sql_query("""
            SELECT p.no_pendaftaran, p.nama_siswa, p.prodi, p.desil_dtsen, p.status_verifikasi,
                   e.skor_pakar, e.indeks_fuzzy, e.kategori_keputusan, e.flag_gugur
            FROM calon_pendaftar p
            LEFT JOIN hasil_evaluasi_fdss e ON p.no_pendaftaran = e.no_pendaftaran
            ORDER BY e.flag_gugur ASC, e.indeks_fuzzy DESC
        """, conn)
        st.dataframe(df_op, use_container_width=True)

        pilihan_no = st.selectbox("Pilih No. Pendaftaran", df_op["no_pendaftaran"].tolist() if not df_op.empty else [])
        status_baru = st.selectbox("Status Verifikasi", ["Terverifikasi", "Perlu Perbaikan", "Ditolak"])
        catatan = st.text_input("Catatan Operator", value="Diverifikasi oleh operator")
        usulkan = st.checkbox("Usulkan ke tabel calon_penerima (jika tidak gugur)")

        if st.button("Simpan Verifikasi") and pilihan_no:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            c = conn.cursor()
            c.execute(
                "UPDATE calon_pendaftar SET status_verifikasi = ?, catatan_operator = ?, updated_at = ? WHERE no_pendaftaran = ?",
                (status_baru, catatan, now_str, pilihan_no),
            )
            if usulkan:
                rec = df_op[df_op["no_pendaftaran"] == pilihan_no].iloc[0]
                if int(rec["flag_gugur"] or 0) == 0:
                    c.execute("""
                        INSERT OR REPLACE INTO calon_penerima (
                            no_pendaftaran, nama_siswa, prodi, indeks_fuzzy, peringkat_prodi,
                            diverifikasi_oleh, tanggal_nominasi, status_rekomendasi
                        ) VALUES (?, ?, ?, ?, 1, ?, ?, 'Direkomendasikan')
                    """, (pilihan_no, rec["nama_siswa"], rec["prodi"], float(rec["indeks_fuzzy"] or 0.0), user["username"], now_str))
            conn.commit()
            st.success(f"Status {pilihan_no} diperbarui menjadi {status_baru}.")
        conn.close()

elif portal == "3. Portal Admin & Penetapan":
    st.subheader("Penetapan Final Penerima & Pengaturan Ambang Fuzzy")
    user = st.session_state.auth_user
    if not user or user["role"] != "admin":
        st.info("Silakan login menggunakan akun **admin** di panel kiri.")
    else:
        conn = get_conn()
        df_nom = pd.read_sql_query("""
            SELECT cp.no_pendaftaran, cp.nama_siswa, p.asal_sekolah, cp.prodi, cp.indeks_fuzzy, cp.status_rekomendasi
            FROM calon_penerima cp
            LEFT JOIN calon_pendaftar p ON cp.no_pendaftaran = p.no_pendaftaran
            ORDER BY cp.indeks_fuzzy DESC
        """, conn)
        st.dataframe(df_nom, use_container_width=True)

        no_sk = st.text_input("Nomor SK Penetapan", value="SK/042/UNIVED-KIP/2026")
        target_no = st.selectbox("Pilih Calon Penerima untuk Ditetapkan", df_nom["no_pendaftaran"].tolist() if not df_nom.empty else [])
        if st.button("Tetapkan Penerima Final") and target_no:
            row_t = df_nom[df_nom["no_pendaftaran"] == target_no].iloc[0]
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn.execute("""
                INSERT OR REPLACE INTO penetapan_final (
                    nomor_sk, no_pendaftaran, nama_siswa, asal_sekolah, prodi,
                    indeks_fuzzy, status_penetapan, ditetapkan_oleh, tanggal_penetapan
                ) VALUES (?, ?, ?, ?, ?, ?, 'DITETAPKAN SEBAGAI PENERIMA KIP KULIAH', ?, ?)
            """, (no_sk.strip(), target_no, row_t["nama_siswa"], row_t["asal_sekolah"], row_t["prodi"], float(row_t["indeks_fuzzy"]), user["username"], now_str))
            conn.commit()
            st.success(f"{row_t['nama_siswa']} ({target_no}) ditetapkan pada {no_sk}.")

        st.divider()
        st.subheader("Penyesuaian Ambang Membership Fuzzy")
        s_min = st.slider("Batas SANGAT LAYAK", 0.60, 0.95, float(cfg["fuzzy_membership"]["sangat_layak_min"]), 0.01)
        l_min = st.slider("Batas LAYAK", 0.40, 0.74, float(cfg["fuzzy_membership"]["layak_min"]), 0.01)
        d_min = st.slider("Batas DIPERTIMBANGKAN", 0.10, 0.39, float(cfg["fuzzy_membership"]["dipertimbangkan_min"]), 0.01)
        if st.button("Simpan Aturan Fuzzy"):
            cfg["fuzzy_membership"]["sangat_layak_min"] = s_min
            cfg["fuzzy_membership"]["layak_min"] = l_min
            cfg["fuzzy_membership"]["dipertimbangkan_min"] = d_min
            cfg["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with open(RULES_PATH, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=4)
            st.success("Konfigurasi rules_config.json berhasil diperbarui.")
        conn.close()

else:
    st.subheader("Dashboard Analitik & Rekap Penetapan")
    conn = get_conn()
    df_eval = pd.read_sql_query("SELECT * FROM hasil_evaluasi_fdss", conn)
    df_final = pd.read_sql_query("SELECT * FROM penetapan_final", conn)
    conn.close()

    m1, m2, m3 = st.columns(3)
    m1.metric("Total Pendaftar Terevaluasi", len(df_eval))
    m2.metric("Sangat Layak", int((df_eval["kategori_keputusan"] == "SANGAT LAYAK").sum()) if not df_eval.empty else 0)
    m3.metric("Ditetapkan Final", len(df_final))

    if not df_eval.empty:
        st.bar_chart(df_eval["kategori_keputusan"].value_counts())
    st.markdown("### Daftar Penetapan Final")
    st.dataframe(df_final, use_container_width=True)
