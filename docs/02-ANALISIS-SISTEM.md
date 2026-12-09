# 02 — Analisis Sistem: SIPEGAWAI

## 1. Proses saat ini (as-is)

Di perusahaan menengah yang menjadi acuan, pengelolaan kepegawaian berjalan
sebagai berikut:

1. Data pegawai disimpan di spreadsheet HRD; NIK diketik manual, tidak ada
   validasi duplikat.
2. Pengajuan cuti ditulis di formulir kertas/chat, lalu HRD menghitung sisa
   kuota dengan melihat catatan tahun lalu — rawan salah hitung dan tidak
   ada jejak persetujuan.
3. Riwayat promosi dan kenaikan gaji dicatat di file terpisah; saat pegawai
   pindah jabatan, gaji lama sering tertimpa dan hilang.
4. Laporan jumlah pegawai per departemen dan cuti yang menunggu dibuat
   manual setiap kali pimpinan meminta — lambat dan tidak konsisten.
5. Tidak ada audit log: siapa mengubah gaji atau menghapus pegawai tidak
   bisa dilacak.

**Masalah utama:** data tersebar, validasi bergantung pada ketelitian manusia,
dan tidak ada jejak audit.

## 2. Proses usulan (to-be)

Satu aplikasi web, satu database SQLite:

| Proses | As-is | To-be (SIPEGAWAI) |
|---|---|---|
| Pendaftaran pegawai | Spreadsheet, NIK bebas duplikat | Form + API; NIK 16 digit unik ditegakkan DB dan server |
| Pengajuan cuti | Kertas/chat, hitung manual | Form; hari dihitung server; kuota dicek otomatis, ditolak bila kurang |
| Persetujuan cuti | Chat, tanpa jejak | Tombol Setujui/Tolak oleh admin; kuota dicek ulang; tercatat di audit log |
| Promosi / naik gaji | File terpisah, gaji lama tertimpa | Ubah jabatan/gaji lewat API; baris riwayat baru tercatat otomatis |
| Resign | Hapus dari spreadsheet | Status `resign` (terminal); cuti menunggu otomatis ditolak; data tetap tersimpan |
| Laporan | Dibuat manual per permintaan | Dashboard KPI real-time + ekspor CSV sekali klik |

## 3. Surface-area scan

| Dimensi | Temuan |
|---|---|
| **Sumber data** | Satu SQLite lokal (`sipegawai.db`); seed 12 pegawai, 4 departemen, 5 jabatan, 5 cuti. Tidak ada sumber eksternal. |
| **Komponen bersama** | Pola yang sama dengan day-001 (SIGUDANG): auth PBKDF2 + session HttpOnly, audit log, ekspor CSV, paginasi. |
| **Kesegaran data** | Dashboard dihitung dari DB saat request; tidak ada cache. Sisa cuti dihitung dari cuti `disetujui` tahun berjalan — selalu segar. |
| **Privasi** | Gaji pokok dan NIK hanya terlihat oleh admin; pegawai hanya melihat data dirinya. CSV pegawai hanya untuk admin. Password tidak pernah disimpan mentah (PBKDF2 + salt acak). |
| **Edge state — kosong** | Departemen tanpa pegawai tetap tampil dengan angka 0 (LEFT JOIN). Cuti menunggu kosong menampilkan "Tidak ada cuti menunggu persetujuan." |
| **Edge state — null** | Akun admin tidak punya `pegawai_id` (NULL) — dashboard tidak menampilkan panel "Data Saya" untuk admin. |
| **Edge state — tidak berhak** | Pegawai memanggil `/api/pegawai`, `/api/export/pegawai.csv`, `/api/audit`, atau proses cuti → 403. Pegawai memanggil `/api/cuti` hanya mendapat cutinya sendiri. |
| **Edge state — pertama kali** | DB kosong → skema dibuat dan seed otomatis; login demo langsung bisa dipakai. |
| **Edge state — konflik** | Dua pengajuan tahunan yang tumpang tindih kuota: yang disetujui lebih dulu memakan kuota; yang kedua dicek ulang kuotanya saat persetujuan dan ditolak bila kurang. |
| **Edge state — tanggal** | `tanggal_selesai < tanggal_mulai` ditolak; cuti lintas tahun memakai tahun tanggal mulai untuk kuota. |

## 4. Risiko proses

- **Kuota lintas tahun:** cuti Desember–Januari dihitung penuh ke tahun
  tanggal mulai (keputusan sadar, didokumentasikan; bukan bug).
- **NIK palsu:** format 16 digit dicek, tetapi kebenaran NIK terhadap
  Dukcapil tidak diverifikasi — di luar lingkup aplikasi ini.
- **Satu admin tunggal:** belum ada peran HRD berjenjang (mis. atasan
  langsung menyetujui dulu); persetujuan hanya satu tingkat oleh admin.
