#!/usr/bin/env python3
"""Seed data SIPEGAWAI — dijalankan otomatis saat database kosong,
atau manual: python3 seed.py [path-db]
Data realistis Bahasa Indonesia: 4 departemen, 5 jabatan, 12 pegawai,
5 pengajuan cuti contoh, riwayat jabatan.
"""
import os
import sqlite3
import sys

BASE = os.path.dirname(os.path.abspath(__file__))


def seed(db_path=None):
    db_path = db_path or os.environ.get("SIPEGAWAI_DB", os.path.join(BASE, "sipegawai.db"))
    # Import di sini untuk menghindari sirkular saat app.py mengimpor seed.
    from app import hash_password, audit

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    with open(os.path.join(BASE, "schema.sql"), encoding="utf-8") as f:
        conn.executescript(f.read())

    if conn.execute("SELECT COUNT(id) AS c FROM users").fetchone()["c"] > 0:
        conn.close()
        return False

    def buat_user(username, password, nama, peran, pegawai_id=None):
        h, s = hash_password(password)
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, salt, nama, peran, pegawai_id) VALUES (?,?,?,?,?,?)",
            (username, h, s, nama, peran, pegawai_id))
        return cur.lastrowid

    dept = {}
    for kode, nama, lokasi in [
        ("HRD", "Human Resource Development", "Jakarta — Lantai 3"),
        ("KEU", "Keuangan", "Jakarta — Lantai 2"),
        ("TI", "Teknologi Informasi", "Jakarta — Lantai 4"),
        ("OPS", "Operasional", "Jakarta — Lantai 1"),
    ]:
        dept[kode] = conn.execute(
            "INSERT INTO departemen (kode, nama, lokasi) VALUES (?,?,?)",
            (kode, nama, lokasi)).lastrowid

    jab = {}
    for kode, nama, gmin, gmax in [
        ("DIR", "Direktur", 20000000, 35000000),
        ("MGR", "Manajer", 12000000, 20000000),
        ("SPV", "Supervisor", 8000000, 12000000),
        ("ANL", "Analis", 7000000, 10000000),
        ("STF", "Staf", 5000000, 8000000),
    ]:
        jab[kode] = conn.execute(
            "INSERT INTO jabatan (kode, nama, gaji_min, gaji_max) VALUES (?,?,?,?)",
            (kode, nama, gmin, gmax)).lastrowid

    # (nik, nama, jabatan, departemen, tanggal_masuk, status, gaji, email, telepon)
    pegawai_data = [
        ("3171010101800001", "Andi Wijaya", "DIR", "HRD", "2018-03-01", "aktif", 25000000, "andi.wijaya@perusahaan.id", "0812-1000-0001"),
        ("3171011506850002", "Budi Santoso", "MGR", "TI", "2019-06-15", "aktif", 15000000, "budi.santoso@perusahaan.id", "0812-1000-0002"),
        ("3171011001900003", "Sari Wulandari", "MGR", "KEU", "2020-01-10", "aktif", 14500000, "sari.wulandari@perusahaan.id", "0812-1000-0003"),
        ("3171012008900004", "Dewi Lestari", "SPV", "OPS", "2020-08-20", "aktif", 9500000, "dewi.lestari@perusahaan.id", "0812-1000-0004"),
        ("3171010102910005", "Agus Prasetyo", "STF", "TI", "2021-02-01", "aktif", 7000000, "agus.prasetyo@perusahaan.id", "0812-1000-0005"),
        ("3171011705920006", "Rina Marlina", "STF", "HRD", "2021-05-17", "aktif", 6500000, "rina.marlina@perusahaan.id", "0812-1000-0006"),
        ("3171010301880007", "Joko Susilo", "STF", "OPS", "2022-01-03", "aktif", 6000000, "joko.susilo@perusahaan.id", "0812-1000-0007"),
        ("3171011104920008", "Maya Kusuma", "ANL", "KEU", "2022-04-11", "aktif", 8000000, "maya.kusuma@perusahaan.id", "0812-1000-0008"),
        ("3171010603930009", "Rizky Ramadhan", "STF", "TI", "2023-03-06", "aktif", 6500000, "rizky.ramadhan@perusahaan.id", "0812-1000-0009"),
        ("3171012407930010", "Putri Ayu", "STF", "OPS", "2023-07-24", "cuti", 5800000, "putri.ayu@perusahaan.id", "0812-1000-0010"),
        ("3171011202940011", "Fajar Nugroho", "SPV", "TI", "2024-02-12", "aktif", 9000000, "fajar.nugroho@perusahaan.id", "0812-1000-0011"),
        ("3171010511890012", "Lina Hartati", "STF", "KEU", "2019-11-05", "resign", 6800000, "lina.hartati@perusahaan.id", "0812-1000-0012"),
    ]
    peg_id = {}
    for nik, nama, j, d, tgl, status, gaji, email, tel in pegawai_data:
        pid = conn.execute(
            "INSERT INTO pegawai (nik, nama, jabatan_id, departemen_id, tanggal_masuk, status, gaji_pokok, email, telepon) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (nik, nama, jab[j], dept[d], tgl, status, gaji, email, tel)).lastrowid
        peg_id[nama] = pid
        conn.execute(
            "INSERT INTO riwayat_jabatan (pegawai_id, jabatan_id, gaji_pokok, tanggal_berlaku, keterangan) "
            "VALUES (?,?,?,?,?)",
            (pid, jab[j], gaji, tgl, "Jabatan awal saat masuk"))

    # Riwayat promosi: Budi naik dari Staf ke Manajer, Dewi dari Staf ke Supervisor.
    conn.execute(
        "INSERT INTO riwayat_jabatan (pegawai_id, jabatan_id, gaji_pokok, tanggal_berlaku, keterangan) "
        "VALUES (?,?,?,?,?)",
        (peg_id["Budi Santoso"], jab["MGR"], 15000000, "2022-01-01", "Promosi menjadi Manajer TI"))
    conn.execute(
        "INSERT INTO riwayat_jabatan (pegawai_id, jabatan_id, gaji_pokok, tanggal_berlaku, keterangan) "
        "VALUES (?,?,?,?,?)",
        (peg_id["Dewi Lestari"], jab["SPV"], 9500000, "2023-06-01", "Promosi menjadi Supervisor Operasional"))

    # Akun demo. Admin HRD + dua akun pegawai yang tertaut ke data pegawai.
    admin_id = buat_user("admin", "admin123", "Admin HRD", "admin")
    buat_user("budi", "budi123", "Budi Santoso", "pegawai", peg_id["Budi Santoso"])
    buat_user("sari", "sari123", "Sari Wulandari", "pegawai", peg_id["Sari Wulandari"])

    # (pegawai, jenis, mulai, selesai, jumlah_hari, status, alasan)
    cuti_data = [
        ("Budi Santoso", "tahunan", "2026-12-14", "2026-12-16", 3, "disetujui", "Liburan akhir tahun bersama keluarga"),
        ("Sari Wulandari", "tahunan", "2026-12-21", "2026-12-23", 3, "menunggu", "Keperluan keluarga di luar kota"),
        ("Agus Prasetyo", "sakit", "2026-11-03", "2026-11-04", 2, "disetujui", "Demam, surat dokter terlampir"),
        ("Dewi Lestari", "tahunan", "2026-12-28", "2026-12-30", 3, "menunggu", "Liburan akhir tahun"),
        ("Joko Susilo", "tahunan", "2026-10-05", "2026-10-09", 5, "ditolak", "Cuti bersamaan dengan audit gudang"),
    ]
    for nama, jenis, mulai, selesai, hari, status, alasan in cuti_data:
        conn.execute(
            "INSERT INTO cuti (pegawai_id, jenis, tanggal_mulai, tanggal_selesai, jumlah_hari, status, alasan, diproses_oleh) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (peg_id[nama], jenis, mulai, selesai, hari, status, alasan,
             admin_id if status != "menunggu" else None))

    audit(conn, admin_id, "seed", "sistem", None, "Seed data awal SIPEGAWAI")
    conn.commit()
    conn.close()
    return True


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else None
    print("Seed selesai." if seed(path) else "Database sudah berisi data, seed dilewati.")
