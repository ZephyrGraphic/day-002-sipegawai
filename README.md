# SIPEGAWAI — Sistem Informasi Kepegawaian (HRIS) Enterprise

Aplikasi Hari ke-2 dari program **365 Aplikasi Enterprise**: satu aplikasi
sistem informasi berbeda setiap hari, dibangun lengkap dari analisis sampai
audit.

SIPEGAWAI mengelola data pegawai **satu sumber**: NIK unik 16 digit, jabatan
dan departemen, tanggal masuk dan masa kerja, status (aktif/cuti/resign),
gaji pokok, riwayat jabatan dan gaji yang tidak pernah hilang, pengajuan
cuti dengan kuota tahunan 12 hari yang ditegakkan server, persetujuan cuti
oleh HRD, dan audit log untuk semua aksi penting.

## Screenshot

**Halaman login**

![Halaman login](docs/screenshots/login.png)

**Dashboard HRD dan antrian persetujuan cuti**

![Dashboard HRD dan antrian persetujuan cuti](docs/screenshots/dashboard.png)

**Daftar pegawai dengan jabatan, departemen, dan status**

![Daftar pegawai dengan jabatan, departemen, dan status](docs/screenshots/pegawai.png)

## Cara Menjalankan

Tanpa instal apa pun — cukup Python 3.12:

```bash
python3 app.py
```

Lalu buka http://localhost:8000

- Port bisa diganti: `PORT=9000 python3 app.py`
- Path database bisa diganti: `SIPEGAWAI_DB=/data/sipegawai.db python3 app.py`
- Database dibuat dan di-seed otomatis saat pertama kali jalan.
- Seed manual: `python3 seed.py`

### Docker

```bash
docker build -t sipegawai .
docker run -p 8000:8000 sipegawai
```

## Akun Demo

| Username | Password | Peran |
|---|---|---|
| `admin` | `admin123` | Admin HRD — semua hak |
| `budi` | `budi123` | Pegawai (Budi Santoso, Manajer TI) — data diri + ajukan cuti |
| `sari` | `sari123` | Pegawai (Sari Wulandari, Manajer Keuangan) — data diri + ajukan cuti |

## Fitur

- Login/logout, password ter-hash PBKDF2, session cookie HttpOnly, RBAC 2 peran
- Dashboard: pegawai aktif, total terdaftar, cuti menunggu, rata-rata masa
  kerja, pegawai per departemen, antrian cuti
- CRUD Pegawai (NIK unik 16 digit), Departemen, Jabatan
- Pengajuan cuti (tahunan/sakit/melahirkan/penting) dengan validasi kuota
  tahunan 12 hari — pengajuan melebihi sisa ditolak server; persetujuan
  mengecek ulang kuota
- Status resign bersifat terminal: tidak bisa kembali aktif, pengajuan cuti
  baru ditolak, cuti yang masih menunggu otomatis ditolak
- Riwayat jabatan & gaji tercatat otomatis setiap ada perubahan
- Pencarian pegawai (nama/NIK), filter departemen dan status, daftar
  berpaginasi (10 per halaman)
- Ekspor CSV daftar pegawai (admin)
- Audit log semua aksi penting
- Seed realistis Bahasa Indonesia: 4 departemen, 5 jabatan, 12 pegawai,
  5 pengajuan cuti, riwayat promosi

## Aturan Bisnis

- Kuota cuti tahunan **12 hari** per tahun kalender; hanya cuti `tahunan`
  yang `disetujui` yang memakan kuota (sakit/melahirkan/penting tidak).
- NIK harus 16 digit angka dan unik.
- Masa kerja = tahun penuh sejak tanggal masuk.
- Jumlah hari cuti dihitung inklusif (tanggal mulai dan selesai dihitung).

## Teknologi

Python 3.12 **standard library saja** (`http.server`, `sqlite3`, `hashlib`,
`hmac`, `secrets`, `csv`, `unittest`) + SQLite + frontend vanilla
HTML/CSS/JS yang diserve aplikasi yang sama. Tanpa `pip install`.

## Struktur

```
app.py          Server + API + halaman web (entrypoint)
schema.sql      DDL database ternormalisasi 3NF + index
seed.py         Data awal (akun demo, master, pegawai, cuti, riwayat)
tests/          Test unittest (login, NIK, cuti/kuota, status, RBAC, ekspor, dashboard)
docs/           01 SRS · 02 Analisis Sistem · 03 Arsitektur Database ·
                04 Analisis Data · 05 UI/UX · 06 Audit
Dockerfile      python:3.12-slim
```

## Test

```bash
python3 -m unittest discover -s tests -v
```

Hasil terakhir: **24 test, semua lulus** (detail di `docs/06-AUDIT.md`).

## Tampilan (teks)

```
SIPEGAWAI — Dashboard
[Kartu] Pegawai Aktif 10 · Total Terdaftar 12 · Cuti Menunggu 2 · Rata-rata Masa Kerja 5,0 tahun
[Panel] Pegawai per Departemen: TI 4 · Keuangan 3 · Operasional 3 · HRD 2
[Panel] Cuti Menunggu: Sari Wulandari 3 hari (21–23 Des) · Dewi Lestari 3 hari (28–30 Des)
[Panel] Data Saya (pegawai): Budi Santoso — Manajer TI · masa kerja 7 tahun · sisa cuti 9 hari
```

## API JSON

`/api/login`, `/api/me`, `/api/dashboard`, `/api/pegawai`,
`/api/pegawai-saya`, `/api/departemen`, `/api/jabatan`, `/api/cuti`,
`/api/cuti/{id}/setujui`, `/api/cuti/{id}/tolak`, `/api/riwayat/{pegawai_id}`,
`/api/audit`, `/api/export/pegawai.csv`

## Lisensi

MIT — lihat `LICENSE`.
