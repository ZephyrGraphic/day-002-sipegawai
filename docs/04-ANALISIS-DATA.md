# 04 — Analisis Data: SIPEGAWAI

## 1. KPI dashboard dan definisinya

| KPI | Definisi (perhitungan) | Sumber |
|---|---|---|
| Total pegawai aktif | `COUNT(pegawai WHERE status='aktif')` | `pegawai` |
| Total pegawai terdaftar | `COUNT(pegawai)` — termasuk cuti dan resign | `pegawai` |
| Cuti menunggu persetujuan | `COUNT(cuti WHERE status='menunggu')` | `cuti` |
| Rata-rata masa kerja | Rata-rata tahun penuh sejak `tanggal_masuk` pegawai aktif, dibulatkan 1 desimal | `pegawai` |
| Pegawai per departemen | Per departemen: jumlah aktif dan total (LEFT JOIN agar departemen kosong tetap tampil) | `departemen` + `pegawai` |
| Sisa kuota cuti (per pegawai) | `12 − SUM(jumlah_hari cuti tahunan disetujui pada tahun berjalan)` | `cuti` |
| Masa kerja (per pegawai) | Tahun penuh sejak `tanggal_masuk` | `pegawai` |

Semua KPI dihitung dari database saat request — tidak ada angka yang
disimpan terpisah, jadi tidak mungkin basi.

## 2. Insight dari data contoh (seed, 9 Desember 2026)

- **Komposisi:** 12 pegawai terdaftar; 10 aktif, 1 sedang cuti (Putri Ayu),
  1 resign (Lina Hartati). Rasio aktif 83%.
- **Per departemen:** TI paling besar (4 pegawai, semuanya aktif); Keuangan
  3 pegawai (2 aktif, 1 resign); HRD 2; Operasional 3 (2 aktif, 1 cuti).
  Tidak ada departemen kosong.
- **Masa kerja:** rata-rata pegawai aktif 5,0 tahun. Paling senior Andi
  Wijaya (8 tahun, masuk 2018); paling junior Fajar Nugroho (2 tahun).
  Distribusi ini wajar untuk perusahaan yang stabil — bukan tim baru.
- **Gaji:** tertinggi Rp25.000.000 (Direktur), terendah Rp5.800.000 (Staf
  Operasional). Rentang jabatan di tabel `jabatan` konsisten dengan gaji
  aktual (tidak ada gaji di luar rentang jabatan).
- **Cuti:** 5 pengajuan contoh — 2 disetujui, 2 menunggu, 1 ditolak.
  Antrian persetujuan: Sari Wulandari (3 hari, 21–23 Des) dan Dewi Lestari
  (3 hari, 28–30 Des) — keduanya cuti akhir tahun, perlu diproses sebelum
  libur. Budi Santoso sudah memakai 3 dari 12 hari kuota 2026 (sisa 9);
  Sari belum memakai kuota (sisa 12). Cuti sakit Agus (2 hari) tidak
  memakan kuota, sesuai aturan B-01.
- **Risiko terbaca:** dua pengajuan menunggu jatuh di minggu terakhir
  Desember — bila keduanya disetujui, Operasional dan Keuangan masing-masing
  kehilangan 1 orang di periode libur. HRD perlu memastikan tidak ada
  pengajuan lain yang menumpuk.

## 3. Kualitas data

- NIK semua 16 digit dan unik (ditegakkan UNIQUE + validasi format).
- Semua pegawai punya jabatan, departemen, dan tanggal masuk yang valid.
- Tidak ada gaji negatif atau di luar rentang jabatan.
- Cuti contoh konsisten: `jumlah_hari` sama dengan hitung inklusif
  tanggal mulai–selesai.
