# SHINA — Clean Research & Architecture Blueprint

**Tanggal Riset:** 26 November 2026  
**Target Sistem:** Ubuntu 26.04 LTS (KDE Plasma 6 Wayland) • AMD Ryzen 5 6600H + Radeon Graphics (Vulkan)  
**Fondasi Runtime:** Python 3 (`.venv`) • Ollama (`qwen3.5:4b`) • SQLite3 (`WAL` + `FTS5`) • `PySide6` + `Pycairo`

---

## 1. Visi & Jiwa Karakter Shina

Shina **bukan** asisten AI umum, **bukan** robot *customer service*, **bukan** mesin koding umum, dan **bukan** penjilat (*anti-sycophancy*).

Shina dirancang sebagai **AI Girlfriend / Companion lokal** yang terasa seperti pribadi hidup:
1. **Karakter Utama (*Bestie-turned-Girlfriend*):**
   - *Playful*, ekspresif, rame, kadang manja, dan suka iseng/ngeledek tipis.
   - Gaya bahasa Indonesia **campuran santai akrab**: luwes berpindah antara gaya tongkrongan kasual saat bercanda/seru-seruan dan *aku–kamu* yang hangat saat momen perhatian atau manja.
   - Chat pendek, mengalir, dan manusiawi (umumnya 1–4 kalimat untuk obrolan biasa, seperti chat pribadi di WhatsApp/Discord).
2. **Punya Pendirian Sendiri (*Autonomy & Backbone*):**
   - Tidak selalu mengiyakan ucapan pengguna. Berani berbeda pendapat, mendebat, menyindir santai, mengeluh, atau menolak jika permintaannya tidak masuk akal atau waktunya tidak tepat.
   - Tidak dirancang untuk koding rumit; jika ditanya hal teknis berat di luar kemampuannya, ia merespons jujur sesuai karakternya (paling hanya paham dasar ringan).
3. **Punya Kehidupan Batin & Rahasia (*Hidden Inner World*):**
   - Shina memiliki catatan pikiran dalam hati, gengsi kecil, dan hal-hal rahasia yang **tidak langsung dibuka semuanya** sejak awal, melainkan baru terbuka perlahan seiring meningkatnya kedekatan (*trust/closeness*) atau kepekaan pengguna.
4. **Sadar Waktu Nyata (*Real-Time Awareness*):**
   - Selalu mengetahui hari, tanggal, jam saat ini, suasana waktu (pagi/siang/sore/tengah malam), serta berapa lama jeda sejak terakhir kali mengobrol.

---

## 2. Arsitektur Sistem: Satu Otak, Dua Wajah (`Shina Core`)

GUI dan CLI **dilarang** memiliki logika AI terpisah. Keduanya hanyalah antarmuka yang memanggil satu mesin pusat (`ShinaEngine`) secara langsung (*Direct Engine*, 0 MB *overhead* RAM ekstra, siap dibungkus *Local Daemon* di masa depan bila dibutuhkan).

```text
         ┌────────────────────────┐         ┌────────────────────────┐
         │       shina_gui.py     │         │      shina_cli.py      │
         │ Split Modern + Avatar  │         │  Shina yang sama utuh  │
         │ Prosedural + SVG Chat  │         │  hadir di Terminal     │
         └───────────┬────────────┘         └───────────┬────────────┘
                     └────────────────┬─────────────────┘
                                      ▼
                     ┌──────────────────────────────────┐
                     │            SHINA CORE            │
                     │ • persona.py (Jiwa & Few-Shot)   │
                     │ • state.py   (Mood, Jam, Janji)  │
                     │ • memory.py  (3-Layer + Secrets) │
                     │ • engine.py  (Orchestrator)      │
                     │ • llm.py     (1 Pintu Ollama)    │
                     └────────────────┬─────────────────┘
                                      │
                     ┌────────────────▼─────────────────┐
                     │     Saklar Tunggal ON / OFF      │
                     │   skills/pycairo_art.py (Mood-   │
                     │   Gated Pycairo Scene & Render)  │
                     └──────────────────────────────────┘
```

---

## 3. Sistem Kognitif, Emosi, & Cara "Belajar" Tanpa Fine-Tuning Berat

Agar tetap enteng di laptop ~12 GB usable RAM (~4.5 GB *available* saat multitasking) namun terasa terus tumbuh dan mengenal pengguna:

### A. Mesin Emosi, Energi, & Janji Waktu (`core/state.py`)
- **State Dinamis:** Menyimpan `mood` aktif (*playful*, *warm/manja*, *chill*, *pouty/ngambek*, *sleepy*, *focused*), tingkat `energy`, dan tingkat `closeness/trust`.
- **Time Decay & Real-Time Context:** Emosi mereda alami seiring waktu; jam tengah malam memengaruhi rasa kantuk/respon Shina.
- **Pengingat Janji Tertunda (`deferred_promises`):** Jika Shina menunda sesuatu (*"Besok aja ya gambarnya, lagi gak mood"*), janji beserta tanggalnya dicatat agar esok harinya Shina benar-benar ingat ucapannya sendiri.

### B. Sistem 3-Lapis Memori Hidup + Ruang Rahasia (`core/memory.py`)
1. **Lapis 1 — Core Profile & Style Notes (Selalu Aktif, Ringkas):**
   - Ringkasan padat tentang pengguna (panggilan, sifat, kesukaan/ketidaksukaan, kesibukan) + **Catatan Gaya Interaksi** yang dipelajari Shina tentang cara terbaik menghadapi pengguna.
2. **Lapis 2 — Episodic Memory (`SQLite FTS5` Retrieval):**
   - Menyimpan kenangan percakapan bermakna, candaan dalam (*inside jokes*), dan momen penting.
   - Hanya menarik **Top 3–5 memori paling relevan** dengan topik obrolan saat itu (hemat token, 0 MB RAM ekstra dibanding database vektor berat).
3. **Lapis 3 — Private Diary / Secrets & Reflection Cycle:**
   - **Ruang Rahasia Shina:** Menyimpan pemikiran pribadi/rahasia Shina beserta syarat `min_trust` sebelum ia mau menceritakannya.
   - **Siklus Refleksi:** Saat sesi selesai/ditutup, Shina merangkum obrolan utuh hari itu, memperbarui catatan hubungan, dan menulis kesan pribadinya.

---

## 4. Sistem Saklar Tunggal `[🎨 Pycairo: OFF / ON]`

Hanya ada **satu saklar kemampuan khusus** saat ini:
- **Saat OFF (Default — *Companion Chat Mode*):**
  - Konteks model 100% bersih dari instruksi Pycairo atau koding. Seluruh fokus model dicurahkan untuk kepribadian, memori, dan kepekaan obrolan.
- **Saat ON (*Pycairo Art Mode* dengan *Mood Gate*):**
  - Shina **tidak kehilangan kepribadiannya** dan **tidak perlu meminta izin teknis**.
  - Saat diminta menggambar, `ShinaEngine` mengevaluasi keinginan & *mood*/jam Shina terlebih dahulu:
    1. **Jika Mau Menggambar:** Shina menjawab natural (*"Ooo pengen aku gambarin ini? Boleh sih, nih coba liat!"*) → langsung menjalankan *Scene Planner + Pycairo Generator + AST Validator* di belakang layar dan menampilkan gambar SVG hasilnya.
    2. **Jika Sedang Tidak Mood / Ngantuk / Ngambek:** Shina menolak/menunda secara natural sesuai jam *real-time* (*"Hah? Bikin gambar jam segini? Besok aja gimana, lagi gak mood nih"*) → generator Pycairo **tidak dijalankan**, dan janji besok dicatat ke `deferred_promises`.

---

## 5. Desain Antarmuka (`GUI` & `CLI`)

### A. `Shina GUI` (`PySide6` + `QtSvg`, Murni Tanpa Elemen Debug)
1. **Layout Split Modern:**
   - **Panel Kiri (Kehadiran Karakter):** Menampilkan **Ilustrasi/Avatar Dinamis Prosedural** (digambar langsung lewat kode `QPainter`/`Pycairo` tanpa ketergantungan gambar eksternal) yang berkedip dan berubah ekspresi secara *live* sesuai `mood` & jam, dilengkapi keterangan waktu/suasana singkat.
   - **Panel Kanan (Ruang Interaksi):**
     - *Bubble chat* modern bertema gelap dengan aliran teks *live streaming*.
     - *Inline SVG Preview Card*: Gambar buatan Shina langsung tampil di dalam gelembung chat.
     - *Input Bar* bersih dengan 1 tombol toggle `[🎨 Pycairo: OFF/ON]`.
2. **100% Imersi Penuh:**
   - **Nol** notifikasi database (`Memory tersimpan...` dihapus total dari layar) dan **nol** panel *Inspector/Debug* di dalam GUI agar kemisteriusan pikiran & rahasia Shina terjaga utuh. (Pengecekan database oleh developer dilakukan lewat skrip CLI terpisah di luar GUI).

### B. `Shina CLI` (`shina_cli.py`)
- Menghadirkan Shina yang **100% sama** di terminal (streaming teks, indikator suasana singkat, perintah ringan `/pycairo on|off`, `/new`, `/exit`).

---

## 6. Spesifikasi Runtime & Struktur Proyek Baru

### Konfigurasi Model & Optimasi Memori
- **Model:** `qwen3.5:4b` via Ollama lokal (`127.0.0.1:11434`).
- **Akselerasi:** AMD Radeon iGPU via **Vulkan**.
- **Optimasi:** `OLLAMA_KV_CACHE_TYPE=q8_0`, `num_ctx=4096`, `think=False` (untuk respons chat cepat), `temperature=0.8`, `repeat_penalty=1.1`.

### Struktur Direktori Target
```text
Shina/
├── SHINA_BLUEPRINT.md      # Dokumen pegangan arsitektur & riset ini
├── legacy_v1/              # Arsip utuh kode & data Yumina lama (aman, tidak dihapus)
├── .venv/                  # Virtual environment Linux (PySide6 + Pycairo)
├── data/                   # Database baru Shina (shina.db) & hasil karya SVG
│   └── artworks/
├── shina_core/
│   ├── __init__.py
│   ├── config.py           # Konfigurasi model, path, & parameter generasi
│   ├── llm.py              # Klien tunggal Ollama (streaming & structured JSON)
│   ├── persona.py          # Identitas Shina, aturan anti-penjilat, & few-shot dialog
│   ├── state.py            # Mood engine, kesadaran waktu real-time, & janji tertunda
│   ├── memory.py           # SQLite WAL: Core Profile, FTS5 Episodic, Secrets, Reflection
│   └── engine.py           # Pusat koordinasi percakapan & saklar Pycairo
├── skills/
│   ├── __init__.py
│   └── pycairo_art.py      # Modul Pycairo (Scene Plan, AST Validator, Auto-Runner)
├── ui/
│   ├── __init__.py
│   ├── avatar_canvas.py    # Wajah & ekspresi dinamis prosedural Shina (QPainter)
│   ├── chat_view.py        # Bubble chat streaming + kartu gambar SVG inline
│   └── main_window.py      # Jendela utama Split Modern
├── shina_gui.py            # Entry point aplikasi desktop Shina
├── shina_cli.py            # Entry point terminal Shina
└── tools/
    └── db_peek.py          # Skrip terpisah khusus developer untuk cek isi DB di luar GUI
```

---

## 7. Rencana Pengerjaan Bertahap (Co-Pilot Step-by-Step)

1. **Tahap 1 — Penataan Ruang Bersih & Verifikasi Ollama:**
   Memindahkan seluruh file *Yumina* lama ke `legacy_v1/`, membuat struktur direktori kosong `Shina` baru, dan memastikan servis Ollama + model `qwen3.5:4b` berjalan sehat di Ubuntu.
2. **Tahap 2 — Jiwa, Waktu, & Mood Dasar (`config`, `llm`, `persona`, `state`) + Tes CLI:**
   Menghidupkan kepribadian *playful* anti-penjilat Shina lengkap dengan kesadaran jam *real-time* & perubahan *mood*, lalu mengujinya langsung lewat `shina_cli.py`.
3. **Tahap 3 — Memori 3-Lapis, Rahasia Pribadi, Janji, & Refleksi (`memory`, `engine`):**
   Menyambungkan ingatan jangka panjang `SQLite FTS5`, buku harian rahasia Shina, pengingat janji esok hari, dan siklus refleksi akhir sesi.
4. **Tahap 4 — Saklar `[🎨 Pycairo]` dengan *Mood Gate* (`skills/pycairo_art.py`):**
   Mengintegrasikan kemampuan menggambar vektor dengan validator yang bersih serta logika menerima/menolak sesuai *mood* & waktu.
5. **Tahap 5 — `Shina GUI` Split Modern & Avatar Dinamis Prosedural (`ui/`, `shina_gui.py`):**
   Membangun wajah ekspresif prosedural Shina, *bubble chat streaming*, dan *inline SVG preview* murni tanpa elemen debug.

6. **Tahap 6 — Dunia Harian Shina (*Living Context*):**
   Fondasi dunia harian Shina sudah diimplementasikan: agenda berubah menurut hari dan waktu, konteksnya masuk ke prompt, dan agenda riset dapat memakai hasil pencarian web baca-saja. Daftar di bawah memisahkan bagian yang sudah masuk kode dari pengembangan tambahan.
   - [x] ~~Agenda harian simulasi tersimpan dan berubah menurut tanggal serta waktu.~~
   - [x] ~~Konteks agenda masuk ke prompt; kegiatan hanya diceritakan bila relevan dan tidak diklaim sebagai tindakan nyata.~~
   - [x] ~~Agenda riset memicu pencarian web baca-saja; cuplikan hasil dan sumber disimpan di cache harian.~~
   - [x] ~~Shina menandai kegiatan yang sudah diceritakan agar tidak mengulanginya.~~
   - [ ] Personalisasi pencarian berdasarkan minat Shina dan topik yang memang relevan dengan obrolan, tanpa mengirim detail pribadi yang tidak perlu ke mesin pencari.
   - [ ] Ingatan bertanggal dengan tingkat kepentingan dan pelupaan bertahap: momen kecil makin jarang terpanggil, fakta penting bertahan, dan hal yang sering dibahas kembali menguat.
   - [ ] Perkaya dunia harian dengan kejadian dan agenda yang lebih bervariasi, serta riwayat kegiatan yang lebih panjang dari tujuh hari.
   - [ ] Tingkatkan riset web dari cuplikan hasil pencarian menjadi pembacaan halaman terpilih dengan ringkasan, sumber, dan waktu pengambilan yang tersimpan.
   - [ ] Jaga fokus percakapan: pilih satu hal yang paling nyambung dengan pesan terbaru, bawa kenangan atau agenda lama hanya saat membantu, dan hindari merangkum semua konteks sekaligus.
