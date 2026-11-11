# YUMINA — SYSTEM ARCHITECTURE

**Document Type:** System Architecture Specification  
**Project:** LocalAI  
**Version:** 1.0  
**Status:** Initial Architecture

---

## 1. System Overview

Yumina merupakan sistem AI chatbot yang dibangun menggunakan model bahasa sebagai fondasi pemrosesan utamanya.

Sistem dirancang dengan GUI sebagai antarmuka utama untuk interaksi pengguna.

Arsitektur Yumina memisahkan identitas, percakapan, memori, refleksi, training, dan pengelolaan model agar setiap komponen memiliki tanggung jawab yang jelas.

CLI merupakan antarmuka tambahan untuk eksperimen dan pengujian kemampuan teknis.

## 2. Architectural Principles

Arsitektur Yumina mengikuti prinsip berikut:

1. Consistency — Identitas dan perilaku sistem harus konsisten.
2. Modularity — Setiap komponen memiliki tanggung jawab tersendiri.
3. Separation of Concerns — Memory, identity, reflection, dan training tidak dicampur.
4. Traceability — Perubahan data dan model dapat ditelusuri.
5. Evaluability — Setiap perubahan penting dapat diuji.
6. Controlled Development — Perubahan sistem dan model mengikuti mekanisme persetujuan.
7. Extensibility — Arsitektur dapat dikembangkan tanpa harus membangun ulang seluruh sistem.

## 3. Main Components

### 3.1 User Interface

GUI merupakan antarmuka utama Yumina.

Tanggung jawab:
- Menampilkan percakapan.
- Menerima pesan pengguna.
- Menampilkan respons Yumina.
- Mengelola sesi percakapan.
- Menyediakan akses terhadap fitur sistem.

GUI tidak boleh mengimplementasikan logika inti AI secara terpisah dari Yumina Core.

### 3.2 Yumina Core

Yumina Core merupakan pusat koordinasi sistem.

Tanggung jawab:
- Mengelola alur percakapan.
- Memuat identitas Yumina.
- Mengakses memory yang relevan.
- Mengelola konteks interaksi.
- Berkomunikasi dengan model.
- Mengatur proses refleksi.
- Menghubungkan komponen pendukung.

Core menjadi satu sumber koordinasi untuk seluruh antarmuka Yumina.

### 3.3 Identity System

Mengelola identitas dasar dan representasi karakter Yumina.

Tanggung jawab:
- Memuat Core Identity.
- Mengelola Developed Personality.
- Mengakses Identity Reflection.
- Menyediakan identitas yang konsisten kepada Core.

### 3.4 Memory System

Mengelola pengalaman dan informasi.

Tanggung jawab:
- Menyimpan memory.
- Mengambil memory yang relevan.
- Memperbarui memory.
- Mengelola masa berlaku.
- Mengelola penghapusan.
- Menyediakan sumber informasi untuk refleksi.

### 3.5 Reflection System

Mengelola proses refleksi terhadap pengalaman dan perilaku Yumina.

Tanggung jawab:
- Mengamati pola interaksi.
- Mengidentifikasi kecenderungan.
- Menyusun refleksi.
- Menghasilkan proposal perkembangan identitas.
- Menyediakan alasan dan referensi pendukung.

Reflection tidak boleh mengubah Core Identity secara otomatis.

### 3.6 Model Interface

Menjadi penghubung antara Yumina Core dan model AI.

Tanggung jawab:
- Mengirim prompt dan konteks.
- Menerima respons model.
- Mengelola konfigurasi model.
- Mengelola timeout dan error.
- Mendukung mekanisme streaming.
- Menjaga agar pergantian model tidak merusak komponen lainnya.

### 3.7 Training System

Mengelola proses pembelajaran model.

Tanggung jawab:
- Mengumpulkan kandidat dataset.
- Melakukan kurasi.
- Memvalidasi dataset.
- Menjalankan fine-tuning.
- Mengevaluasi model kandidat.
- Menyiapkan model untuk deployment.

Training tidak berjalan otomatis dari percakapan.

### 3.8 Model Manager

Mengelola versi model dan status deployment.

Tanggung jawab:
- Mencatat model.
- Menyimpan metadata training.
- Mengelola model kandidat.
- Mengaktifkan model yang telah disetujui.
- Mendukung rollback.

### 3.9 CLI

CLI merupakan antarmuka tambahan.

Tanggung jawab:
- Pengujian kemampuan teknis.
- Eksperimen Pycairo.
- Debugging.
- Pengujian model dan komponen tertentu.

CLI menggunakan komponen inti yang sama dengan GUI jika menjalankan fungsi Yumina yang sama.

## 4. Data Architecture

Data dibagi menjadi beberapa kelompok.

### 4.1 Conversation Data

Menyimpan riwayat interaksi dalam Conversation Archive.

### 4.2 Memory Data

Menyimpan informasi dan pengalaman yang telah dievaluasi.

### 4.3 Identity Data

Menyimpan Core Identity, representasi kepribadian, proposal perubahan, dan changelog.

### 4.4 Training Data

Menyimpan dataset kandidat, dataset yang telah disetujui, serta metadata training.

### 4.5 Model Data

Menyimpan metadata versi model, konfigurasi, dan hasil evaluasi.

Setiap kelompok data harus memiliki tanggung jawab dan pengelolaan yang jelas.

## 5. Conversation Lifecycle

Alur interaksi utama:

1. Pengguna mengirim pesan melalui GUI.
2. GUI meneruskan pesan ke Yumina Core.
3. Core memuat identitas dan konteks percakapan.
4. Core mengambil memory yang relevan.
5. Core menyusun konteks untuk model.
6. Model Interface mengirim permintaan ke Qwen.
7. Qwen menghasilkan respons.
8. Core menerima dan memproses respons.
9. GUI menampilkan respons.
10. Percakapan disimpan ke Conversation Archive.
11. Sistem dapat menjalankan ekstraksi memory sesuai kebijakan.

Proses refleksi dan training merupakan proses terpisah dari respons percakapan normal.

## 6. Identity Development Lifecycle

1. Interaksi menghasilkan pengalaman.
2. Memory System menyimpan informasi yang relevan.
3. Reflection System mengamati pola.
4. Reflection menghasilkan proposal.
5. Proposal dievaluasi.
6. Perubahan yang disetujui dicatat.
7. Identity System menyediakan representasi terbaru kepada Core.

## 7. Training Lifecycle

1. Conversation Archive dan sumber lain menyediakan kandidat.
2. Kandidat masuk proses kurasi.
3. Dataset divalidasi.
4. Dataset diberi versi.
5. Training menghasilkan model kandidat.
6. Model kandidat dievaluasi.
7. Model yang disetujui dapat diaktifkan.
8. Model lama tetap tersedia untuk rollback.

## 8. GUI and CLI Relationship

GUI dan CLI merupakan dua antarmuka yang dapat menggunakan Yumina Core.

GUI menjadi antarmuka utama.

CLI digunakan untuk pengujian dan eksperimen teknis.

Keduanya tidak boleh memiliki implementasi identitas, memory, atau komunikasi model yang saling bertentangan.

## 9. Model Independence

Yumina Core tidak boleh terlalu bergantung pada implementasi internal satu model tertentu.

Model Interface menjadi lapisan abstraksi yang memungkinkan pergantian model selama kompatibilitasnya terpenuhi.

Identitas, memory, dan riwayat Yumina tidak boleh hilang hanya karena model dasarnya diganti.

## 10. Reliability and Consistency

Sistem harus:
- Menangani kegagalan model.
- Menangani kegagalan penyimpanan.
- Mempertahankan integritas sesi.
- Menghindari pencampuran konteks antarpercakapan.
- Memiliki pencatatan error.
- Mendukung pemulihan model.
- Memastikan perubahan identitas dapat ditelusuri.
- Memiliki pengujian regresi.

## 11. Development Priorities

Pengembangan dilakukan secara bertahap:

1. Yumina Core dan GUI.
2. Identity Integration.
3. Conversation and Memory Integration.
4. Reflection System.
5. Dataset Curation.
6. Training Pipeline.
7. Model Evaluation and Management.
8. Reasoning and Technical Intelligence.
9. Visual Intelligence.
10. CLI Integration.

Prioritas implementasi tidak berarti pilar Reasoning dan Visual ditinggalkan. Keduanya tetap dikembangkan dan dievaluasi secara paralel sesuai kesiapan fondasi.

## 12. Guiding Principle

Yumina merupakan satu sistem dengan satu identitas dan satu pusat koordinasi.

GUI dan CLI adalah antarmuka, bukan dua Yumina yang berbeda.

Model merupakan fondasi kecerdasan, sedangkan identitas, memori, dan pengalaman membentuk kesinambungan sistem.

Arsitektur ini bertujuan memberikan ruang bagi Yumina untuk berkembang tanpa kehilangan konsistensi dan keterlacakan.@"
__pycache__/
*.py[cod]

.venv/
.venv-*/
venv/

.env
.env.*
!.env.example

*.log
.cache/
"@ | Set-Content .gitignore

git rm -r --cached --ignore-unmatch .venv-qwen .venv-directml core/__pycache__
git add .