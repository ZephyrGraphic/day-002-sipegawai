# 03 — Arsitektur Database: SIPEGAWAI

Mengikuti skill `database-architecture`: pola query dirancang dulu, lalu
skema; index hanya pada kolom yang benar-benar dipakai WHERE/JOIN/ORDER BY;
parameterized query selalu; tanpa `SELECT *`; list selalu `LIMIT`/`OFFSET`.

## 1. Pola query (yang menentukan index)

| Query | Pola akses |
|---|---|
| Daftar pegawai + cari + filter | `WHERE (nama LIKE ? OR nik LIKE ?) AND departemen_id=? AND status=? ORDER BY nama LIMIT ? OFFSET ?` |
| Dashboard per departemen | `LEFT JOIN pegawai ON departemen_id GROUP BY departemen` |
| Antrian cuti menunggu | `WHERE status='menunggu' ORDER BY dibuat_pada` |
| Sisa kuota cuti | `WHERE pegawai_id=? AND jenis='tahunan' AND status='disetujui' AND substr(tanggal_mulai,1,4)=?` |
| Cuti milik pegawai | `WHERE pegawai_id=? AND status=? ORDER BY dibuat_pada DESC` |
| Riwayat jabatan | `WHERE pegawai_id=? ORDER BY tanggal_berlaku` |
| Audit log | `ORDER BY id DESC LIMIT ?` |

## 2. ERD (teks)

```
departemen 1───* pegawai *───1 jabatan
pegawai 1───* cuti
pegawai 1───* riwayat_jabatan *───1 jabatan
pegawai 1───0..1 users
users 1───* cuti (diproses_oleh)
users 1───* audit_log
```

## 3. Tabel

- **users** — akun login. `username UNIQUE`, `peran CHECK (admin, pegawai)`,
  `pegawai_id` nullable (admin tidak tertaut ke pegawai), `aktif`.
- **departemen** — `kode UNIQUE`, nama, lokasi.
- **jabatan** — `kode UNIQUE`, nama, `gaji_min`, `gaji_max`
  (`CHECK gaji_max >= gaji_min`).
- **pegawai** — `nik UNIQUE`, nama, `jabatan_id`, `departemen_id`,
  `tanggal_masuk`, `status CHECK (aktif, cuti, resign)`,
  `gaji_pokok CHECK >= 0`, email, telepon, alamat.
- **cuti** — `pegawai_id`, `jenis CHECK (tahunan, sakit, melahirkan, penting)`,
  `tanggal_mulai`, `tanggal_selesai`, `jumlah_hari CHECK >= 1`,
  `status CHECK (menunggu, disetujui, ditolak)`, alasan, `diproses_oleh`,
  `diproses_pada`, `CHECK (tanggal_selesai >= tanggal_mulai)`.
- **riwayat_jabatan** — `pegawai_id`, `jabatan_id`, `gaji_pokok`,
  `tanggal_berlaku`, keterangan. Ditulis otomatis saat pegawai dibuat dan
  setiap kali jabatan/gaji berubah — gaji lama tidak pernah tertimpa.
- **audit_log** — `user_id`, aksi, entitas, `entitas_id`, detail, waktu.

## 4. Normalisasi (3NF)

- Data departemen/jabatan tidak diduplikasi ke tabel pegawai (hanya FK).
- Gaji dan jabatan historis dipisah ke `riwayat_jabatan`, bukan kolom
  tambahan di `pegawai` — satu pegawai bisa punya banyak riwayat.
- Kuota cuti **tidak disimpan** sebagai kolom: dihitung dari
  `SUM(jumlah_hari)` cuti tahunan yang disetujui per tahun. Tidak ada
  turunan yang bisa basi.
- Masa kerja juga turunan dari `tanggal_masuk`, dihitung di aplikasi.

## 5. Index (berbasis query nyata, bukan antisipasi)

| Index | Melayani |
|---|---|
| `idx_pegawai_departemen` | filter departemen + JOIN dashboard |
| `idx_pegawai_jabatan` | JOIN jabatan |
| `idx_pegawai_nama` | pencarian nama |
| `idx_pegawai_status` | filter status + hitung pegawai aktif |
| `idx_cuti_pegawai (pegawai_id, status)` | sisa kuota + cuti milik pegawai |
| `idx_cuti_status (status, dibuat_pada)` | antrian persetujuan |
| `idx_riwayat_pegawai (pegawai_id, tanggal_berlaku)` | riwayat per pegawai |
| `idx_audit_user (user_id, dibuat_pada)` | audit log |

## 6. Aturan penulisan query di aplikasi

- Selalu parameterized (`?` + tuple parameter); tidak ada interpolasi
  string ke SQL kecuali nama tabel/kolom dari daftar tetap di
  `api_master_list` / `DELETE` (nilai dari whitelist `departemen, jabatan,
  pegawai` — bukan input bebas).
- Kolom dipilih eksplisit, tidak pernah `SELECT *`.
- Semua list memakai `LIMIT` (maks 200) dan `OFFSET` bila relevan.
- `PRAGMA foreign_keys = ON` di setiap koneksi; hapus master yang masih
  dipakai ditolak DB (409) dan dilaporkan sebagai pesan yang jelas.
