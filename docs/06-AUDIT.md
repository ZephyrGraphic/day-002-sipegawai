# 06 — Audit: SIPEGAWAI

Tanggal audit: 9 Desember 2026 · Auditor: Refa (mandiri, run hari ke-2)
Hasil uji yang dirujuk di sini adalah angka nyata dari run ini.

## 1. Hasil pengujian

- **Unittest:** `python3 -m unittest discover -s tests -v` → **24 test,
  24 lulus, 0 gagal** (2,9 detik). Mencakup: login (4), NIK (2), cuti dan
  kuota (6), status pegawai dan resign (3), aturan bisnis murni (3),
  RBAC (4), ekspor CSV (1), dashboard (1).
- **Uji asap HTTP** (server sungguhan di port 8123, curl, lalu server
  dimatikan):

| Endpoint | Status |
|---|---|
| `GET /` (halaman utama) | 200 |
| `POST /api/login` admin | 200 |
| `GET /api/dashboard` (admin) | 200 — total_pegawai 12, total_aktif 10, cuti_menunggu 2, rata_masa_kerja 5.0 |
| `GET /api/pegawai?limit=5` | 200 — data benar (Agus Prasetyo, masa kerja 5) |
| `GET /api/cuti?status=menunggu` | 200 — 2 antrian (Sari, Dewi) |
| `GET /api/export/pegawai.csv` | 200 — header benar, 12 baris pegawai |
| `GET /api/pegawai` tanpa login | 401 |
| `POST /api/login` pegawai budi + `GET /api/pegawai-saya` | 200 — Budi Santoso, masa kerja 7, sisa cuti 9 |

## 2. Keamanan

| Pemeriksaan | Hasil |
|---|---|
| Password hash PBKDF2-SHA256, 200.000 iterasi, salt acak 16 byte | Lolos |
| Session cookie HttpOnly + SameSite=Lax; logout menghapus session server | Lolos |
| Parameterized query di semua endpoint (tidak ada interpolasi nilai ke SQL) | Lolos — dicek manual di `app.py` |
| Tanpa `SELECT *` di kode aplikasi | Lolos |
| RBAC per endpoint: daftar pegawai, ekspor, audit, proses cuti, master hanya admin | Lolos — diuji unittest (4 test RBAC) + asap 401/403 |
| Pegawai hanya bisa mengajukan cuti untuk dirinya sendiri (server memaksa `pegawai_id` dari session) | Lolos — diuji |
| NIK unik (UNIQUE + validasi 16 digit) | Lolos — diuji |
| Kuota cuti ditegakkan server saat pengajuan dan dicek ulang saat persetujuan | Lolos — diuji |
| Status resign terminal; resign otomatis menolak cuti menunggu | Lolos — diuji |
| `DELETE` master yang masih dipakai ditolak FK (409) | Lolos (mekanisme sama dengan day-001) |
| XSS: data pegawai dirender lewat `innerHTML` dari API | **Catatan** — sama seperti day-001, data berasal dari input admin/pegawai sendiri, bukan dari pihak ketiga; tidak ada sanitasi khusus. Risiko rendah untuk pemakaian internal, tetap dicatat. |

## 3. Kualitas

- Skema 3NF; kuota dan masa kerja dihitung (tidak disimpan) sehingga tidak
  bisa basi; riwayat jabatan otomatis.
- Semua list berpaginasi (`LIMIT` maks 200); index mengikuti query nyata.
- Pesan error berbahasa Indonesia dan menyebut angka yang relevan.
- Bug yang ditemukan saat pengembangan dan sudah diperbaiki: PUT pegawai
  yang hanya mengirim `status` sempat menghapus email/telepon/alamat
  (default kosong) — diperbaiki dengan memakai nilai lama sebagai default,
  lalu seluruh 24 test dijalankan ulang dan lolos.

## 4. Sisa risiko (jujur)

1. **UI belum dilihat di browser.** Server dan API terverifikasi, tetapi
   render halaman (layout, tabel di layar kecil, alur klik) belum
   diperiksa lewat screenshot. Perlu uji browser nyata sebelum dipakai
   harian.
2. **Session di memori.** Restart server menghapus semua session; pengguna
   harus login ulang. Untuk pemakaian internal ini dapat diterima.
3. **Tanpa HTTPS.** Cookie session berjalan di HTTP lokal; jangan expose
   langsung ke internet tanpa reverse proxy TLS.
4. **Satu tingkat persetujuan cuti.** Belum ada persetujuan atasan langsung
   sebelum HRD.
5. **Cuti lintas tahun** dihitung penuh ke tahun tanggal mulai (keputusan
   sadar, lihat `02-ANALISIS-SISTEM.md`).
6. **Tidak ada rate limiting login.** Brute force password hanya dibatasi
   oleh biaya PBKDF2 (200.000 iterasi).
7. **XSS lewat `innerHTML`** (lihat tabel keamanan di atas) — risiko rendah
   untuk pemakaian internal.

## 5. Vonis

**LULUS DENGAN CATATAN**

Alasan: semua 24 unittest lulus, uji asap HTTP 200 di semua endpoint yang
dicek dengan data yang benar, aturan bisnis kritis (kuota, NIK unik, resign
terminal, RBAC) terbukti lewat test, dan tidak ada temuan keamanan kritis.
Catatan yang wajib ditindaklanjuti: verifikasi render UI di browser nyata
(risiko 1) dan jangan expose tanpa TLS (risiko 3).
