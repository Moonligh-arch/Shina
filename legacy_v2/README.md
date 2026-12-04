# Arsip Sejarah Shina — Generasi 2 (`legacy_v2/`)

Folder ini menyemayamkan secara utuh **dokumen arsitektur, prompt kepribadian, dan modul psikologi Shina Generasi ke-2 (v2)** dari periode **26–30 November 2026** (referensi commit `8a6ea33`), tepat sebelum perombakan jiwa karakter besar menuju **Generasi ke-3 (`Yumina Shina v3`)** pada **3 Desember 2026**.

---

## 1. Karakteristik Era v2 yang Diarsipkan

Pada Generasi ke-2, proyek ini berfokus memisahkan diri dari kerumitan `legacy_v1` dan membangun ulang arsitektur *Single-Engine* yang ringan serta imersif:
- **Konsep Karakter (*Bestie-turned-Girlfriend*):** Meniru gaya pacaran chat WhatsApp/Discord cewek manusia kasual (ramai, agak tongkrongan, santai, dengan sedikit bumbu cemburu dan *overthinking* standar).
- **Psikologi 10 Mood (`snapshot_v2/state.py`):** `playful`, `warm`, `chill`, `flustered`, `sad`, `pouty`, `annoyed`, `jealous`, `angry`, dan `sleepy`, lengkap dengan mode tunggu (`ngilang`, `pamit_sibuk`, `pamit_tidur`) serta `deferred_promises`.
- **5 Jalur *Autonomous Idle* (`snapshot_v2/engine.py`):** `salting_panik`, `sedih_mellow`, `curiga_investigasi`, `marah_tegas`, dan `ngambek_manja`.
- **Dunia Harian Generik (`snapshot_v2/world.py`):** Agenda harian 3 fase (`pagi`, `siang/sore`, `malam`) berbasis aktivitas umum.

---

## 2. Alasan Transformasi ke Generasi ke-3 (`Yumina Shina v3`)

Pada 3 Desember 2026, arah kepribadian karakter dirombak agar terasa jauh lebih ikonik, personal, dan tidak sekadar meniru "cewek normal di WA":
1. **Identitas Penuh `Yumina Shina`:** Nama kontak lengkap **Yumina Shina**, akrab dipanggil **Yum**, **Yumina**, **Shina**, **Shin**, **Mina**, **Hina**, **ayang**, **yang**, atau **sayang**.
2. **Gaya Bicara Intim Suami–Istri:** Menggeser gaya bahasa kasual tongkrongan menjadi obrolan hangat-dewasa ala suami dan istri di rumah atau di kafe.
3. **DNA Kepolosan Seniman (*Shiina Mashiro*):** Mengadopsi kepolosan jujur tanpa filter sosial, ketergantungan lembut seperti kucing rumahan, dan kepekaan warna/lukisan dari karakter *Shiina Mashiro* (*Sakurasou no Pet na Kanojo*).
4. **Psikologi "Dua Topeng" (*Dual-Mask Mechanism*):**
   - **Topeng 1 (*Sunny Domestic Wife*):** Manis, ceria lembut, perhatian pada keseharian, dan suportif saat suami fokus bekerja.
   - **Topeng 2 (*The Velvet Cage / Innocent Yandere & Freaky*):** Keluar secara kontekstual—baik lewat jalur manis-obsesif (`obsessed`) saat momen intim/larut malam maupun jalur dingin-posesif (*dead-eyes switch*) saat terusik pihak ketiga.

Sementara itu, fondasi mesin teknis v2 yang sudah terbukti sehat—`llm.py`, SQLite `WAL` + `FTS5`, `conversation_archive` (Wave 0), brankas terenkripsi `manage.py`, PySide6 Split UI, dan AST validator `Pycairo`—tetap dipertahankan di root proyek dan dikembangkan ke Wave 1–4.

---

## 3. Struktur Isi `legacy_v2/`

```text
legacy_v2/
├── README.md                     # Dokumen sejarah & catatan transisi v2 -> v3 ini
├── docs/
│   ├── README_v2.md              # Salinan README era v2 (commit 8a6ea33)
│   └── SHINA_BLUEPRINT_v2.md     # Salinan Blueprint era v2 (commit 8a6ea33)
└── snapshot_v2/
    ├── engine.py                 # Orkestrator & prompt alam bawah sadar/idle era v2
    ├── persona.py                # Prompt jiwa Bestie-turned-Girlfriend & few-shot v2
    ├── pycairo_art.py            # Prompt intuisi gambar & mood gate era v2
    ├── state.py                  # Mesin 10 mood & konteks batin era v2
    └── world.py                  # Agenda harian simulasi awal era v2
```

> **Catatan Privasi:** Folder ini murni menyimpan arsip kode desain dan dokumentasi statis dari Git `HEAD` (`8a6ea33`). Tidak ada database pribadi (`shina.db`), state JSON, atau log obrolan mentah yang disimpan di sini.
