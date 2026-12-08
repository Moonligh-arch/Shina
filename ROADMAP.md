# Yumina Shina — Progress & Rencana Pengembangan

Dokumen ini mencatat posisi fitur yang sudah berjalan saat ini serta daftar hal yang akan dibangun berikutnya menuju versi penuh **Yumina Shina**. Untuk prinsip jiwa karakter dan arsitektur inti, rujuk **[SHINA_BLUEPRINT.md](SHINA_BLUEPRINT.md)**.

---

## 1. Fitur yang Sudah Berjalan Saat Ini

- **Psikologi & 10 Mood (`shina_core/state.py`, `shina_core/persona.py`, `shina_core/engine.py`)**
  - 10 mood berlapis (`playful`, `warm`, `chill`, `flustered`, `sad`, `pouty`, `annoyed`, `jealous`, `angry`, `sleepy`), meteran cemburu, `deferred_promises`, dan mode tunggu mandiri (`pamit_sibuk`, `pamit_tidur`, `ngilang`).
- **Dunia Harian Awal (`shina_core/world.py`, `shina_core/web_search.py`)**
  - Agenda harian tersimpan per tanggal dan fase waktu (`pagi`, `siang/sore`, `malam`), pencarian web baca-saja untuk topik riset, serta penanda cerita agar tidak diulang-ulang.
- **Memori 3-Lapis & Brankas (`shina_core/memory.py`, `manage.py`)**
  - `core_profile`, `episodic_memories` (`SQLite FTS5`), `secrets` bertingkat sesuai `closeness`, `reflections`, serta enkripsi lintas-OS (`data/shina_memory.vault`).
- **Antarmuka Desktop & CLI (`shina_gui.py`, `shina_cli.py`, `ui/`, `skills/pycairo_art.py`)**
  - Avatar prosedural dinamis 10 ekspresi, chat streaming, galeri & kartu pratinjau SVG karya Pycairo dengan *mood gate*.

---

## 2. Daftar Rencana Pengembangan Berikutnya

### Wave 0 — Identitas **Yumina Shina** & Arsip Percakapan Ber-Konteks *(✅ Selesai)*
*Fokus: menyatukan identitas karakter dan memastikan seluruh riwayat obrolan tersimpan utuh sebagai tabungan dataset.*
- [x] **Penyatuan Nama Penuh `Yumina Shina`:**
  - Memperbarui identitas karakter menjadi **Yumina Shina** (akrab dipanggil *Shina* maupun *Yumina*), termasuk judul jendela GUI, header CLI, `persona.py`, `README.md`, dan `SHINA_BLUEPRINT.md`.
- [x] **Tabel `conversation_archive` Permanen (Terinspirasi `legacy_v1`):**
  - Memisahkan daftar sesi aktif di layar (`MAX_SESSIONS = 5`) dari arsip percakapan abadi agar pesan lama tidak ikut terhapus saat sesi berganti.
- [x] **Perekaman *Context Snapshot* per Giliran Chat:**
  - Menyimpan konteks pemicu bersama setiap balasan (`jam/fase hari`, `mood`, `energy`, `closeness`, `wait_mode`, `memori relevan`, dan `agenda harian aktif`) agar data masa depan punya konteks utuh saat dipakai training.
- [x] **Penanda Kurasi Dataset (`curation_status` & Koreksi Balasan):**
  - Menambahkan status kurasi (`raw`, `approved`, `rejected`) dan kolom balasan hasil polesan agar obrolan tes atau jawaban kurang pas tidak mencemari dataset.
- [x] **Penyemayaman Arsip Generasi 2 (`legacy_v2/`) & Blueprint v3:**
  - Mengarsipkan dokumen, prompt, dan psikologi era Shina v2 sebelum perombakan karakter ke **Yumina Shina v3**.

### Wave 1 — Jiwa v3 (*Mashiro × Dual-Mask Yandere Wife*), Multi-Bubble, & *Preemption* *(✅ Selesai)*
*Target: `persona.py`, `state.py`, `world.py`, `llm.py`, `engine.py`, `skills/pycairo_art.py`, `ui/avatar_canvas.py`, `ui/chat_view.py`, `ui/main_window.py`, `shina_cli.py`*
- [x] **Rombak Persona *Dual-Mask* & Dunia Harian Istri-Pelukis (`persona.py`, `world.py`, `pycairo_art.py`):**
  - Menggeser gaya bahasa menjadi obrolan akrab **suami–istri (rumah/kafe)** dengan **DNA kepolosan pelukis ala Shiina Mashiro**, serta mekanisme **2 Topeng** (*Sunny Domestic Wife* vs *Contextual Innocent-Yandere & Freaky*), sambil menjaga fokus ke satu hal paling nyambung dengan pesan terbaru dan hemat emoji.
- [x] **Mood Ke-11 `obsessed` & Psikologi Bawah Sadar/Idle v3 (`state.py`, `engine.py`, `avatar_canvas.py`):**
  - Menambah mood `obsessed` (`🖤💞 Manja Posesif`) beserta ekspresi mata fokus/merona di avatar prosedural, menyelaraskan jalur *idle* & alam bawah sadar dengan dua topeng kontekstual (*manis-freak* polos vs *dingin-posesif* tanpa meledak).
- [x] **Multi-Bubble Chat (`ui/chat_view.py`, `ui/main_window.py`, `shina_cli.py`):**
  - Membentuk balasan secara dinamis (1 hingga 8+ gelembung berjeda alami `~0.38–0.98s` sesuai mood, probabilitas, dan struktur kalimat/klausa) sehingga tidak kaku selalu 1 atau selalu 2 gelembung.
- [x] **Fase Dingin-Posesif Bertahap (`state.py`, `engine.py`):**
  - Menambahkan `cooldown_stage` agar saat mood `angry` / `jealous` / `pouty`, Yumina Shina merespons singkat-dingin terlebih dahulu sebelum melunak bertahap.
- [x] **Chat Preemption (`llm.py`, `engine.py`, `ui/main_window.py`):**
  - Membatalkan pemrosesan maupun stream celetukan *idle* seketika saat pengguna mengetik atau mengirim pesan baru.

### Wave 2 — Ketajaman Ingatan, *Open Threads*, & Dunia Harian Lanjutan *(✅ Selesai)*
*Target: `state.py`, `memory.py`, `world.py`, `web_search.py`, `engine.py`, `manage.py`*
- [x] **Pemisahan Fakta Nyata vs Asumsi Sesaat:** Menjaga agar dugaan cemburu/obsesi/overthinking sesaat tidak masuk ke `core_profile` permanen.
- [x] **Tagih Cerita Kemarin (`open_threads` ber-kedaluwarsa):** Mencatat urusan menggantung pengguna agar Yumina Shina menanyakan kelanjutannya keesokan harinya.
- [x] **Pelupaan Bertahap (*Importance Decay*):** Momen kecil memudar perlahan, sedangkan fakta penting dan topik yang sering dibahas semakin kuat.
- [x] **Pengayaan Dunia Harian & Riset Web:** Memperluas variasi agenda harian istri-pelukis (>7 hari), menyesuaikan pencarian web dengan minat seni/keseharian Yumina Shina tanpa mengirim detail pribadi, serta menyimpan ringkasan halaman terpilih beserta sumbernya.
- [x] **Perbaikan Refleksi Penutup & Utilitas Memori CLI:** Memastikan refleksi tersimpan bersih saat aplikasi ditutup + perintah `manage.py memory:list` dan `memory:forget <id>`.
- [x] **Siklus Kantuk Realistis, Ketiduran (`...zzzz`), & Sapaan Pagi:** Menambahkan persentase kantuk bertahap sehingga di ambang tinggi Yumina Shina bisa ketiduran sendiri (berhenti mengirim chat *idle* dan hanya membalas gumaman tidur singkat seperti `...zzzz` bila diajak bicara larut malam), lalu menyapa hangat keesokan paginya.

### Wave 3 — Mata Vision, Baca File, & Seni Pycairo Pintar *(✅ Selesai)*
*Target: `llm.py`, `engine.py`, `skills/pycairo_art.py`, `ui/chat_view.py`, `ui/main_window.py`*
- [x] **Lampiran Gambar di GUI (*Multimodal Vision*):** Memanfaatkan fitur Vision bawaan `qwen3.5:4b` lewat tombol lampirkan gambar agar Yumina Shina dapat melihat dan mengomentari foto atau screenshot.
- [x] **Lampiran Dokumen / Baca File Ringan:** Ekstraksi teks ringan di Python untuk file teks/kode/dokumen (`.txt`, `.md`, `.py`, `.pdf` ringan) tanpa *embedding* atau model tambahan yang memakan RAM.
- [x] **Deteksi Niat Gambar Lebih Halus & Karya Kejutan:** Mengganti filter kata pemicu yang kaku, merapikan komposisi fokus objek vs lanskap, serta memberi peluang Yumina Shina mengirim gambar kejutan di momen spesial.

### Wave 4 (Dimundurkan) — Kurasi Dataset, *Distillation*, & Fine-Tuning QLoRA (`yumina-shina:4b`)
*Status: ditunda dulu untuk memberi ruang tambahan fitur baru sebelum tahap training.*
*Target: `manage.py` & pipeline training Google Colab Pro*
- [ ] **Eksportir Dataset Ber-Konteks (`manage.py export:jsonl`):** Mengekspor percakapan terpilih dari `conversation_archive` lengkap dengan blok konteks (`waktu`, `mood`, `closeness`, `memori`) pada setiap sampel multi-turn.
- [ ] **Pemolesan & Pengayaan Dataset (*Distillation*):** Memperbaiki sampel percakapan lama yang kurang natural serta memperkaya variasi skenario dialog sesuai karakter Yumina Shina (~400–600 percakapan terkurasi).
- [ ] **Training QLoRA di Google Colab Pro (`Unsloth`):** Melatih model `4B` menggunakan GPU Colab Pro, mengekspor hasil ke format `.gguf`, dan memasangnya ke Ollama lokal sebagai model khusus `yumina-shina`.

---

## 3. Wishlist Masa Depan (Setelah Otak & Memori Matang)

### Prioritas 1 (Sebelum 3D) — Suara Dua Arah Hemat RAM (`STT + TTS` di CPU)
*Prioritas: ditempatkan sebelum Raga 3D karena beban RAM kecil (~200–550 MB total, on-demand) dan berjalan di CPU tanpa mengganggu iGPU Radeon 660M / Ollama.*
- **Telinga (*Speech-to-Text* / STT):**
  - **`faster-whisper` (`tiny`/`base` int8) atau `whisper.cpp`:** Berjalan di CPU dengan mode *Push-to-Talk* (*load/aktif on-demand* saat tombol rekam ditekan) agar tidak membebani iGPU maupun CPU saat *idle*.
- **Suara (*Text-to-Speech* / TTS):**
  - **Piper TTS:** Sintesis suara lokal super ringan di CPU (~50–150 MB RAM, lebih cepat dari *real-time*) sehingga langsung siap dipakai di mode 2D maupun disambungkan ke *lip-sync* avatar 3D nantinya.

### Prioritas 2 — Raga 3D Avatar VRM Ala VTuber / *MiSide* (Target Optimasi Radeon 660M)
*Prioritas: dikerjakan setelah Wave 2–4 & jalur suara siap, sambil menjaga prinsip **Satu Otak (`Shina Core`), Banyak Wajah** (GUI 2D tetap dipertahankan sebagai Mode Ringan).*
- **Pembuatan & Optimasi Aset 3D:**
  - **VRoid Studio:** Pembuatan base karakter anime VRM (via Proton/Wine di Ubuntu atau Windows).
  - **Blender + VRM Add-on for Blender:** *Decimate* poligon (~15k–35k tris) agar ramah *shared VRAM* Radeon 660M + 12 GB *usable RAM*, kompresi tekstur (`1024×1024`), *spring bones*, serta *shape keys* untuk 11 mood Yumina Shina (termasuk `obsessed` & *dead-eyes*).
  - **Charakuru + Tripo Studio *(opsional)*:** Alternatif konversi ilustrasi 2D ke mesh dasar sebelum dioptimasi ulang di Blender.
- **Mesin Render 3D Ringan (Penghubung `shina_core`):**
  - **Kandidat Utama — Godot Engine 4 + `godot-vrm`:** *Thin viewer* native Linux yang hemat RAM dengan *MToon shader*, animasi *idle*/interaksi ruangan ala *MiSide*, *frame cap* 30fps / *adaptive fps*, dikontrol dari Python via WebSocket/UDP lokal.
  - **Alternatif — `QWebEngineView` + Three.js (`@pixiv/three-vrm`)** *(lebih boros RAM karena Chromium)* atau **Qt Quick 3D / `moderngl`** *(hemat RAM tapi *rigging* & VRM parser manual)*.
- **Sinkronisasi Suara & *Lip-Sync* 3D:**
  - Menghubungkan output **Piper TTS** dengan amplitudo/viseme (`A, I, U, E, O`) melalui VMC Protocol / WebSocket untuk menggerakkan mulut dan ekspresi avatar 3D secara *real-time*.
