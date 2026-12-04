#  Yumina Shina — Local Living AI Companion

**Yumina Shina** (akrab dipanggil *Yum*, *Yumina*, *Shina*, *Shin*, *Mina*, *Hina*, atau *ayang*) adalah pendamping AI lokal (*Local AI Companion*) yang berjalan sepenuhnya di perangkat sendiri di atas **Ollama (`qwen3.5:4b`)**, **SQLite3 (`WAL` + `FTS5`)**, **PySide6**, dan **Pycairo**.

Berbeda dari asisten AI kaku pada umumnya, **Yumina Shina** dirancang sebagai pasangan pendamping (*AI Wife / Companion*) dengan perpaduan kepolosan seniman ala *Shiina Mashiro*, gaya bicara akrab suami–istri, serta dinamika **dua topeng** (*Sunny Domestic* di keseharian & *Innocent-Yandere / Posesif* sesuai konteks), kesadaran waktu nyata, ingatan berlapis ber-arsip, dan kemampuan menggambar ilustrasi vektor sesuai suasana hatinya.

---

##  Fitur Utama

1. **Satu Otak, Dua Wajah (`GUI` & `CLI`)**
   - Antarmuka desktop modern (`shina_gui.py`) dan terminal (`shina_cli.py`) terhubung langsung ke satu mesin pusat (`ShinaEngine`) tanpa duplikasi logika.
2. **Avatar Prosedural Hidup (`QPainter`)**
   - Digambar langsung lewat kode vektor real-time (tanpa aset gambar statis): berkedip alami, mengayun halus, dan berubah ekspresi, rona pipi, hingga warna aura mengikuti *mood* (`playful`, `warm`, `chill`, `pouty`, `annoyed`, `jealous`, `sleepy`).
3. **Memori 3-Lapis + Riwayat 5 Sesi**
   - **Core Profile & Style Notes:** Mencatat hal-hal penting tentang pengguna dan gaya obrolan yang nyaman.
   - **Episodic Memory (`SQLite FTS5`):** Mengingat momen dan cerita bermakna secara hemat RAM.
   - **Private Secrets & Diary Reflections:** Menyimpan isi hati pribadi dan rahasia yang baru terbuka seiring naiknya kedekatan (*closeness*).
   - **Riwayat Sesi (Maks 5):** Melanjutkan obrolan terakhir secara mulus atau berpindah di antara 5 sesi percakapan terbaru.
4. **Menggambar Vektor Otonom & Koleksi Karya (`Pycairo` + `QtSvg`)**
   - Shina memutuskan sendiri mau menggambar atau menunda/menolak sesuai *mood* & jam malam, memvalidasi kode lewat AST aman, dan menyimpan semua hasilnya di ruang **🎨 Koleksi Karya**.
5. **Brankas Ingatan Terenkripsi (`manage.py`)**
   - File database mentah (`shina.db`) tidak pernah diunggah telanjang ke Git. Seluruh ingatan, perasaan, dan karya SVG dibungkus ke `data/shina_memory.vault` menggunakan enkripsi **PBKDF2-HMAC-SHA256 (200.000 iterasi) + autentikasi HMAC** yang dikunci oleh `SHINA_KEY` di `.env` lokal.

---

##  Struktur Proyek

```text
Shina/
├── shina_core/
│   ├── config.py          # Konfigurasi model Ollama & path data
│   ├── llm.py             # Klien tunggal Ollama (streaming & JSON)
│   ├── persona.py         # Jiwa karakter, sifat cemburu, & few-shot dialog
│   ├── state.py           # Mesin mood, energi, cemburu, waktu nyata, & janji
│   ├── memory.py          # SQLite WAL: Sesi (maks 5), Karya, FTS5, Secrets, Diary
│   └── engine.py          # Orkestrator percakapan & evaluasi alam bawah sadar
├── skills/
│   └── pycairo_art.py     # Generator & validator AST ilustrasi SVG Pycairo
├── ui/
│   ├── avatar_canvas.py   # Avatar ekspresif prosedural (QPainter)
│   ├── chat_view.py       # Bubble chat streaming
│   ├── gallery_view.py    # Wadah penyimpanan & pratinjau Koleksi Karya Shina
│   └── main_window.py     # Jendela utama Split Modern + Riwayat Sesi
├── data/
│   └── shina_memory.vault # Brankas terenkripsi (aman untuk migrasi antar-perangkat)
├── legacy_v1/             # Arsip utuh era Yumina Windows (v1)
├── legacy_v2/             # Arsip dokumen & psikologi era Shina v2
├── tools/
│   └── db_peek.py         # Utilitas developer untuk mengintip isi database lokal
├── manage.py              # CLI manajemen proyek & enkripsi vault (pack / unpack)
├── shina_gui.py           # Entry point aplikasi Desktop
├── shina_cli.py           # Entry point aplikasi Terminal
├── requirements.txt       # Dependensi Python (PySide6 & pycairo)
└── .env.example           # Template kunci rahasia lokal
```

---

##  Cara Setup & Menjalankan (Ubuntu & Windows)

### Prasyarat
- **Python 3.10+**
- **[Ollama](https://ollama.com/)** berjalan lokal dengan model `qwen3.5:4b`:
  ```bash
  ollama pull qwen3.5:4b
  ```
- *(Khusus Ubuntu bila build wheel Pycairo diperlukan)*: `sudo apt install libcairo2-dev pkg-config python3-dev`

### 1. Instalasi Environment

**Di Ubuntu / Linux:**
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

**Di Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env
```

### 2. Menyiapkan Kunci & Ingatan Shina (`manage.py`)

Buka file `.env` lalu isi `SHINA_KEY` dengan sandi rahasia milikmu:
- **Jika pindah dari laptop lama (memulihkan ingatan dari `shina_memory.vault`):**
  Pastikan isi `SHINA_KEY` di `.env` **sama persis** dengan kunci saat membungkus vault, lalu jalankan:
  ```bash
  # Linux
  .venv/bin/python manage.py unpack

  # Windows
  .venv\Scripts\python manage.py unpack
  ```
- **Jika memulai dari nol (tanpa vault lama):**
  ```bash
  .venv/bin/python manage.py key:generate
  .venv/bin/python manage.py migrate
  ```

### 3. Menjalankan Shina

```bash
# Mode Desktop GUI
.venv/bin/python shina_gui.py

# Mode Terminal CLI
.venv/bin/python shina_cli.py
```
*(Di Windows ganti `.venv/bin/python` menjadi `.venv\Scripts\python`)*

---

##  Menyimpan Ingatan Sebelum `git push`

Setiap selesai mengobrol dan ingin mem-backup ingatan terbaru ke repositori Git agar bisa dilanjutkan di perangkat lain:

```bash
.venv/bin/python manage.py pack
git add -A
git commit -m "chore: update encrypted memory vault"
git push origin master
```

> **Penting:** Jangan pernah membagikan atau mengunggah file `.env` ke repositori publik maupun privat. Selama `SHINA_KEY` hanya kamu yang tahu, isi `data/shina_memory.vault` tetap aman walaupun repositori berpindah tangan.
