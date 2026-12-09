# 01 — Spesifikasi Kebutuhan Perangkat Lunak (SRS): SIPEGAWAI

**Aplikasi:** SIPEGAWAI — Sistem Informasi Kepegawaian (HRIS)
**Hari ke-2 program 365 Aplikasi Enterprise · 9 Desember 2026**
**Stack:** Python 3.12 stdlib + SQLite + frontend vanilla (satu aplikasi)

## 1. Latar belakang & riset domain

HRIS (Human Resource Information System) adalah sistem yang mengelola seluruh
siklus hidup pegawai: rekrutmen dan pencatatan data, penempatan jabatan dan
departemen, pengelolaan cuti, riwayat jabatan dan gaji, sampai status keluar
(resign). Di perusahaan menengah Indonesia, proses ini masih sering berjalan
di spreadsheet terpisah: data pegawai di satu file, cuti di file lain, dan
persetujuan cuti lewat chat. Akibatnya: kuota cuti sulit dilacak (risiko
kelebihan hari), NIK ganda tidak ketahuan, riwayat promosi hilang, dan tidak
ada jejak audit siapa mengubah apa.

SIPEGAWAI menjawab masalah itu dalam satu aplikasi: satu sumber data pegawai,
kuota cuti tahunan yang ditegakkan server (bukan sekadar dihitung di layar),
persetujuan cuti berjenjang oleh HRD, dan audit log untuk setiap perubahan.

Aturan ketenagakerjaan yang dipakai sebagai acuan: cuti tahunan 12 hari kerja
per tahun setelah masa kerja 12 bulan (UU Ketenagakerjaan), NIK 16 digit
sebagai identitas unik pegawai, dan pemisahan peran antara staf HRD (admin)
dan pegawai biasa.

## 2. Tujuan

1. Satu sumber data pegawai yang konsisten (NIK unik, jabatan, departemen,
   tanggal masuk, status, gaji pokok).
2. Pengajuan dan persetujuan cuti yang tervalidasi kuota secara otomatis.
3. Riwayat jabatan dan gaji yang tidak bisa hilang saat data diubah.
4. Dashboard KPI yang menjawab pertanyaan manajemen dalam sekali lihat.
5. Jejak audit untuk semua aksi penting.

## 3. Aktor

| Aktor | Hak |
|---|---|
| **Admin HRD** (`admin`) | Semua hak: CRUD pegawai/departemen/jabatan, memproses cuti, ekspor CSV, melihat audit log, mengajukan cuti atas nama pegawai |
| **Pegawai** (`budi`, `sari`, …) | Melihat data dirinya + sisa cuti, mengajukan cuti untuk diri sendiri, melihat status pengajuannya. Tidak bisa melihat daftar pegawai, master data, audit log, atau memproses cuti |

Akun pegawai tertaut ke satu baris `pegawai` lewat `users.pegawai_id`; pemaksaan
ini ditegakkan di server, bukan di UI.

## 4. Kebutuhan fungsional

| ID | Kebutuhan |
|---|---|
| F-01 | Login/logout; password hash PBKDF2; session cookie HttpOnly |
| F-02 | CRUD pegawai: NIK 16 digit unik, nama, jabatan, departemen, tanggal masuk, status, gaji pokok, kontak |
| F-03 | CRUD departemen dan jabatan (kode unik, rentang gaji jabatan) |
| F-04 | Dashboard KPI: total pegawai aktif, total terdaftar, cuti menunggu, rata-rata masa kerja, pegawai per departemen, antrian cuti |
| F-05 | Pengajuan cuti (tahunan/sakit/melahirkan/penting) dengan hitung hari otomatis (inklusif) |
| F-06 | Validasi kuota: cuti tahunan ditolak bila melebihi sisa (12 − disetujui tahun berjalan) |
| F-07 | Persetujuan/penolakan cuti oleh admin; kuota dicek ulang saat persetujuan |
| F-08 | Status resign bersifat terminal; resign otomatis menolak cuti yang masih menunggu; pegawai resign tidak bisa mengajukan cuti |
| F-09 | Riwayat jabatan/gaji tercatat otomatis setiap ada perubahan jabatan atau gaji |
| F-10 | Pencarian pegawai (nama/NIK), filter departemen dan status, daftar berpaginasi |
| F-11 | Ekspor CSV daftar pegawai (admin) |
| F-12 | Audit log semua aksi penting (login, buat/ubah/hapus, ajukan dan proses cuti, seed) |

## 5. Aturan bisnis

- **B-01 Kuota cuti:** 12 hari/tahun kalender; hanya cuti jenis `tahunan`
  berstatus `disetujui` yang memakan kuota. Cuti sakit/melahirkan/penting
  tidak memakan kuota.
- **B-02 NIK unik:** NIK harus 16 digit angka dan tidak boleh duplikat.
- **B-03 Resign terminal:** status `resign` tidak bisa diubah kembali ke
  `aktif`/`cuti`; pengajuan cuti baru ditolak; cuti `menunggu` otomatis
  menjadi `ditolak` saat resign.
- **B-04 Masa kerja:** tahun penuh sejak `tanggal_masuk` sampai hari ini.
- **B-05 Jumlah hari cuti:** inklusif — tanggal mulai dan selesai dihitung.
- **B-06 Persetujuan ganda:** cuti yang sudah diproses tidak bisa diproses
  ulang; persetujuan mengecek ulang kuota karena cuti lain bisa disetujui
  lebih dulu.

## 6. Kebutuhan non-fungsional

- **Keamanan:** parameterized query selalu; tanpa `SELECT *`; tanpa
  interpolasi string ke SQL; session HttpOnly + SameSite=Lax; RBAC ditegakkan
  per endpoint.
- **Kinerja:** semua daftar memakai `LIMIT`/`OFFSET`; index pada kolom
  WHERE/JOIN (lihat `03-ARSITEKTUR-DATABASE.md`).
- **Kegunaan:** satu halaman, 4 tab (Dashboard, Pegawai, Cuti, Data Master);
  pesan error berbahasa Indonesia yang menyebut penyebab dan solusinya.
- **Portabilitas:** jalan dengan satu perintah `python3 app.py`, tanpa
  dependensi luar; Docker `python:3.12-slim`.

## 7. Use case utama

1. **Admin menambah pegawai baru** — isi NIK/nama/jabatan/departemen/tanggal
   masuk/gaji → server menolak bila NIK duplikat atau bukan 16 digit →
   riwayat jabatan awal tercatat.
2. **Pegawai mengajukan cuti tahunan** — pilih jenis dan tanggal → server
   menghitung hari dan menolak bila melebihi sisa kuota → status `menunggu`.
3. **Admin menyetujui cuti** — dari antrian dashboard atau tab Cuti →
   kuota dicek ulang → status `disetujui`, sisa kuota berkurang.
4. **Admin menandai pegawai resign** — status jadi `resign`, cuti yang masih
   menunggu otomatis ditolak, dan pegawai tidak bisa diajukan cuti lagi.
5. **Admin mengekspor CSV pegawai** — unduh daftar lengkap untuk laporan.

## 8. Di luar lingkup (versi ini)

Penggajian/payroll, absensi dan lembur, rekrutmen lowongan, penilaian kinerja,
notifikasi email, dan multi-perusahaan. Kandidat hari-hari berikutnya.
