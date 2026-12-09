# 05 — UI/UX: SIPEGAWAI

Mengikuti skill `enterprise-ui` dan `ui-ux-audit`: satu sistem visual untuk
seluruh aplikasi (palet yang sama dengan SIGUDANG hari-1, aksen hijau tua
sebagai pembeda domain SDM), tugas memimpin layout, dan semua keadaan
(kosong, tanpa hasil, error, tanpa izin) dirancang — bukan dibiarkan.

## 1. Persona

- **Ratna, staf HRD (admin).** Memakai aplikasi setiap hari kerja. Tugasnya:
  menambah pegawai baru, memproses antrian cuti, dan mengekspor daftar
  pegawai untuk laporan. Ia butuh antrian cuti terlihat dalam sekali lihat
  dan tombol Setujui/Tolak yang tidak bisa salah tekan.
- **Budi, pegawai TI.** Membuka aplikasi sesekali untuk mengajukan cuti dan
  mengecek sisa kuota. Ia tidak boleh melihat gaji rekan atau daftar pegawai.
  Ia butuh sisa kuotanya terlihat sebelum mengisi formulir.

## 2. Hierarki dashboard

1. **Kartu KPI** (4 kartu): Pegawai Aktif, Total Terdaftar, Cuti Menunggu,
   Rata-rata Masa Kerja — angka besar, label kecil.
2. **Panel "Data Saya"** (hanya untuk pegawai): nama, jabatan, departemen,
   masa kerja, dan sisa kuota cuti tahun berjalan dalam satu kalimat.
3. **Pegawai per Departemen** — tabel ringkas aktif/total.
4. **Cuti Menunggu Persetujuan** — tabel antrian dengan periode dan alasan.

## 3. Palet dan tipografi

- Aksen: hijau tua `#14532d` (header, tombol utama), hijau `#1b7a43`.
- Netral: latar `#f4f6f5`, teks `#1c2733`, teks redup `#68707d`,
  garis `#dde3e8`.
- Status selalu warna + teks: badge `aktif/dis­etujui` hijau,
  `cuti/menunggu` kuning, `resign/ditolak` merah.
- Font: system stack (Segoe UI, system-ui); 14px isi tabel; angka gaji
  memakai pemisah ribuan `id-ID` dan rata kanan.

## 4. Alur layar

Satu halaman, 4 tab: **Dashboard → Pegawai → Cuti → Data Master**.
Tab Data Master disembunyikan untuk pegawai. Tab Pegawai menampilkan tabel
berpaginasi (10 baris) + form tambah (admin) + panel riwayat jabatan.
Tab Cuti menampilkan form pengajuan + tabel pengajuan dengan tombol proses
(admin, hanya untuk status `menunggu`).

## 5. Keadaan (states)

| Keadaan | Perlakuan |
|---|---|
| Belum ada cuti menunggu | Baris "Tidak ada cuti menunggu persetujuan." |
| Pencarian tanpa hasil | Baris "Tidak ada pegawai yang cocok." |
| Departemen kosong | Tetap tampil dengan angka 0 (LEFT JOIN) |
| Error validasi | Pesan merah di bawah form, menyebut penyebab dan angka ("sisa 9 hari, diminta 10 hari") |
| Tanpa izin (403) | Pesan "Akses ditolak: hanya admin HRD …" |
| Belum login (401) | Form login; halaman aplikasi tersembunyi |
| Aksi destruktif (Resign/Hapus) | `confirm()` yang menyebut nama pegawai dan konsekuensinya |

## 6. Hasil audit UI/UX sendiri (quick review)

- **Ditemukan, diperbaiki:** tidak ada. Layout memakai satu token block,
  radius 6–10px konsisten, tombol satu tinggi, status tidak mengandalkan
  warna saja (badge berteks).
- **Diketahui belum diuji:** render visual di browser (tidak ada screenshot
  dalam run ini — lihat `06-AUDIT.md`); keyboard-only walk belum dilakukan;
  tampilan di lebar ponsel 360px belum diverifikasi (tabel lebar memakai
  scroll horizontal alami). Ketiganya dicatat sebagai sisa risiko, bukan
  diklaim lolos.
