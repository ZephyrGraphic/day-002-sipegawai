-- SIPEGAWAI — Skema Database (3NF, SQLite)
-- Prinsip (skill database-architecture): pola query dirancang dulu, semua query
-- aplikasi memakai parameterized query, tidak ada SELECT *, list selalu LIMIT/OFFSET.
-- Kuota cuti tahunan: 12 hari per tahun kalender, dihitung dari cuti berstatus
-- 'disetujui' berjenis 'tahunan' pada tahun berjalan.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    salt          TEXT NOT NULL,
    nama          TEXT NOT NULL,
    peran         TEXT NOT NULL CHECK (peran IN ('admin','pegawai')),
    pegawai_id    INTEGER REFERENCES pegawai(id),
    aktif         INTEGER NOT NULL DEFAULT 1 CHECK (aktif IN (0,1)),
    dibuat_pada   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS departemen (
    id          INTEGER PRIMARY KEY,
    kode        TEXT NOT NULL UNIQUE,
    nama        TEXT NOT NULL,
    lokasi      TEXT NOT NULL DEFAULT '',
    dibuat_pada TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS jabatan (
    id          INTEGER PRIMARY KEY,
    kode        TEXT NOT NULL UNIQUE,
    nama        TEXT NOT NULL,
    gaji_min    INTEGER NOT NULL DEFAULT 0 CHECK (gaji_min >= 0),
    gaji_max    INTEGER NOT NULL DEFAULT 0 CHECK (gaji_max >= gaji_min),
    dibuat_pada TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS pegawai (
    id            INTEGER PRIMARY KEY,
    nik           TEXT NOT NULL UNIQUE,
    nama          TEXT NOT NULL,
    jabatan_id    INTEGER NOT NULL REFERENCES jabatan(id),
    departemen_id INTEGER NOT NULL REFERENCES departemen(id),
    tanggal_masuk TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'aktif' CHECK (status IN ('aktif','cuti','resign')),
    gaji_pokok    INTEGER NOT NULL CHECK (gaji_pokok >= 0),
    email         TEXT NOT NULL DEFAULT '',
    telepon       TEXT NOT NULL DEFAULT '',
    alamat        TEXT NOT NULL DEFAULT '',
    dibuat_pada   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS cuti (
    id              INTEGER PRIMARY KEY,
    pegawai_id      INTEGER NOT NULL REFERENCES pegawai(id),
    jenis           TEXT NOT NULL CHECK (jenis IN ('tahunan','sakit','melahirkan','penting')),
    tanggal_mulai   TEXT NOT NULL,
    tanggal_selesai TEXT NOT NULL,
    jumlah_hari     INTEGER NOT NULL CHECK (jumlah_hari >= 1),
    status          TEXT NOT NULL DEFAULT 'menunggu' CHECK (status IN ('menunggu','disetujui','ditolak')),
    alasan          TEXT NOT NULL DEFAULT '',
    diproses_oleh   INTEGER REFERENCES users(id),
    diproses_pada   TEXT,
    dibuat_pada     TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    CHECK (tanggal_selesai >= tanggal_mulai)
);

CREATE TABLE IF NOT EXISTS riwayat_jabatan (
    id              INTEGER PRIMARY KEY,
    pegawai_id      INTEGER NOT NULL REFERENCES pegawai(id),
    jabatan_id      INTEGER NOT NULL REFERENCES jabatan(id),
    gaji_pokok      INTEGER NOT NULL CHECK (gaji_pokok >= 0),
    tanggal_berlaku TEXT NOT NULL,
    keterangan      TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER REFERENCES users(id),
    aksi        TEXT NOT NULL,
    entitas     TEXT NOT NULL,
    entitas_id  INTEGER,
    detail      TEXT NOT NULL DEFAULT '',
    dibuat_pada TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- Index mengikuti pola query nyata aplikasi:
-- daftar pegawai per departemen/jabatan, pencarian nama/NIK,
-- cuti per pegawai + status (antrian persetujuan), sisa kuota per tahun,
-- dashboard pegawai per departemen, audit per pengguna.
CREATE INDEX IF NOT EXISTS idx_pegawai_departemen ON pegawai(departemen_id);
CREATE INDEX IF NOT EXISTS idx_pegawai_jabatan ON pegawai(jabatan_id);
CREATE INDEX IF NOT EXISTS idx_pegawai_nama ON pegawai(nama);
CREATE INDEX IF NOT EXISTS idx_pegawai_status ON pegawai(status);
CREATE INDEX IF NOT EXISTS idx_cuti_pegawai ON cuti(pegawai_id, status);
CREATE INDEX IF NOT EXISTS idx_cuti_status ON cuti(status, dibuat_pada);
CREATE INDEX IF NOT EXISTS idx_riwayat_pegawai ON riwayat_jabatan(pegawai_id, tanggal_berlaku);
CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(user_id, dibuat_pada);
