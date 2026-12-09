#!/usr/bin/env python3
"""SIPEGAWAI — Sistem Informasi Kepegawaian (HRIS) Enterprise.
Python 3.12 standard library saja: http.server + sqlite3.
Jalankan: python3 app.py  (PORT env, default 8000; SIPEGAWAI_DB env untuk path DB)

Aturan bisnis inti:
- Kuota cuti tahunan 12 hari per tahun kalender (hanya cuti 'tahunan' yang
  disetujui yang memakan kuota). Pengajuan melebihi sisa ditolak server.
- NIK unik. Status 'resign' bersifat terminal: tidak bisa kembali aktif,
  pengajuan cuti baru ditolak, dan cuti yang masih menunggu otomatis ditolak.
- Masa kerja = tahun penuh sejak tanggal_masuk.
"""
import csv
import datetime
import hashlib
import hmac
import io
import json
import os
import secrets
import sqlite3
import threading
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("SIPEGAWAI_DB", os.path.join(BASE, "sipegawai.db"))
PBKDF2_ITER = 200_000
KUOTA_CUTI_TAHUNAN = 12
SESSIONS = {}  # token -> user dict
LOCK = threading.Lock()


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITER)
    return dk.hex(), salt


def verify_password(password, stored_hash, salt):
    dk, _ = hash_password(password, salt)
    return hmac.compare_digest(dk, stored_hash)


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    from seed import seed
    conn = connect()
    with open(os.path.join(BASE, "schema.sql"), encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
    n = conn.execute("SELECT COUNT(id) AS c FROM users").fetchone()["c"]
    conn.close()
    if n == 0:
        seed(DB_PATH)


def audit(conn, user_id, aksi, entitas, entitas_id=None, detail=""):
    conn.execute(
        "INSERT INTO audit_log (user_id, aksi, entitas, entitas_id, detail) VALUES (?,?,?,?,?)",
        (user_id, aksi, entitas, entitas_id, detail),
    )


# ---------------------------------------------------------------- aturan bisnis
def hitung_hari(mulai, selesai):
    """Jumlah hari kalender inklusif antara dua tanggal ISO (YYYY-MM-DD)."""
    d1 = datetime.date.fromisoformat(mulai)
    d2 = datetime.date.fromisoformat(selesai)
    return (d2 - d1).days + 1


def masa_kerja_tahun(tanggal_masuk, hari_ini=None):
    """Tahun penuh sejak tanggal masuk sampai hari ini."""
    masuk = datetime.date.fromisoformat(tanggal_masuk)
    hari_ini = hari_ini or datetime.date.today()
    tahun = hari_ini.year - masuk.year
    if (hari_ini.month, hari_ini.day) < (masuk.month, masuk.day):
        tahun -= 1
    return max(tahun, 0)


def cuti_terpakai(conn, pegawai_id, tahun):
    """Hari cuti tahunan yang sudah disetujui pada tahun kalender tertentu."""
    row = conn.execute(
        "SELECT COALESCE(SUM(jumlah_hari),0) AS c FROM cuti "
        "WHERE pegawai_id=? AND jenis='tahunan' AND status='disetujui' "
        "AND substr(tanggal_mulai,1,4)=?",
        (pegawai_id, str(tahun))).fetchone()
    return row["c"]


def sisa_cuti(conn, pegawai_id, tahun=None):
    tahun = tahun or datetime.date.today().year
    return KUOTA_CUTI_TAHUNAN - cuti_terpakai(conn, pegawai_id, tahun)


# ---------------------------------------------------------------- seed import guard
try:
    init_db()
except Exception as e:  # DB akan di-init lagi saat server start
    print("init_db tertunda:", e)


HTML = r"""<!DOCTYPE html>
<html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SIPEGAWAI — Sistem Informasi Kepegawaian</title>
<style>
:root{--hijau:#14532d;--hijau2:#1b7a43;--abu:#f4f6f5;--teks:#1c2733;--muted:#68707d;--merah:#c0392b;--kuning:#8a6d00;--garis:#dde3e8}
*{box-sizing:border-box}body{margin:0;font-family:Segoe UI,system-ui,sans-serif;background:var(--abu);color:var(--teks)}
header{background:var(--hijau);color:#fff;padding:14px 22px;display:flex;justify-content:space-between;align-items:center}
header h1{font-size:19px;margin:0;letter-spacing:.5px}header small{opacity:.85}
button{background:var(--hijau2);color:#fff;border:0;padding:8px 14px;border-radius:6px;cursor:pointer;font-size:14px}
button.bahaya{background:var(--merah)}button.sekunder{background:#fff;color:var(--hijau);border:1px solid var(--garis)}
main{max-width:1180px;margin:0 auto;padding:20px}
.kartu-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;margin-bottom:18px}
.kartu{background:#fff;border:1px solid var(--garis);border-radius:10px;padding:16px}
.kartu .angka{font-size:28px;font-weight:700;color:var(--hijau)} .kartu .label{color:var(--muted);font-size:13px}
.panel{background:#fff;border:1px solid var(--garis);border-radius:10px;padding:16px;margin-bottom:18px}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{padding:8px;border-bottom:1px solid var(--garis);text-align:left}
th{background:#eef3f0}td.angka,th.angka{text-align:right;font-variant-numeric:tabular-nums}
input,select{padding:8px;border:1px solid var(--garis);border-radius:6px;font-size:14px}
.bar{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;align-items:center}
.peringatan{color:var(--merah);font-weight:600}.ok{color:var(--hijau2)}.kuning{color:var(--kuning);font-weight:600}
#login{max-width:380px;margin:9vh auto;background:#fff;padding:28px;border-radius:12px;border:1px solid var(--garis)}
#login input{width:100%;margin-bottom:12px}#login button{width:100%}
.pesan{min-height:20px;color:var(--merah);font-size:14px}.sembunyi{display:none}
nav{display:flex;gap:8px;margin-bottom:16px;flex-wrap:wrap}nav button{background:#fff;color:var(--hijau);border:1px solid var(--garis)}nav button.aktif{background:var(--hijau);color:#fff}
.badge{display:inline-block;padding:2px 8px;border-radius:10px;font-size:12px;font-weight:600}
.b-aktif{background:#dcf2e3;color:#14532d}.b-cuti{background:#fdf0c3;color:#8a6d00}.b-resign{background:#f8d7d3;color:#8a1f14}
.b-menunggu{background:#fdf0c3;color:#8a6d00}.b-disetujui{background:#dcf2e3;color:#14532d}.b-ditolak{background:#f8d7d3;color:#8a1f14}
</style></head><body>
<div id="login">
  <h2 style="color:var(--hijau);margin-top:0">SIPEGAWAI</h2>
  <p style="color:var(--muted)">Sistem Informasi Kepegawaian (HRIS) Enterprise</p>
  <div class="pesan" id="pesan-login"></div>
  <input id="u" placeholder="Username" autocomplete="username">
  <input id="p" type="password" placeholder="Password" autocomplete="current-password">
  <button onclick="login()">Masuk</button>
  <p style="font-size:13px;color:var(--muted)">Demo: admin/admin123 (HRD) &middot; budi/budi123 &middot; sari/sari123 (pegawai)</p>
</div>
<div id="app" class="sembunyi">
<header><div><h1>SIPEGAWAI</h1><small>Sistem Informasi Kepegawaian (HRIS) Enterprise</small></div>
<div><span id="siapa"></span> <button class="sekunder" onclick="logout()">Keluar</button></div></header>
<main>
<nav id="nav">
 <button data-tab="dashboard" class="aktif" onclick="tab('dashboard')">Dashboard</button>
 <button data-tab="pegawai" onclick="tab('pegawai')">Pegawai</button>
 <button data-tab="cuti" onclick="tab('cuti')">Cuti</button>
 <button data-tab="master" onclick="tab('master')">Data Master</button>
</nav>
<section id="tab-dashboard">
 <div class="kartu-grid" id="kartu-admin">
  <div class="kartu"><div class="angka" id="d-aktif">-</div><div class="label">Pegawai Aktif</div></div>
  <div class="kartu"><div class="angka" id="d-total">-</div><div class="label">Total Pegawai Terdaftar</div></div>
  <div class="kartu"><div class="angka" id="d-menunggu">-</div><div class="label">Cuti Menunggu Persetujuan</div></div>
  <div class="kartu"><div class="angka" id="d-masakerja">-</div><div class="label">Rata-rata Masa Kerja (tahun)</div></div>
 </div>
 <div class="panel" id="panel-saya"><h3>Data Saya</h3><div id="profil-saya"></div></div>
 <div class="panel"><h3>Pegawai per Departemen</h3><table><thead><tr><th>Departemen</th><th class="angka">Aktif</th><th class="angka">Total</th></tr></thead><tbody id="d-dept"></tbody></table></div>
 <div class="panel"><h3>Cuti Menunggu Persetujuan</h3><table><thead><tr><th>Pegawai</th><th>Jenis</th><th>Periode</th><th class="angka">Hari</th><th>Alasan</th></tr></thead><tbody id="d-antri"></tbody></table></div>
</section>
<section id="tab-pegawai" class="sembunyi">
 <div class="panel"><div class="bar">
   <input id="cari" placeholder="Cari nama / NIK..." oninput="muatPegawai()">
   <select id="fdept" onchange="muatPegawai()"><option value="">Semua Departemen</option></select>
   <select id="fstatus" onchange="muatPegawai()"><option value="">Semua Status</option><option value="aktif">Aktif</option><option value="cuti">Cuti</option><option value="resign">Resign</option></select>
   <button onclick="unduh('/api/export/pegawai.csv')">Ekspor CSV Pegawai</button>
   <span id="info-halaman" style="color:var(--muted);font-size:13px"></span>
 </div>
 <table><thead><tr><th>NIK</th><th>Nama</th><th>Jabatan</th><th>Departemen</th><th>Masuk</th><th class="angka">Masa Kerja</th><th class="angka">Gaji Pokok</th><th>Status</th><th>Aksi</th></tr></thead><tbody id="tabel-pegawai"></tbody></table>
 <div class="bar" style="margin-top:12px"><button class="sekunder" onclick="halaman(-1)">Sebelumnya</button><button class="sekunder" onclick="halaman(1)">Berikutnya</button></div></div>
 <div class="panel" id="panel-tambah-pegawai"><h3>Tambah Pegawai</h3><div class="bar">
   <input id="np-nik" placeholder="NIK (16 digit)" maxlength="16"><input id="np-nama" placeholder="Nama lengkap">
   <select id="np-jab"></select><select id="np-dept"></select>
   <input id="np-tgl" type="date" title="Tanggal masuk">
   <input id="np-gaji" type="number" placeholder="Gaji pokok" min="0">
   <input id="np-email" placeholder="Email">
   <button onclick="tambahPegawai()">Simpan</button></div><div class="pesan" id="pesan-pegawai"></div></div>
 <div class="panel"><h3>Riwayat Jabatan &amp; Gaji</h3><div class="bar"><select id="rw-peg"></select><button onclick="muatRiwayat()">Lihat Riwayat</button></div>
 <table><thead><tr><th>Berlaku Sejak</th><th>Jabatan</th><th class="angka">Gaji Pokok</th><th>Keterangan</th></tr></thead><tbody id="tabel-riwayat"></tbody></table></div>
</section>
<section id="tab-cuti" class="sembunyi">
 <div class="panel"><h3>Ajukan Cuti</h3><div class="bar">
   <select id="ac-peg" class="sembunyi"></select>
   <select id="ac-jenis"><option value="tahunan">Tahunan</option><option value="sakit">Sakit</option><option value="melahirkan">Melahirkan</option><option value="penting">Keperluan Penting</option></select>
   <input id="ac-mulai" type="date"><input id="ac-selesai" type="date">
   <input id="ac-alasan" placeholder="Alasan cuti">
   <button onclick="ajukanCuti()">Ajukan</button></div>
 <div class="pesan" id="pesan-cuti"></div>
 <p style="font-size:13px;color:var(--muted)">Kuota cuti tahunan: 12 hari per tahun kalender. Pengajuan tahunan yang melebihi sisa kuota ditolak otomatis.</p></div>
 <div class="panel"><h3>Daftar Pengajuan Cuti</h3><div class="bar"><select id="fcuti" onchange="muatCuti()"><option value="">Semua Status</option><option value="menunggu">Menunggu</option><option value="disetujui">Disetujui</option><option value="ditolak">Ditolak</option></select></div>
 <table><thead><tr><th>Pegawai</th><th>Jenis</th><th>Periode</th><th class="angka">Hari</th><th>Status</th><th>Alasan</th><th>Aksi</th></tr></thead><tbody id="tabel-cuti"></tbody></table></div>
</section>
<section id="tab-master" class="sembunyi">
 <div class="panel"><h3>Departemen</h3><div class="bar"><input id="md-kode" placeholder="Kode"><input id="md-nama" placeholder="Nama departemen"><input id="md-lokasi" placeholder="Lokasi"><button onclick="tambahMaster('departemen')">Tambah</button></div><table><thead><tr><th>Kode</th><th>Nama</th><th>Lokasi</th><th>Aksi</th></tr></thead><tbody id="tabel-dept"></tbody></table></div>
 <div class="panel"><h3>Jabatan</h3><div class="bar"><input id="mj-kode" placeholder="Kode"><input id="mj-nama" placeholder="Nama jabatan"><input id="mj-min" type="number" placeholder="Gaji min" min="0"><input id="mj-max" type="number" placeholder="Gaji max" min="0"><button onclick="tambahMaster('jabatan')">Tambah</button></div><table><thead><tr><th>Kode</th><th>Nama</th><th class="angka">Gaji Min</th><th class="angka">Gaji Max</th><th>Aksi</th></tr></thead><tbody id="tabel-jab"></tbody></table></div>
 <div class="panel"><h3>Audit Log</h3><table><thead><tr><th>Waktu</th><th>Pengguna</th><th>Aksi</th><th>Entitas</th><th>Detail</th></tr></thead><tbody id="tabel-audit"></tbody></table></div>
 <div class="pesan" id="pesan-master"></div>
</section>
</main></div>
<script>
let SAYA=null, OFFSET=0; const LIMIT=10;
async function api(m,u,b){const r=await fetch(u,{method:m,headers:{'Content-Type':'application/json'},body:b?JSON.stringify(b):undefined});const d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.error||('HTTP '+r.status));return d;}
const $=id=>document.getElementById(id);
const rp=n=>'Rp '+Number(n).toLocaleString('id-ID');
const badge=s=>`<span class="badge b-${s}">${s}</span>`;
async function login(){try{const d=await api('POST','/api/login',{username:$('u').value,password:$('p').value});SAYA=d.user;mulai();}catch(e){$('pesan-login').textContent=e.message;}}
async function logout(){await api('POST','/api/logout');location.reload();}
function tab(t){document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('aktif',b.dataset.tab===t));['dashboard','pegawai','cuti','master'].forEach(x=>$('tab-'+x).classList.toggle('sembunyi',x!==t));if(t==='dashboard')muatDashboard();if(t==='pegawai')muatPegawai();if(t==='cuti')muatCuti();if(t==='master')muatMaster();}
function unduh(u){location.href=u;}
async function mulai(){$('login').classList.add('sembunyi');$('app').classList.remove('sembunyi');$('siapa').textContent=SAYA.nama+' ('+(SAYA.peran==='admin'?'Admin HRD':'Pegawai')+')';
 if(SAYA.peran!=='admin'){document.querySelector('button[data-tab="master"]').style.display='none';$('panel-tambah-pegawai').style.display='none';$('ac-peg').classList.add('sembunyi');}
 await muatReferensi();muatDashboard();}
async function muatReferensi(){
 const [d,j]=await Promise.all([api('GET','/api/departemen'),api('GET','/api/jabatan')]);
 const opt=(el,items,txt)=>{el.innerHTML=items.map(i=>`<option value="${i.id}">${txt(i)}</option>`).join('');};
 opt($('fdept'),[{id:'',nama:'Semua Departemen'},...d.data],i=>i.nama);
 opt($('np-dept'),d.data,i=>i.nama); opt($('np-jab'),j.data,i=>i.nama);
 opt($('mj-kode'),[],()=>{});
 window._d=d.data;window._j=j.data;
 const p=await api('GET','/api/pegawai?limit=100');
 opt($('rw-peg'),p.data,i=>i.nama); opt($('ac-peg'),p.data,i=>i.nama);
}
async function muatDashboard(){const d=await api('GET','/api/dashboard');
 $('d-aktif').textContent=d.total_aktif;$('d-total').textContent=d.total_pegawai;$('d-menunggu').textContent=d.cuti_menunggu;$('d-masakerja').textContent=d.rata_masa_kerja;
 $('d-dept').innerHTML=d.per_departemen.map(r=>`<tr><td>${r.nama}</td><td class="angka">${r.aktif}</td><td class="angka">${r.total}</td></tr>`).join('');
 $('d-antri').innerHTML=d.antrian_cuti.map(r=>`<tr><td>${r.nama}</td><td>${r.jenis}</td><td>${r.tanggal_mulai} s.d. ${r.tanggal_selesai}</td><td class="angka">${r.jumlah_hari}</td><td>${r.alasan||''}</td></tr>`).join('')||'<tr><td colspan="5" class="ok">Tidak ada cuti menunggu persetujuan.</td></tr>';
 if(d.saya){$('profil-saya').innerHTML=`<p><b>${d.saya.nama}</b> — ${d.saya.jabatan} · ${d.saya.departemen} · masuk ${d.saya.tanggal_masuk} · masa kerja ${d.saya.masa_kerja} tahun · status ${badge(d.saya.status)}</p><p>Sisa kuota cuti tahunan ${new Date().getFullYear()}: <b>${d.saya.sisa_cuti} hari</b> dari 12 hari.</p>`;}
 else{$('panel-saya').style.display='none';}
}
async function muatPegawai(){const q=encodeURIComponent($('cari').value||'');
 const d=await api('GET',`/api/pegawai?q=${q}&departemen_id=${$('fdept').value}&status=${$('fstatus').value}&limit=${LIMIT}&offset=${OFFSET}`);
 $('tabel-pegawai').innerHTML=d.data.map(r=>`<tr><td>${r.nik}</td><td>${r.nama}</td><td>${r.jabatan}</td><td>${r.departemen}</td><td>${r.tanggal_masuk}</td><td class="angka">${r.masa_kerja}</td><td class="angka">${rp(r.gaji_pokok)}</td><td>${badge(r.status)}</td><td>${SAYA.peran==='admin'?`<button class="bahaya" onclick="resign(${r.id},'${r.nama}')">Resign</button>`:''}</td></tr>`).join('')||'<tr><td colspan="9">Tidak ada pegawai yang cocok.</td></tr>';
 $('info-halaman').textContent=`Menampilkan ${d.data.length} dari ${d.total} pegawai (halaman ${Math.floor(OFFSET/LIMIT)+1})`;
}
function halaman(a){OFFSET=Math.max(0,OFFSET+a*LIMIT);muatPegawai();}
async function tambahPegawai(){try{await api('POST','/api/pegawai',{nik:$('np-nik').value,nama:$('np-nama').value,jabatan_id:+$('np-jab').value,departemen_id:+$('np-dept').value,tanggal_masuk:$('np-tgl').value,gaji_pokok:+$('np-gaji').value,email:$('np-email').value});$('pesan-pegawai').textContent='';muatPegawai();muatReferensi();}catch(e){$('pesan-pegawai').textContent=e.message;}}
async function resign(id,nama){if(!confirm('Tandai '+nama+' sebagai resign? Cuti yang masih menunggu akan otomatis ditolak.'))return;try{await api('PUT','/api/pegawai/'+id,{status:'resign'});muatPegawai();}catch(e){alert(e.message);}}
async function muatRiwayat(){const d=await api('GET','/api/riwayat/'+$('rw-peg').value);
 $('tabel-riwayat').innerHTML=d.data.map(r=>`<tr><td>${r.tanggal_berlaku}</td><td>${r.jabatan}</td><td class="angka">${rp(r.gaji_pokok)}</td><td>${r.keterangan||''}</td></tr>`).join('')||'<tr><td colspan="4">Belum ada riwayat.</td></tr>';}
async function ajukanCuti(){try{const b={jenis:$('ac-jenis').value,tanggal_mulai:$('ac-mulai').value,tanggal_selesai:$('ac-selesai').value,alasan:$('ac-alasan').value};if(SAYA.peran==='admin'&&$('ac-peg').value)b.pegawai_id=+$('ac-peg').value;await api('POST','/api/cuti',b);$('pesan-cuti').textContent='';$('pesan-cuti').className='pesan ok';$('pesan-cuti').textContent='Pengajuan cuti berhasil dikirim.';muatCuti();}catch(e){$('pesan-cuti').className='pesan';$('pesan-cuti').textContent=e.message;}}
async function muatCuti(){const d=await api('GET','/api/cuti?status='+$('fcuti').value);
 $('tabel-cuti').innerHTML=d.data.map(r=>`<tr><td>${r.nama}</td><td>${r.jenis}</td><td>${r.tanggal_mulai} s.d. ${r.tanggal_selesai}</td><td class="angka">${r.jumlah_hari}</td><td>${badge(r.status)}</td><td>${r.alasan||''}</td><td>${SAYA.peran==='admin'&&r.status==='menunggu'?`<button onclick="prosesCuti(${r.id},'setujui')">Setujui</button> <button class="bahaya" onclick="prosesCuti(${r.id},'tolak')">Tolak</button>`:''}</td></tr>`).join('')||'<tr><td colspan="7">Belum ada pengajuan cuti.</td></tr>';}
async function prosesCuti(id,aksi){try{await api('POST','/api/cuti/'+id+'/'+aksi);muatCuti();muatDashboard();}catch(e){alert(e.message);}}
async function muatMaster(){
 const [d,j,a]=await Promise.all([api('GET','/api/departemen'),api('GET','/api/jabatan'),api('GET','/api/audit?limit=50')]);
 const del=(e,id)=>SAYA.peran==='admin'?`<button class="bahaya" onclick="hapus('${e}',${id},muatMaster)">Hapus</button>`:'';
 $('tabel-dept').innerHTML=d.data.map(r=>`<tr><td>${r.kode}</td><td>${r.nama}</td><td>${r.lokasi}</td><td>${del('departemen',r.id)}</td></tr>`).join('');
 $('tabel-jab').innerHTML=j.data.map(r=>`<tr><td>${r.kode}</td><td>${r.nama}</td><td class="angka">${rp(r.gaji_min)}</td><td class="angka">${rp(r.gaji_max)}</td><td>${del('jabatan',r.id)}</td></tr>`).join('');
 $('tabel-audit').innerHTML=a.data.map(r=>`<tr><td>${r.dibuat_pada}</td><td>${r.pengguna||'-'}</td><td>${r.aksi}</td><td>${r.entitas}</td><td>${r.detail||''}</td></tr>`).join('');
}
async function tambahMaster(e){try{
 if(e==='departemen')await api('POST','/api/departemen',{kode:$('md-kode').value,nama:$('md-nama').value,lokasi:$('md-lokasi').value});
 if(e==='jabatan')await api('POST','/api/jabatan',{kode:$('mj-kode').value,nama:$('mj-nama').value,gaji_min:+$('mj-min').value||0,gaji_max:+$('mj-max').value||0});
 $('pesan-master').textContent='';muatMaster();muatReferensi();}catch(x){$('pesan-master').textContent=x.message;}}
async function hapus(e,id,cb){if(!confirm('Hapus data ini?'))return;try{await api('DELETE','/api/'+e+'/'+id);cb();}catch(x){alert(x.message);}}
(async()=>{try{const d=await api('GET','/api/me');SAYA=d.user;mulai();}catch(e){}})();
</script></body></html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    # ---------- util ----------
    def kirim_json(self, obj, status=200, cookie=None):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def kirim_teks(self, teks, status=200, ctype="text/html; charset=utf-8", nama_file=None):
        body = teks.encode() if isinstance(teks, str) else teks
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if nama_file:
            self.send_header("Content-Disposition", f'attachment; filename="{nama_file}"')
        self.end_headers()
        self.wfile.write(body)

    def baca_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n == 0:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode())
        except Exception:
            return {}

    def user_saat_ini(self):
        ck = SimpleCookie(self.headers.get("Cookie") or "")
        if "sipegawai_session" in ck:
            with LOCK:
                return SESSIONS.get(ck["sipegawai_session"].value)
        return None

    def wajib_login(self):
        u = self.user_saat_ini()
        if not u:
            self.kirim_json({"error": "Belum login. Silakan masuk dulu."}, 401)
        return u

    def wajib_admin(self):
        u = self.wajib_login()
        if u and u["peran"] != "admin":
            self.kirim_json({"error": "Akses ditolak: hanya admin HRD yang boleh melakukan ini."}, 403)
            return None
        return u

    # ---------- routing ----------
    def do_GET(self):
        p = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(p.query).items()}
        path = p.path
        if path in ("/", "/index.html"):
            return self.kirim_teks(HTML)
        if path == "/api/me":
            u = self.wajib_login()
            if u:
                return self.kirim_json({"user": u})
            return
        if not path.startswith("/api/"):
            return self.kirim_json({"error": "Tidak ditemukan."}, 404)
        u = self.wajib_login()
        if not u:
            return
        conn = connect()
        try:
            if path == "/api/dashboard":
                return self.api_dashboard(conn, u)
            if path == "/api/pegawai":
                if u["peran"] != "admin":
                    return self.kirim_json({"error": "Akses ditolak: hanya admin HRD yang boleh melihat daftar pegawai."}, 403)
                return self.api_pegawai_list(conn, q)
            if path == "/api/pegawai-saya":
                return self.api_pegawai_saya(conn, u)
            if path == "/api/departemen":
                return self.api_master_list(conn, "departemen")
            if path == "/api/jabatan":
                return self.api_master_list(conn, "jabatan")
            if path == "/api/cuti":
                return self.api_cuti_list(conn, u, q)
            if path.startswith("/api/riwayat/"):
                return self.api_riwayat(conn, u, path.split("/")[3])
            if path == "/api/export/pegawai.csv":
                if u["peran"] != "admin":
                    return self.kirim_json({"error": "Akses ditolak: hanya admin HRD yang boleh mengekspor data."}, 403)
                return self.api_export_pegawai(conn)
            if path == "/api/audit":
                if u["peran"] != "admin":
                    return self.kirim_json({"error": "Akses ditolak: hanya admin HRD yang boleh melihat audit log."}, 403)
                return self.api_audit_list(conn, q)
            return self.kirim_json({"error": "Endpoint tidak ditemukan."}, 404)
        finally:
            conn.close()

    def do_POST(self):
        p = urlparse(self.path)
        path = p.path
        data = self.baca_json()
        if path == "/api/login":
            return self.api_login(data)
        if path == "/api/logout":
            ck = SimpleCookie(self.headers.get("Cookie") or "")
            if "sipegawai_session" in ck:
                with LOCK:
                    SESSIONS.pop(ck["sipegawai_session"].value, None)
            return self.kirim_json({"ok": True}, cookie="sipegawai_session=; HttpOnly; Path=/; Max-Age=0")
        u = self.wajib_login()
        if not u:
            return
        conn = connect()
        try:
            if path == "/api/pegawai":
                if u["peran"] != "admin":
                    return self.kirim_json({"error": "Akses ditolak: hanya admin HRD yang boleh menambah pegawai."}, 403)
                return self.api_pegawai_buat(conn, u, data)
            if path in ("/api/departemen", "/api/jabatan"):
                if u["peran"] != "admin":
                    return self.kirim_json({"error": "Akses ditolak: hanya admin HRD yang boleh menambah data master."}, 403)
                return self.api_master_buat(conn, u, path.split("/")[2], data)
            if path == "/api/cuti":
                return self.api_cuti_buat(conn, u, data)
            if path.startswith("/api/cuti/") and path.endswith(("/setujui", "/tolak")):
                if u["peran"] != "admin":
                    return self.kirim_json({"error": "Akses ditolak: hanya admin HRD yang boleh memproses cuti."}, 403)
                bagian = path.split("/")
                return self.api_cuti_proses(conn, u, bagian[3], "disetujui" if bagian[4] == "setujui" else "ditolak")
            return self.kirim_json({"error": "Endpoint tidak ditemukan."}, 404)
        finally:
            conn.close()

    def do_PUT(self):
        p = urlparse(self.path)
        data = self.baca_json()
        u = self.wajib_admin()
        if not u:
            return
        if p.path.startswith("/api/pegawai/"):
            pid = p.path.split("/")[3]
            conn = connect()
            try:
                return self.api_pegawai_ubah(conn, u, pid, data)
            finally:
                conn.close()
        return self.kirim_json({"error": "Endpoint tidak ditemukan."}, 404)

    def do_DELETE(self):
        p = urlparse(self.path)
        u = self.wajib_admin()
        if not u:
            return
        bagian = p.path.strip("/").split("/")
        if len(bagian) == 3 and bagian[0] == "api" and bagian[1] in ("pegawai", "departemen", "jabatan"):
            tabel = bagian[1]
            conn = connect()
            try:
                cur = conn.execute(f"DELETE FROM {tabel} WHERE id=?", (bagian[2],))
                if cur.rowcount == 0:
                    return self.kirim_json({"error": "Data tidak ditemukan."}, 404)
                audit(conn, u["id"], "hapus", tabel, int(bagian[2]))
                conn.commit()
                return self.kirim_json({"ok": True})
            except sqlite3.IntegrityError:
                conn.rollback()
                return self.kirim_json({"error": "Data masih dipakai oleh data lain, tidak bisa dihapus."}, 409)
            finally:
                conn.close()
        return self.kirim_json({"error": "Endpoint tidak ditemukan."}, 404)

    # ---------- API ----------
    def api_login(self, data):
        conn = connect()
        try:
            row = conn.execute(
                "SELECT id, username, password_hash, salt, nama, peran, pegawai_id, aktif FROM users WHERE username=?",
                (data.get("username", ""),)).fetchone()
            if not row or not row["aktif"] or not verify_password(data.get("password", ""), row["password_hash"], row["salt"]):
                return self.kirim_json({"error": "Username atau password salah."}, 401)
            user = {"id": row["id"], "username": row["username"], "nama": row["nama"],
                    "peran": row["peran"], "pegawai_id": row["pegawai_id"]}
            token = secrets.token_urlsafe(32)
            with LOCK:
                SESSIONS[token] = user
            audit(conn, user["id"], "login", "users", user["id"])
            conn.commit()
            return self.kirim_json({"user": user}, cookie=f"sipegawai_session={token}; HttpOnly; Path=/; SameSite=Lax")
        finally:
            conn.close()

    def api_dashboard(self, conn, u):
        total_pegawai = conn.execute("SELECT COUNT(id) AS c FROM pegawai").fetchone()["c"]
        total_aktif = conn.execute("SELECT COUNT(id) AS c FROM pegawai WHERE status='aktif'").fetchone()["c"]
        cuti_menunggu = conn.execute("SELECT COUNT(id) AS c FROM cuti WHERE status='menunggu'").fetchone()["c"]
        per_dept = [dict(r) for r in conn.execute(
            "SELECT d.nama AS nama, "
            "SUM(CASE WHEN p.status='aktif' THEN 1 ELSE 0 END) AS aktif, COUNT(p.id) AS total "
            "FROM departemen d LEFT JOIN pegawai p ON p.departemen_id=d.id "
            "GROUP BY d.id ORDER BY d.nama ASC")]
        antrian = [dict(r) for r in conn.execute(
            "SELECT c.id AS id, p.nama AS nama, c.jenis AS jenis, c.tanggal_mulai AS tanggal_mulai, "
            "c.tanggal_selesai AS tanggal_selesai, c.jumlah_hari AS jumlah_hari, c.alasan AS alasan "
            "FROM cuti c JOIN pegawai p ON p.id=c.pegawai_id WHERE c.status='menunggu' "
            "ORDER BY c.dibuat_pada ASC LIMIT 20")]
        # Rata-rata masa kerja (tahun penuh) pegawai aktif.
        masuk = conn.execute(
            "SELECT tanggal_masuk FROM pegawai WHERE status='aktif'").fetchall()
        rata = round(sum(masa_kerja_tahun(r["tanggal_masuk"]) for r in masuk) / len(masuk), 1) if masuk else 0
        hasil = {"total_pegawai": total_pegawai, "total_aktif": total_aktif,
                 "cuti_menunggu": cuti_menunggu, "rata_masa_kerja": rata,
                 "per_departemen": per_dept, "antrian_cuti": antrian}
        if u["peran"] == "pegawai" and u.get("pegawai_id"):
            saya = conn.execute(
                "SELECT p.id AS id, p.nama AS nama, j.nama AS jabatan, d.nama AS departemen, "
                "p.tanggal_masuk AS tanggal_masuk, p.status AS status "
                "FROM pegawai p JOIN jabatan j ON j.id=p.jabatan_id "
                "JOIN departemen d ON d.id=p.departemen_id WHERE p.id=?",
                (u["pegawai_id"],)).fetchone()
            if saya:
                d_saya = dict(saya)
                d_saya["masa_kerja"] = masa_kerja_tahun(d_saya["tanggal_masuk"])
                d_saya["sisa_cuti"] = sisa_cuti(conn, d_saya["id"])
                hasil["saya"] = d_saya
        return self.kirim_json(hasil)

    def api_pegawai_list(self, conn, q):
        limit = min(int(q.get("limit", 50)), 200)
        offset = int(q.get("offset", 0))
        cari = "%" + q.get("q", "") + "%"
        dept = q.get("departemen_id") or None
        status = q.get("status") or None
        total = conn.execute(
            "SELECT COUNT(id) AS c FROM pegawai "
            "WHERE (nama LIKE ? OR nik LIKE ?) AND (? IS NULL OR departemen_id=?) AND (? IS NULL OR status=?)",
            (cari, cari, dept, dept, status, status)).fetchone()["c"]
        rows = [dict(r) for r in conn.execute(
            "SELECT p.id AS id, p.nik AS nik, p.nama AS nama, j.nama AS jabatan, d.nama AS departemen, "
            "p.tanggal_masuk AS tanggal_masuk, p.gaji_pokok AS gaji_pokok, p.status AS status, "
            "p.email AS email, p.telepon AS telepon "
            "FROM pegawai p JOIN jabatan j ON j.id=p.jabatan_id JOIN departemen d ON d.id=p.departemen_id "
            "WHERE (p.nama LIKE ? OR p.nik LIKE ?) AND (? IS NULL OR p.departemen_id=?) AND (? IS NULL OR p.status=?) "
            "ORDER BY p.nama ASC LIMIT ? OFFSET ?",
            (cari, cari, dept, dept, status, status, limit, offset))]
        for r in rows:
            r["masa_kerja"] = masa_kerja_tahun(r["tanggal_masuk"])
        return self.kirim_json({"data": rows, "total": total, "limit": limit, "offset": offset})

    def api_pegawai_saya(self, conn, u):
        if not u.get("pegawai_id"):
            return self.kirim_json({"error": "Akun ini tidak tertaut ke data pegawai."}, 404)
        row = conn.execute(
            "SELECT p.id AS id, p.nik AS nik, p.nama AS nama, j.nama AS jabatan, d.nama AS departemen, "
            "p.tanggal_masuk AS tanggal_masuk, p.gaji_pokok AS gaji_pokok, p.status AS status, "
            "p.email AS email, p.telepon AS telepon, p.alamat AS alamat "
            "FROM pegawai p JOIN jabatan j ON j.id=p.jabatan_id JOIN departemen d ON d.id=p.departemen_id "
            "WHERE p.id=?", (u["pegawai_id"],)).fetchone()
        if not row:
            return self.kirim_json({"error": "Data pegawai tidak ditemukan."}, 404)
        d = dict(row)
        d["masa_kerja"] = masa_kerja_tahun(d["tanggal_masuk"])
        d["sisa_cuti"] = sisa_cuti(conn, d["id"])
        return self.kirim_json({"data": d})

    def api_pegawai_buat(self, conn, u, d):
        nik = str(d.get("nik", "")).strip()
        if len(nik) != 16 or not nik.isdigit():
            return self.kirim_json({"error": "NIK harus 16 digit angka."}, 400)
        if not d.get("nama") or not d.get("jabatan_id") or not d.get("departemen_id") or not d.get("tanggal_masuk"):
            return self.kirim_json({"error": "NIK, nama, jabatan, departemen, dan tanggal masuk wajib diisi."}, 400)
        try:
            gaji = int(d.get("gaji_pokok", 0))
        except (TypeError, ValueError):
            return self.kirim_json({"error": "Gaji pokok harus berupa angka."}, 400)
        if gaji < 0:
            return self.kirim_json({"error": "Gaji pokok tidak boleh negatif."}, 400)
        try:
            cur = conn.execute(
                "INSERT INTO pegawai (nik, nama, jabatan_id, departemen_id, tanggal_masuk, status, gaji_pokok, email, telepon, alamat) "
                "VALUES (?,?,?,?,?,'aktif',?,?,?,?)",
                (nik, d["nama"], d["jabatan_id"], d["departemen_id"], d["tanggal_masuk"],
                 gaji, d.get("email", ""), d.get("telepon", ""), d.get("alamat", "")))
            pid = cur.lastrowid
            conn.execute(
                "INSERT INTO riwayat_jabatan (pegawai_id, jabatan_id, gaji_pokok, tanggal_berlaku, keterangan) "
                "VALUES (?,?,?,?,?)",
                (pid, d["jabatan_id"], gaji, d["tanggal_masuk"], "Jabatan awal saat masuk"))
            audit(conn, u["id"], "buat", "pegawai", pid, d["nama"])
            conn.commit()
            return self.kirim_json({"id": pid}, 201)
        except sqlite3.IntegrityError as e:
            conn.rollback()
            if "nik" in str(e).lower():
                return self.kirim_json({"error": "NIK sudah terdaftar, tidak boleh duplikat."}, 409)
            return self.kirim_json({"error": f"Gagal menyimpan pegawai: {e}"}, 409)

    def api_pegawai_ubah(self, conn, u, pid, d):
        row = conn.execute("SELECT id, nik, nama, jabatan_id, departemen_id, tanggal_masuk, status, gaji_pokok, email, telepon, alamat FROM pegawai WHERE id=?", (pid,)).fetchone()
        if not row:
            return self.kirim_json({"error": "Pegawai tidak ditemukan."}, 404)
        status_baru = d.get("status", row["status"])
        if status_baru not in ("aktif", "cuti", "resign"):
            return self.kirim_json({"error": "Status tidak dikenal."}, 400)
        if row["status"] == "resign" and status_baru != "resign":
            return self.kirim_json({"error": "Pegawai yang sudah resign tidak bisa diubah statusnya kembali."}, 400)
        jabatan_baru = d.get("jabatan_id", row["jabatan_id"])
        gaji_baru = d.get("gaji_pokok", row["gaji_pokok"])
        try:
            gaji_baru = int(gaji_baru)
        except (TypeError, ValueError):
            return self.kirim_json({"error": "Gaji pokok harus berupa angka."}, 400)
        if gaji_baru < 0:
            return self.kirim_json({"error": "Gaji pokok tidak boleh negatif."}, 400)
        conn.execute(
            "UPDATE pegawai SET nama=?, jabatan_id=?, departemen_id=?, tanggal_masuk=?, status=?, gaji_pokok=?, email=?, telepon=?, alamat=? WHERE id=?",
            (d.get("nama", row["nama"]), jabatan_baru, d.get("departemen_id", row["departemen_id"]),
             d.get("tanggal_masuk", row["tanggal_masuk"]), status_baru, gaji_baru,
             d.get("email", row["email"]), d.get("telepon", row["telepon"]), d.get("alamat", row["alamat"]), pid))
        if jabatan_baru != row["jabatan_id"] or gaji_baru != row["gaji_pokok"]:
            conn.execute(
                "INSERT INTO riwayat_jabatan (pegawai_id, jabatan_id, gaji_pokok, tanggal_berlaku, keterangan) "
                "VALUES (?,?,?,date('now','localtime'),?)",
                (pid, jabatan_baru, gaji_baru, "Perubahan jabatan/gaji"))
        if status_baru == "resign" and row["status"] != "resign":
            # Resign menonaktifkan cuti: pengajuan yang masih menunggu otomatis ditolak.
            conn.execute(
                "UPDATE cuti SET status='ditolak', diproses_oleh=?, diproses_pada=datetime('now','localtime') "
                "WHERE pegawai_id=? AND status='menunggu'",
                (u["id"], pid))
        audit(conn, u["id"], "ubah", "pegawai", int(pid), f"status -> {status_baru}")
        conn.commit()
        return self.kirim_json({"ok": True})

    def api_master_list(self, conn, tabel):
        kolom = {"departemen": "id, kode, nama, lokasi",
                 "jabatan": "id, kode, nama, gaji_min, gaji_max"}[tabel]
        rows = [dict(r) for r in conn.execute(f"SELECT {kolom} FROM {tabel} ORDER BY nama ASC LIMIT 200")]
        return self.kirim_json({"data": rows})

    def api_master_buat(self, conn, u, tabel, d):
        if not d.get("kode") or not d.get("nama"):
            return self.kirim_json({"error": "Kode dan nama wajib diisi."}, 400)
        try:
            if tabel == "departemen":
                cur = conn.execute("INSERT INTO departemen (kode, nama, lokasi) VALUES (?,?,?)",
                                   (d["kode"], d["nama"], d.get("lokasi", "")))
            else:
                cur = conn.execute("INSERT INTO jabatan (kode, nama, gaji_min, gaji_max) VALUES (?,?,?,?)",
                                   (d["kode"], d["nama"], int(d.get("gaji_min", 0)), int(d.get("gaji_max", 0))))
            audit(conn, u["id"], "buat", tabel, cur.lastrowid, d["nama"])
            conn.commit()
            return self.kirim_json({"id": cur.lastrowid}, 201)
        except sqlite3.IntegrityError as e:
            conn.rollback()
            return self.kirim_json({"error": f"Gagal menyimpan: {e}"}, 409)

    def api_cuti_list(self, conn, u, q):
        status = q.get("status") or None
        limit = min(int(q.get("limit", 50)), 200)
        if u["peran"] == "admin":
            rows = [dict(r) for r in conn.execute(
                "SELECT c.id AS id, p.nama AS nama, c.jenis AS jenis, c.tanggal_mulai AS tanggal_mulai, "
                "c.tanggal_selesai AS tanggal_selesai, c.jumlah_hari AS jumlah_hari, c.status AS status, "
                "c.alasan AS alasan, c.dibuat_pada AS dibuat_pada "
                "FROM cuti c JOIN pegawai p ON p.id=c.pegawai_id "
                "WHERE (? IS NULL OR c.status=?) ORDER BY c.dibuat_pada DESC LIMIT ?",
                (status, status, limit))]
        else:
            if not u.get("pegawai_id"):
                return self.kirim_json({"data": []})
            rows = [dict(r) for r in conn.execute(
                "SELECT c.id AS id, p.nama AS nama, c.jenis AS jenis, c.tanggal_mulai AS tanggal_mulai, "
                "c.tanggal_selesai AS tanggal_selesai, c.jumlah_hari AS jumlah_hari, c.status AS status, "
                "c.alasan AS alasan, c.dibuat_pada AS dibuat_pada "
                "FROM cuti c JOIN pegawai p ON p.id=c.pegawai_id "
                "WHERE c.pegawai_id=? AND (? IS NULL OR c.status=?) ORDER BY c.dibuat_pada DESC LIMIT ?",
                (u["pegawai_id"], status, status, limit))]
        return self.kirim_json({"data": rows})

    def api_cuti_buat(self, conn, u, d):
        # Pegawai hanya boleh mengajukan untuk dirinya sendiri.
        if u["peran"] == "pegawai":
            pegawai_id = u.get("pegawai_id")
            if not pegawai_id:
                return self.kirim_json({"error": "Akun ini tidak tertaut ke data pegawai."}, 400)
        else:
            pegawai_id = d.get("pegawai_id")
            if not pegawai_id:
                return self.kirim_json({"error": "Pilih pegawai yang mengajukan cuti."}, 400)
        jenis = d.get("jenis")
        mulai, selesai = d.get("tanggal_mulai"), d.get("tanggal_selesai")
        if jenis not in ("tahunan", "sakit", "melahirkan", "penting"):
            return self.kirim_json({"error": "Jenis cuti tidak dikenal."}, 400)
        if not mulai or not selesai:
            return self.kirim_json({"error": "Tanggal mulai dan selesai wajib diisi."}, 400)
        try:
            jumlah = hitung_hari(mulai, selesai)
        except ValueError:
            return self.kirim_json({"error": "Format tanggal tidak valid (gunakan YYYY-MM-DD)."}, 400)
        if jumlah < 1:
            return self.kirim_json({"error": "Tanggal selesai harus sama atau sesudah tanggal mulai."}, 400)
        peg = conn.execute("SELECT id, nama, status FROM pegawai WHERE id=?", (pegawai_id,)).fetchone()
        if not peg:
            return self.kirim_json({"error": "Pegawai tidak ditemukan."}, 404)
        if peg["status"] == "resign":
            return self.kirim_json({"error": "Pegawai sudah resign, tidak bisa mengajukan cuti."}, 400)
        if jenis == "tahunan":
            tahun = int(mulai[:4])
            sisa = sisa_cuti(conn, pegawai_id, tahun)
            if jumlah > sisa:
                return self.kirim_json(
                    {"error": f"Kuota cuti tahunan tidak mencukupi: sisa {sisa} hari, diminta {jumlah} hari."}, 400)
        cur = conn.execute(
            "INSERT INTO cuti (pegawai_id, jenis, tanggal_mulai, tanggal_selesai, jumlah_hari, status, alasan) "
            "VALUES (?,?,?,?,?,'menunggu',?)",
            (pegawai_id, jenis, mulai, selesai, jumlah, d.get("alasan", "")))
        audit(conn, u["id"], "ajukan_cuti", "cuti", cur.lastrowid, f"{peg['nama']} {jumlah} hari")
        conn.commit()
        return self.kirim_json({"id": cur.lastrowid, "jumlah_hari": jumlah}, 201)

    def api_cuti_proses(self, conn, u, cuti_id, status_baru):
        row = conn.execute("SELECT id, pegawai_id, jenis, jumlah_hari, status, tanggal_mulai FROM cuti WHERE id=?", (cuti_id,)).fetchone()
        if not row:
            return self.kirim_json({"error": "Pengajuan cuti tidak ditemukan."}, 404)
        if row["status"] != "menunggu":
            return self.kirim_json({"error": f"Cuti ini sudah diproses (status: {row['status']})."}, 400)
        if status_baru == "disetujui" and row["jenis"] == "tahunan":
            # Cek ulang kuota saat persetujuan: cuti lain mungkin sudah disetujui duluan.
            sisa = sisa_cuti(conn, row["pegawai_id"], int(row["tanggal_mulai"][:4]))
            if row["jumlah_hari"] > sisa:
                return self.kirim_json(
                    {"error": f"Kuota tidak mencukupi saat persetujuan: sisa {sisa} hari."}, 400)
        conn.execute(
            "UPDATE cuti SET status=?, diproses_oleh=?, diproses_pada=datetime('now','localtime') WHERE id=?",
            (status_baru, u["id"], cuti_id))
        audit(conn, u["id"], "cuti_" + status_baru, "cuti", int(cuti_id))
        conn.commit()
        return self.kirim_json({"ok": True})

    def api_riwayat(self, conn, u, pegawai_id):
        if u["peran"] != "admin" and u.get("pegawai_id") != int(pegawai_id):
            return self.kirim_json({"error": "Akses ditolak: hanya data diri sendiri yang boleh dilihat."}, 403)
        rows = [dict(r) for r in conn.execute(
            "SELECT r.tanggal_berlaku AS tanggal_berlaku, j.nama AS jabatan, r.gaji_pokok AS gaji_pokok, "
            "r.keterangan AS keterangan FROM riwayat_jabatan r JOIN jabatan j ON j.id=r.jabatan_id "
            "WHERE r.pegawai_id=? ORDER BY r.tanggal_berlaku ASC LIMIT 100", (pegawai_id,))]
        return self.kirim_json({"data": rows})

    def api_audit_list(self, conn, q):
        limit = min(int(q.get("limit", 50)), 200)
        rows = [dict(r) for r in conn.execute(
            "SELECT a.id AS id, u.nama AS pengguna, a.aksi AS aksi, a.entitas AS entitas, "
            "a.entitas_id AS entitas_id, a.detail AS detail, a.dibuat_pada AS dibuat_pada "
            "FROM audit_log a LEFT JOIN users u ON u.id=a.user_id "
            "ORDER BY a.id DESC LIMIT ?", (limit,))]
        return self.kirim_json({"data": rows})

    def _csv_response(self, header, rows, nama):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(header)
        w.writerows(rows)
        return self.kirim_teks(buf.getvalue(), ctype="text/csv; charset=utf-8", nama_file=nama)

    def api_export_pegawai(self, conn):
        rows = conn.execute(
            "SELECT p.nik, p.nama, j.nama, d.nama, p.tanggal_masuk, p.status, p.gaji_pokok, p.email, p.telepon "
            "FROM pegawai p JOIN jabatan j ON j.id=p.jabatan_id JOIN departemen d ON d.id=p.departemen_id "
            "ORDER BY p.nama ASC LIMIT 1000").fetchall()
        return self._csv_response(
            ["nik", "nama", "jabatan", "departemen", "tanggal_masuk", "status", "gaji_pokok", "email", "telepon"],
            [tuple(r) for r in rows], "pegawai.csv")


def main():
    init_db()
    port = int(os.environ.get("PORT", "8000"))
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"SIPEGAWAI berjalan di http://localhost:{port}  (DB: {DB_PATH})")
    srv.serve_forever()


if __name__ == "__main__":
    main()
