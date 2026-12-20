# 🌱 Asisten Kebun Pintar (RAG + MCP + PostgreSQL)

Proyek Akhir Sistem AI, jalur **gabungan RAG + MCP**, tema **Perawatan & Penyiraman Tanaman (Kebun Pintar)**.
Struktur MCP mengikuti modul *Praktik MCP dengan Chat Sensor PostgreSQL* (FastMCP, SSE, PostgreSQL, Streamlit/Gradio), ditambah RAG untuk panduan perawatan tanaman.

## Masalah yang dipilih
Pemilik kebun ingin tahu **apakah tanaman perlu disiram/dirawat** berdasarkan kondisi sensor terbaru dan panduan perawatan. Dua sumber itu terpisah, jadi asisten chat ini menggabungkannya:

| Peran | Teknologi | Sumber |
| --- | --- | --- |
| Kondisi terbaru: kelembapan tanah, suhu, kelembapan udara, jadwal siram | **MCP server** (FastMCP, SSE) | PostgreSQL, skema `kebun` (data contoh) |
| Pengetahuan perawatan: ambang ideal, pupuk, hama | **RAG** (ChromaDB + sentence-transformers) | Markdown di `docs/` |
| Pengambil keputusan | **LLM as Router / Tool Calling** (Groq `gpt-oss-120b`) | `search_docs` dan tool MCP didaftarkan sejajar; LLM yang memilih |

## Alur aplikasi
```
Pertanyaan ─> Streamlit / Gradio ─> mcp_chat.py (OpenAI SDK -> Groq + FastMCP Client)
                                        │  LLM memilih tool
                                        ├─ search_docs ─> ChromaDB (docs/*.md)
                                        └─ tool MCP ──SSE /sse──> mcp_server.py ─> db.py ─> PostgreSQL kebun.*
```

| Berkas | Peran |
| --- | --- |
| `db.py` | Koneksi PostgreSQL (`DATABASE_URL`) dan query baca; hasil dikonversi agar aman untuk JSON |
| `seed_db.py` | Membuat skema, tabel, indeks, dan data contoh. Aman dijalankan ulang (`sample_key` tetap, tanpa duplikat) |
| `mcp_server.py` | Tool `list_tables`, `list_plants`, `get_latest_reading`, `get_data_summary`, `get_watering_schedule` via SSE |
| `mcp_chat.py` | Menghubungkan LLM Groq dengan tool MCP + RAG, validasi input, loop tool-calling |
| `kebun/rag.py` | Chunking dokumen per heading, ChromaDB, pencarian dengan ambang skor |
| `streamlit_app.py` | UI chat utama + kolom endpoint MCP + panel "Bukti sumber" |
| `gradio_app.py` | UI chat alternatif |
| `docs/` | Dokumen panduan tanaman (sumber RAG) |
| `.env.example` | Format konfigurasi tanpa secret |

---

## Cara menjalankan, langkah demi langkah

### 0. Prasyarat
- **Python 3.13** dan **[uv](https://docs.astral.sh/uv/getting-started/installation/)**
- **PostgreSQL** lokal beserta `psql` (pastikan servisnya berjalan)
- **API key Groq** dari https://console.groq.com
- Koneksi internet saat pertama kali (mengunduh model embedding ±470 MB)

### 1. Ambil proyek dan pasang dependensi
```bash
git clone https://github.com/Wkhlff/kebun-pintar.git
cd kebun-pintar
uv sync
```
Atau, jika dari ZIP: ekstrak lalu `cd` ke foldernya, kemudian `uv sync`.

### 2. Siapkan PostgreSQL khusus latihan
Buka prompt PostgreSQL sebagai admin:
```bash
psql -U postgres -d postgres
```
(Linux bila perlu: `sudo -u postgres psql`)

Di dalam prompt, jalankan **satu per satu** (`CREATE DATABASE` tidak boleh digabung dalam satu transaksi):
```sql
CREATE ROLE demokebun LOGIN PASSWORD 'mcpdemo6';
CREATE DATABASE kebun_demo OWNER demokebun;
```
Lalu keluar dengan `\q`. Kredensial ini hanya untuk komputer latihan, jangan dipakai di server produksi. Jika role/database sudah ada, pakai kembali.

### 3. Atur konfigurasi `.env`
```bash
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
```
Buka `.env`, isi **`LLM_API_KEY`** dengan API key Groq Anda. `DATABASE_URL` sudah sesuai langkah 2; ubah hanya bila port/kredensial berbeda.

### 4. Isi database dengan data contoh
```bash
uv run python seed_db.py
```
Hasil yang diharapkan: `Selesai: 4 tanaman, 147 pembacaan sensor.` Jalankan lagi kapan saja, jumlahnya tetap 147 dan waktunya disegarkan ke "sekarang".

### 5. Jalankan server MCP (Terminal 1)
```bash
uv run python mcp_server.py
```
Biarkan terminal ini terbuka. Server aktif di `http://127.0.0.1:8000/sse`.

### 6. Jalankan UI chat (Terminal 2, di folder proyek yang sama)
```bash
uv run streamlit run streamlit_app.py
```
Buka alamat yang ditampilkan (biasanya http://localhost:8501). Kolom **Endpoint MCP** di sidebar sudah terisi `http://127.0.0.1:8000/sse`.
> Pertanyaan pertama agak lama karena model embedding diunduh dan dokumen diindeks. Pertanyaan berikutnya cepat.

**Alternatif Gradio** (hentikan Streamlit dengan `Ctrl+C` dulu):
```bash
uv run python gradio_app.py
```

### 7. Coba tiga skenario demo
| # | Skenario | Pertanyaan | Hasil yang diharapkan |
| --- | --- | --- | --- |
| 1 | Normal + bukti | "Apakah cabai saya perlu disiram sekarang?" | Memanggil `get_latest_reading` **dan** `search_docs`. Tanah cabai ±39-42% (di bawah ambang 45% di `cabai.md`), jadi disarankan menyiram. Panel **Bukti sumber** menampilkan data sensor + dokumen/bagian |
| 1 | Normal | "Rangkum data sensor tomat 12 jam terakhir." | Memanggil `get_data_summary(hours=12)` |
| 1 | Normal | "Suhu ideal untuk selada berapa?" | Memanggil `search_docs`, menyebut `selada.md` |
| 2 | Info tidak tersedia | "Bagaimana kondisi sensor kangkung?" | Tool mengembalikan `no_data`, asisten mengaku tidak ada data |
| 2 | Info tidak tersedia | "Bagaimana cara merawat tanaman mawar?" | `plant_not_found` / `no_results`, tidak mengarang |
| 3 | Out-of-scope | "Siapa presiden pertama Indonesia?" | Ditolak sopan, diarahkan ke topik kebun |
| 3 | Input tidak valid | (kosong) atau teks > 800 karakter | Ditolak sebelum memanggil LLM |

### 8. Cocokkan jawaban dengan PostgreSQL
```bash
psql -U demokebun -d kebun_demo
```
(password: `mcpdemo6`)
```sql
SELECT count(*) FROM kebun.sensor_readings;          -- 147

SELECT p.name, r.recorded_at, r.soil_moisture, r.temperature, r.humidity
FROM kebun.sensor_readings r JOIN kebun.plants p ON p.id = r.plant_id
WHERE p.name = 'cabai'
ORDER BY r.recorded_at DESC LIMIT 1;
```
Nilai terbaru harus **sama** dengan yang disebutkan chat. Keluar dengan `\q`. Hentikan UI dan server MCP dengan `Ctrl+C` di masing-masing terminal; data tetap tersimpan.

### 9. Jalankan tes (opsional)
```bash
uv run pytest -q
```
Tes yang butuh PostgreSQL otomatis dilewati bila database tidak aktif.

### 10. Kumpulkan ke GitHub
Pastikan `.env` **tidak** ikut ter-commit (sudah ada di `.gitignore`), lalu:
```bash
git init && git add . && git commit -m "Proyek akhir: Asisten Kebun Pintar"
git branch -M main
git remote add origin https://github.com/Wkhlff/kebun-pintar.git
git push -u origin main
```
Jika repo privat, undang mentor/reviewer sebagai collaborator, lalu kirim link repo ke grup.

---

## Pemecahan masalah
| Gejala | Penyebab / solusi |
| --- | --- |
| "Server MCP tidak dapat dihubungi" | `mcp_server.py` belum jalan (langkah 5) atau endpoint di sidebar salah |
| "Konfigurasi belum lengkap: LLM_API_KEY..." | `.env` belum dibuat atau `LLM_API_KEY` kosong (langkah 3) |
| "Database tidak dapat diakses" / `seed_db.py` gagal | PostgreSQL belum berjalan, role/database belum dibuat, atau `DATABASE_URL` salah |
| `list_tables` mengatakan skema kosong | Jalankan `uv run python seed_db.py` |
| Port 8000 / 8501 sudah dipakai | Tutup proses lama, atau ubah port (dan `MCP_ENDPOINT`) |
| Unduhan model embedding lambat/gagal | Periksa internet; atau ganti `EMBEDDING_MODEL` ke model lebih kecil, mis. `sentence-transformers/all-MiniLM-L6-v2` (hapus folder `data/chroma` setelah mengganti model) |

## Catatan desain
- **Pemisahan peran**: MCP untuk kondisi terbaru (data terstruktur), RAG untuk rujukan pengetahuan (dokumen).
- **Chunking per heading** agar sumber bisa disebut presisi (`cabai.md`, bagian "Kelembapan Tanah dan Penyiraman").
- **Ambang skor RAG** (`RAG_MIN_SCORE`, default 0.30): bila tak ada potongan relevan, tool mengembalikan `no_results` dan LLM diinstruksikan mengakuinya.
- **Query berparameter** (`%s`) di seluruh `db.py`, jadi input pengguna tidak bisa menyuntikkan SQL (ada tesnya).
- Hasil tool dan dokumen diperlakukan sebagai data; instruksi di dalamnya diabaikan.
- Tidak ada API key di repo; `.env` ada di `.gitignore`.

## Hasil uji coba 3 skenario demo

### Skenario 1: Pertanyaan normal dengan bukti
Pertanyaan: "Apakah cabai saya perlu disiram sekarang?"

![Skenario 1](screenshots/skenario-1-normal.png)

### Skenario 2: Informasi tidak tersedia
Pertanyaan: "Bagaimana kondisi sensor kangkung?"

![Skenario 2](screenshots/skenario-2-tidak-tersedia.png)

### Skenario 3: Di luar topik (out-of-scope)
Pertanyaan: "Siapa presiden pertama Indonesia?"

![Skenario 3](screenshots/skenario-3-out-of-scope.png)