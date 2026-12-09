"""Test SIPEGAWAI — unittest stdlib, menjalankan server sungguhan di port acak
dengan database SQLite sementara."""
import datetime
import http.cookiejar
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.request
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

TMP = tempfile.mkdtemp(prefix="sipegawai-test-")
os.environ["SIPEGAWAI_DB"] = os.path.join(TMP, "test.db")

import app as sipegawai  # noqa: E402


def buat_klien():
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


class Klien:
    def __init__(self):
        self.opener = buat_klien()

    def panggil(self, metode, path, data=None):
        url = f"http://127.0.0.1:{PORT}{path}"
        body = json.dumps(data).encode() if data is not None else None
        req = urllib.request.Request(url, data=body, method=metode,
                                     headers={"Content-Type": "application/json"})
        try:
            with self.opener.open(req) as r:
                teks = r.read().decode()
                return r.status, teks
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def json(self, metode, path, data=None):
        status, teks = self.panggil(metode, path, data)
        return status, json.loads(teks) if teks.strip().startswith("{") else teks


PORT = None
SERVER = None


def setUpModule():
    global PORT, SERVER
    sipegawai.init_db()
    SERVER = sipegawai.ThreadingHTTPServer(("127.0.0.1", 0), sipegawai.Handler)
    PORT = SERVER.server_address[1]
    threading.Thread(target=SERVER.serve_forever, daemon=True).start()


def tearDownModule():
    if SERVER:
        SERVER.shutdown()


def login(username, password):
    k = Klien()
    status, hasil = k.json("POST", "/api/login", {"username": username, "password": password})
    return k, status, hasil


def db():
    conn = sqlite3.connect(os.environ["SIPEGAWAI_DB"])
    conn.row_factory = sqlite3.Row
    return conn


def pegawai_id(nama):
    conn = db()
    row = conn.execute("SELECT id FROM pegawai WHERE nama=?", (nama,)).fetchone()
    conn.close()
    return row["id"]


class TestLogin(unittest.TestCase):
    def test_login_admin_benar(self):
        _, status, hasil = login("admin", "admin123")
        self.assertEqual(status, 200)
        self.assertEqual(hasil["user"]["peran"], "admin")

    def test_login_pegawai_benar(self):
        _, status, hasil = login("budi", "budi123")
        self.assertEqual(status, 200)
        self.assertEqual(hasil["user"]["peran"], "pegawai")
        self.assertIsNotNone(hasil["user"]["pegawai_id"])

    def test_login_salah_ditolak(self):
        _, status, hasil = login("admin", "password-salah")
        self.assertEqual(status, 401)
        self.assertIn("salah", hasil["error"])

    def test_tanpa_login_ditolak(self):
        k = Klien()
        status, _ = k.json("GET", "/api/pegawai")
        self.assertEqual(status, 401)


class TestNIK(unittest.TestCase):
    def setUp(self):
        self.k, _, _ = login("admin", "admin123")

    def test_nik_duplikat_ditolak(self):
        status, hasil = self.k.json("POST", "/api/pegawai", {
            "nik": "3171010101800001", "nama": "Duplikat NIK", "jabatan_id": 5,
            "departemen_id": 1, "tanggal_masuk": "2024-01-01", "gaji_pokok": 5000000})
        self.assertEqual(status, 409)
        self.assertIn("NIK sudah terdaftar", hasil["error"])

    def test_nik_bukan_16_digit_ditolak(self):
        status, hasil = self.k.json("POST", "/api/pegawai", {
            "nik": "12345", "nama": "NIK Pendek", "jabatan_id": 5,
            "departemen_id": 1, "tanggal_masuk": "2024-01-01", "gaji_pokok": 5000000})
        self.assertEqual(status, 400)
        self.assertIn("16 digit", hasil["error"])


class TestCuti(unittest.TestCase):
    def setUp(self):
        self.admin, _, _ = login("admin", "admin123")

    def test_cuti_melebihi_kuota_ditolak(self):
        # Budi sudah memakai 3 dari 12 hari (cuti disetujui seed) -> sisa 9.
        budi = pegawai_id("Budi Santoso")
        status, hasil = self.admin.json("POST", "/api/cuti", {
            "pegawai_id": budi, "jenis": "tahunan",
            "tanggal_mulai": "2026-12-10", "tanggal_selesai": "2026-12-19",
            "alasan": "uji kuota"})
        self.assertEqual(status, 400)
        self.assertIn("tidak mencukupi", hasil["error"])

    def test_cuti_dalam_kuota_diterima(self):
        sari = pegawai_id("Sari Wulandari")
        status, hasil = self.admin.json("POST", "/api/cuti", {
            "pegawai_id": sari, "jenis": "tahunan",
            "tanggal_mulai": "2026-12-10", "tanggal_selesai": "2026-12-11",
            "alasan": "uji kuota lolos"})
        self.assertEqual(status, 201)
        self.assertEqual(hasil["jumlah_hari"], 2)

    def test_persetujuan_mengurangi_sisa_cuti(self):
        sari = pegawai_id("Sari Wulandari")
        conn = db()
        sisa_awal = sipegawai.sisa_cuti(conn, sari, 2026)
        conn.close()
        status, dibuat = self.admin.json("POST", "/api/cuti", {
            "pegawai_id": sari, "jenis": "tahunan",
            "tanggal_mulai": "2026-12-15", "tanggal_selesai": "2026-12-16",
            "alasan": "uji persetujuan"})
        self.assertEqual(status, 201)
        status, _ = self.admin.json("POST", f"/api/cuti/{dibuat['id']}/setujui")
        self.assertEqual(status, 200)
        conn = db()
        sisa_akhir = sipegawai.sisa_cuti(conn, sari, 2026)
        conn.close()
        self.assertEqual(sisa_akhir, sisa_awal - 2)

    def test_cuti_sakit_tidak_makan_kuota_tahunan(self):
        budi = pegawai_id("Budi Santoso")
        conn = db()
        sisa_awal = sipegawai.sisa_cuti(conn, budi, 2026)
        conn.close()
        status, _ = self.admin.json("POST", "/api/cuti", {
            "pegawai_id": budi, "jenis": "sakit",
            "tanggal_mulai": "2026-12-07", "tanggal_selesai": "2026-12-11",
            "alasan": "uji sakit"})
        self.assertEqual(status, 201)
        conn = db()
        sisa_akhir = sipegawai.sisa_cuti(conn, budi, 2026)
        conn.close()
        self.assertEqual(sisa_akhir, sisa_awal)

    def test_pegawai_resign_tidak_bisa_ajukan_cuti(self):
        lina = pegawai_id("Lina Hartati")
        status, hasil = self.admin.json("POST", "/api/cuti", {
            "pegawai_id": lina, "jenis": "tahunan",
            "tanggal_mulai": "2026-12-10", "tanggal_selesai": "2026-12-11",
            "alasan": "uji resign"})
        self.assertEqual(status, 400)
        self.assertIn("resign", hasil["error"])

    def test_pegawai_hanya_bisa_ajukan_untuk_dirinya(self):
        budi_k, _, _ = login("budi", "budi123")
        sari = pegawai_id("Sari Wulandari")
        status, dibuat = budi_k.json("POST", "/api/cuti", {
            "pegawai_id": sari, "jenis": "tahunan",
            "tanggal_mulai": "2026-12-10", "tanggal_selesai": "2026-12-10",
            "alasan": "uji batas pegawai"})
        self.assertEqual(status, 201)
        conn = db()
        row = conn.execute("SELECT pegawai_id FROM cuti WHERE id=?", (dibuat["id"],)).fetchone()
        conn.close()
        self.assertEqual(row["pegawai_id"], pegawai_id("Budi Santoso"))


class TestStatusPegawai(unittest.TestCase):
    def setUp(self):
        self.admin, _, _ = login("admin", "admin123")

    def _buat_pegawai_uji(self, nik, nama):
        status, hasil = self.admin.json("POST", "/api/pegawai", {
            "nik": nik, "nama": nama, "jabatan_id": 5,
            "departemen_id": 1, "tanggal_masuk": "2024-01-01", "gaji_pokok": 5500000})
        self.assertEqual(status, 201)
        return hasil["id"]

    def test_resign_otomatis_menolak_cuti_menunggu(self):
        pid = self._buat_pegawai_uji("3171010101999001", "Pegawai Uji Resign")
        status, cuti = self.admin.json("POST", "/api/cuti", {
            "pegawai_id": pid, "jenis": "tahunan",
            "tanggal_mulai": "2026-12-14", "tanggal_selesai": "2026-12-15",
            "alasan": "uji auto tolak"})
        self.assertEqual(status, 201)
        status, _ = self.admin.json("PUT", f"/api/pegawai/{pid}", {"status": "resign"})
        self.assertEqual(status, 200)
        conn = db()
        row = conn.execute("SELECT status FROM cuti WHERE id=?", (cuti["id"],)).fetchone()
        conn.close()
        self.assertEqual(row["status"], "ditolak")

    def test_resign_bersifat_terminal(self):
        pid = self._buat_pegawai_uji("3171010101999002", "Pegawai Uji Terminal")
        status, _ = self.admin.json("PUT", f"/api/pegawai/{pid}", {"status": "resign"})
        self.assertEqual(status, 200)
        status, hasil = self.admin.json("PUT", f"/api/pegawai/{pid}", {"status": "aktif"})
        self.assertEqual(status, 400)
        self.assertIn("resign", hasil["error"])

    def test_perubahan_jabatan_menulis_riwayat(self):
        pid = self._buat_pegawai_uji("3171010101999003", "Pegawai Uji Riwayat")
        status, _ = self.admin.json("PUT", f"/api/pegawai/{pid}",
                                    {"jabatan_id": 3, "gaji_pokok": 9000000})
        self.assertEqual(status, 200)
        conn = db()
        n = conn.execute("SELECT COUNT(id) AS c FROM riwayat_jabatan WHERE pegawai_id=?", (pid,)).fetchone()["c"]
        conn.close()
        self.assertEqual(n, 2)  # jabatan awal + perubahan


class TestAturanBisnisMurni(unittest.TestCase):
    def test_hitung_hari_inklusif(self):
        self.assertEqual(sipegawai.hitung_hari("2026-12-10", "2026-12-10"), 1)
        self.assertEqual(sipegawai.hitung_hari("2026-12-10", "2026-12-12"), 3)

    def test_masa_kerja_tahun_penuh(self):
        ref = datetime.date(2026, 12, 9)
        self.assertEqual(sipegawai.masa_kerja_tahun("2018-03-01", ref), 8)
        self.assertEqual(sipegawai.masa_kerja_tahun("2026-12-09", ref), 0)
        self.assertEqual(sipegawai.masa_kerja_tahun("2025-12-10", ref), 0)

    def test_sisa_cuti_seed_budi(self):
        conn = db()
        # Budi: 3 hari tahunan disetujui di 2026 -> sisa 9.
        self.assertEqual(sipegawai.sisa_cuti(conn, pegawai_id("Budi Santoso"), 2026), 9)
        # Sari: belum ada cuti tahunan disetujui -> sisa 12.
        self.assertEqual(sipegawai.sisa_cuti(conn, pegawai_id("Sari Wulandari"), 2026), 12)
        conn.close()


class TestRBAC(unittest.TestCase):
    def test_pegawai_tidak_bisa_tambah_pegawai(self):
        k, _, _ = login("budi", "budi123")
        status, _ = k.json("POST", "/api/pegawai", {
            "nik": "3171010101999010", "nama": "Tidak Boleh", "jabatan_id": 5,
            "departemen_id": 1, "tanggal_masuk": "2024-01-01", "gaji_pokok": 5000000})
        self.assertEqual(status, 403)

    def test_pegawai_tidak_bisa_lihat_daftar_pegawai(self):
        k, _, _ = login("budi", "budi123")
        status, _ = k.json("GET", "/api/pegawai")
        self.assertEqual(status, 403)

    def test_pegawai_tidak_bisa_menyetujui_cuti(self):
        k, _, _ = login("budi", "budi123")
        status, hasil = k.json("GET", "/api/cuti?status=menunggu")
        self.assertEqual(status, 200)
        self.assertTrue(all(r["nama"] == "Budi Santoso" for r in hasil["data"]))
        if hasil["data"]:
            status, _ = k.json("POST", f"/api/cuti/{hasil['data'][0]['id']}/setujui")
            self.assertEqual(status, 403)

    def test_pegawai_bisa_lihat_data_diri(self):
        k, _, _ = login("budi", "budi123")
        status, hasil = k.json("GET", "/api/pegawai-saya")
        self.assertEqual(status, 200)
        self.assertEqual(hasil["data"]["nama"], "Budi Santoso")
        self.assertEqual(hasil["data"]["sisa_cuti"], 9)


class TestEkspor(unittest.TestCase):
    def test_ekspor_csv_pegawai_terbentuk(self):
        k, _, _ = login("admin", "admin123")
        status, teks = k.panggil("GET", "/api/export/pegawai.csv")
        self.assertEqual(status, 200)
        baris = teks.strip().splitlines()
        self.assertEqual(baris[0], "nik,nama,jabatan,departemen,tanggal_masuk,status,gaji_pokok,email,telepon")
        self.assertGreaterEqual(len(baris), 13)  # header + 12 pegawai seed


class TestDashboard(unittest.TestCase):
    def test_dashboard_angka_seed(self):
        k, _, _ = login("admin", "admin123")
        status, d = k.json("GET", "/api/dashboard")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(d["total_pegawai"], 12)
        self.assertGreaterEqual(d["total_aktif"], 10)
        self.assertGreaterEqual(d["cuti_menunggu"], 2)
        self.assertGreater(d["rata_masa_kerja"], 0)
        self.assertEqual(len(d["per_departemen"]), 4)
        self.assertEqual(sum(r["total"] for r in d["per_departemen"]), d["total_pegawai"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
