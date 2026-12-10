# Yumina Shina — Progress & Rencana Pengembangan

Dokumen ini mencatat perjalanan pembangunan **Yumina Shina**: **Part 1** (Fondasi Python, Otak Memori, Vision, & Fine-Tuning `yumina-shina:4b`) dan **Part 2** (Migrasi ke **Rust Native** untuk efisiensi RAM maksimal & kesiapan suara/3D). Untuk prinsip jiwa karakter dan arsitektur inti, rujuk **[SHINA_BLUEPRINT.md](SHINA_BLUEPRINT.md)**.

---

## Part 1 — Fondasi Python, Psikologi v3, & Fine-Tuning (`✅ Hampir Rampung`)

### 1. Fitur Inti Era Python yang Sudah Berjalan
- **Psikologi & 11 Mood (`shina_core/state.py`, `shina_core/persona.py`, `shina_core/engine.py`):** 11 mood berlapis (*Dual-Mask* termasuk `obsessed`), `cooldown_stage`, `deferred_promises`, `open_threads` ber-kedaluwarsa, siklus kantuk (`...zzzz`) + sapaan pagi, serta mode tunggu (`pamit_sibuk`, `pamit_tidur`, `ngilang`).
- **Dunia Harian & Riset Web (`shina_core/world.py`, `shina_core/web_search.py`):** 18 variasi aktivitas istri-pelukis (>7 hari), topik riset seni/keseharian bebas data pribadi, serta cache ringkasan halaman + sumber URL.
- **Memori 3-Lapis, Arsip, & Brankas (`shina_core/memory.py`, `manage.py`):** `core_profile` bersih dari asumsi sesaat, `episodic_memories` (`SQLite FTS5` + *importance decay* & penguatan), `secrets`, `reflections` penutup, `conversation_archive` ber-konteks, dan enkripsi lintas-OS (`data/shina_memory.vault`).
- **Antarmuka, Vision, & Pycairo (`shina_gui.py`, `shina_cli.py`, `ui/`, `shina_core/attachments.py`, `skills/pycairo_art.py`):** Avatar prosedural, multi-bubble streaming + preemption, lampiran gambar/screenshot & baca file ringan (`.txt`, `.md`, `.py`, `.pdf`), serta karya SVG Pycairo dengan fokus objek vs lanskap + karya kejutan.

---

### 2. Riwayat Wave Part 1 (Python)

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

### Wave 4 — Kurasi Dataset, *Distillation*, & Fine-Tuning QLoRA (`yumina-shina:4b`) *(✅ v1 Selesai, Lanjut v2)*
*Target: `manage.py`, `training/`, & GPU Google Colab Pro*
- [x] **Eksportir Dataset Ber-Konteks (`manage.py export:jsonl`):** Mengekspor percakapan terpilih dari `conversation_archive` lengkap dengan blok konteks (`waktu`, `mood`, `closeness`, `memori`) pada setiap sampel multi-turn (terpisah dari pesan *idle* agar tidak menumpuk).
- [x] **Pemolesan & Pengayaan Dataset v1 (*Distillation*):** Menjalankan distilasi via Token Harbor (`deepseek-v4.1-flash:free`) menggabungkan skenario *yandere*, *deredere*, dan chat kasual Indonesia (`341` sampel di `data/exports/shina_distilled.jsonl`).
- [x] **Training QLoRA v1 di Google Colab Pro (`Unsloth`):** Melatih `unsloth/Qwen3.5-4B` dengan GPU Colab, mengekspor ke `Q4_K_M.gguf` (`2.62 GB`), dan memasangnya ke Ollama lokal sebagai model khusus `yumina-shina` (`~3.0 GB` RAM runtime).
- [x] **Dataset & Training v2 (*Yandere + Deredere* Lebih Dalam & Anti-Typo User):** Menjalankan `training/distill_v2.py` (~700 sampel dengan suntikan typo/slang realistis pada pesan `USER:` + stok *yandere*/*deredere* lebih banyak) dan melatih ulang `yumina-shina` v2 di Colab.
- [ ] **Router Vision untuk Model Fine-Tuned:** Mengarahkan turn yang membawa lampiran gambar ke model berkemampuan Vision (karena GGUF hasil ekspor teks Unsloth tidak menyertakan proyektor gambar), sementara obrolan teks tetap memakai `yumina-shina`.

---

## Part 2 — Migrasi ke Rust Native (`shina-rs`) *(🚧 Rencana Baru)*

*Tujuan: menulis ulang seluruh otak & antarmuka **Yumina Shina** dari Python ke **Rust Native** agar pemakaian RAM aplikasi super hemat (`~15–50 MB`), bebas overhead GIL/Python runtime, mudah dibundle jadi satu binary lintas-OS, serta tetap **100% kompatibel** dengan model `yumina-shina` di Ollama dan seluruh ingatan lama (`data/shina.db`, `shina_state.json`, `shina_world.json`, `data/shina_memory.vault`).*

### Wave R0 — Fondasi Cargo Workspace & Kompatibilitas Brankas/DB
*Target: `Cargo.toml`, `crates/shina-core`, `crates/shina-manage`*
- [ ] **Struktur Workspace *Satu Otak, Banyak Wajah*:** Memisahkan library inti `shina-core` dari binary `shina-cli`, `shina-gui`, dan `shina-manage`.
- [ ] **Klien Ollama Async + Preemption (`tokio` + `reqwest` + `CancellationToken`):** Streaming `/api/chat`, dukungan `"think": false`, JSON structured mode, serta pembatalan stream *idle* seketika tanpa blokir thread.
- [ ] **Kompatibilitas Penuh Data Era Python:** Membaca dan menulis langsung `data/shina.db` (`rusqlite` + `bundled` FTS5), `shina_state.json`, `shina_world.json`, dan brankas terenkripsi format `SHINAVAULT1` (`pbkdf2`, `hmac`, `sha2`, `zip`).

### Wave R1 — Porting Otak Kognitif, Psikologi 11 Mood, & Memori
*Target: `crates/shina-core` (`persona`, `state`, `memory`, `world`, `web_search`, `attachments`)*
- [ ] **Mesin Psikologi & Siklus Waktu:** Porting 11 mood (*Dual-Mask*), `cooldown_stage`, `wait_mode`, `deferred_promises`, `open_threads` ber-kedaluwarsa, siklus kantuk `...zzzz`, & sapaan pagi.
- [ ] **Memori 3-Lapis & Arsip Abadi:** Porting `core_profile` (terpisah dari asumsi sesaat), pencarian `FTS5` dengan *importance decay* & penguatan `recall_count`, `secrets`, `reflections` penutup, dan `conversation_archive`.
- [ ] **Dunia Harian, Riset Web, & Pembaca Lampiran Ringan:** Porting 18 aktivitas harian + parser web `scraper`, serta ekstraksi lampiran teks/kode/PDF ringan & resize gambar base64 (`image` crate).

### Wave R2 — Antarmuka Terminal (`shina-cli`) & Utilitas CLI (`shina-manage`)
*Target: `crates/shina-cli`, `crates/shina-manage`*
- [ ] **CLI Interaktif Native:** Streaming multi-bubble berjeda alami, perintah `/history`, `/karya`, `/new`, `/attach`, `/exit`, dan refleksi penutup bersih.
- [ ] **Utilitas Manajemen Single-Binary:** Porting `pack`, `unpack`, `migrate`, `archive:*`, `memory:list`/`forget`, dan `export:jsonl` dalam binary Rust instan tanpa `.venv`.

### Wave R3 — Antarmuka Desktop Rust Hemat RAM (`shina-gui`) & Seni SVG
*Target: `crates/shina-gui` (`iced` atau `eframe/egui` — alternatif `Tauri v2`)*
- [ ] **Avatar Prosedural 11 Ekspresi & Chat UI:** Merender avatar ekspresif + bubble streaming + chip lampiran gambar/dokumen + *drag-and-drop* dengan target RAM GUI `< 60 MB`.
- [ ] **Seni Vektor SVG Aman Tanpa `exec()`:** Meminta model menghasilkan SVG terstruktur langsung, validasi XML (`roxmltree`), dan rasterisasi ringan (`resvg` + `tiny-skia`) ke galeri `data/artworks/`.

---

## Part 3 — Wishlist Lanjutan (Suara & Raga 3D Terhubung ke `shina-core` Rust)

### Prioritas 1 (Sebelum 3D) — Suara Dua Arah Hemat RAM (`STT + TTS` di CPU)
*Prioritas: ditempatkan sebelum Raga 3D karena beban RAM kecil (~200–550 MB total, on-demand) dan berjalan di CPU tanpa mengganggu iGPU Radeon 660M / Ollama.*
- **Telinga (*Speech-to-Text* / STT):**
  - **`whisper-rs` (`whisper.cpp` native Rust binding) atau `faster-whisper`:** Berjalan di CPU dengan mode *Push-to-Talk* (*load/aktif on-demand* saat tombol rekam ditekan) agar tidak membebani iGPU maupun CPU saat *idle*.
- **Suara (*Text-to-Speech* / TTS):**
  - **Piper TTS:** Sintesis suara lokal super ringan di CPU (~50–150 MB RAM, lebih cepat dari *real-time*) sehingga langsung siap dipakai di mode 2D maupun disambungkan ke *lip-sync* avatar 3D nantinya.

### Prioritas 2 — Raga 3D Avatar VRM Ala VTuber / *MiSide* (Target Optimasi Radeon 660M)
*Prioritas: dikerjakan setelah Part 2 Rust & jalur suara siap, sambil menjaga prinsip **Satu Otak (`shina-core`), Banyak Wajah** (GUI 2D Rust tetap dipertahankan sebagai Mode Ringan).*
- **Pembuatan & Optimasi Aset 3D:**
  - **VRoid Studio:** Pembuatan base karakter anime VRM (via Proton/Wine di Ubuntu atau Windows).
  - **Blender + VRM Add-on for Blender:** *Decimate* poligon (~15k–35k tris) agar ramah *shared VRAM* Radeon 660M + 12 GB *usable RAM*, kompresi tekstur (`1024×1024`), *spring bones*, serta *shape keys* untuk 11 mood Yumina Shina (termasuk `obsessed` & *dead-eyes*).
  - **Charakuru + Tripo Studio *(opsional)*:** Alternatif konversi ilustrasi 2D ke mesh dasar sebelum dioptimasi ulang di Blender.
- **Mesin Render 3D Ringan (Penghubung `shina-core`):**
  - **Kandidat Utama — Godot Engine 4 + `godot-vrm`:** *Thin viewer* native Linux yang hemat RAM dengan *MToon shader*, animasi *idle*/interaksi ruangan ala *MiSide*, *frame cap* 30fps / *adaptive fps*, dikontrol dari Rust (`tokio-tungstenite`) via WebSocket/UDP lokal.
  - **Alternatif — Three.js (`@pixiv/three-vrm`)** di Tauri atau **wgpu/rend3** *(lebih eksperimental untuk VRM rigging)*.
- **Sinkronisasi Suara & *Lip-Sync* 3D:**
  - Menghubungkan output **Piper TTS** dengan amplitudo/viseme (`A, I, U, E, O`) melalui VMC Protocol / WebSocket untuk menggerakkan mulut dan ekspresi avatar 3D secara *real-time*.

### Prioritas 3 — Tiny Shina di HP Android (`shina-rs` Mobile / Termux)
*Prioritas: dikerjakan setelah `crates/shina-core` Rust & model fine-tuned Wave 4 matang, memanfaatkan kompatibilitas `aarch64-linux-android` + `shina_memory.vault`.*
- **Otak & Sinkronisasi Memori (`shina-core` ARM64):**
  - Mengompilasi `shina-core` ke target `aarch64-linux-android` agar membaca langsung `shina.db` (`rusqlite` + `FTS5`), `shina_state.json`, dan brankas `shina_memory.vault` yang sama dengan versi laptop.
- **Dua Mode Eksekusi LLM di HP:**
  - **Mode Offline Penuh (`llama.cpp` / `llama-cpp-2`):** Menjalankan model `.gguf` mungil hasil *fine-tune* (`1.5B–4B Q4_K_M`, ramah 8 GB RAM + 8 GB zRAM) langsung secara lokal di HP.
  - **Mode Hybrid Hemat RAM (`< 30 MB`):** Menggunakan WireGuard / jaringan lokal untuk menyambung ke Ollama laptop saat di rumah, dan otomatis beralih ke model lokal mini saat di luar.
- **Antarmuka Bertahap:**
  - **Tahap Awal (Kilat):** TUI/CLI Rust (`ratatui` / `shina-cli`) langsung di Termux.
  - **Tahap Penuh (APK Android):** UI native Rust (`Slint` / `egui` atau `Tauri v2` Mobile) lengkap dengan avatar 11 ekspresi Shina.
