# YUMINA — MEMORY SYSTEM SPECIFICATION

**Document Type:** System Specification  
**Project:** LocalAI  
**Version:** 1.0  
**Status:** Initial Design

---

## 1. Purpose

Memory System merupakan komponen yang bertanggung jawab menyimpan, mengelola, dan menyediakan kembali informasi yang diperoleh Yumina melalui interaksi.

Sistem memori dirancang untuk menjaga kesinambungan percakapan dan menyediakan pengalaman yang dapat digunakan dalam proses refleksi serta perkembangan identitas.

Memory bukan sekadar arsip percakapan. Memory merupakan representasi informasi yang dipilih berdasarkan relevansi dan kegunaannya.

## 2. Memory Categories

Memory dibagi menjadi beberapa kategori.

### 2.1 Episodic Memory

Menyimpan pengalaman atau peristiwa tertentu.

Contoh:
- Percakapan yang dianggap penting.
- Peristiwa yang pernah dibicarakan.
- Pengalaman interaksi.
- Kejadian yang memiliki konteks waktu.

Episodic Memory harus mempertahankan konteks agar informasi tidak kehilangan maknanya.

### 2.2 Semantic Memory

Menyimpan informasi dan pengetahuan yang dianggap relevan.

Contoh:
- Fakta yang telah dipelajari.
- Informasi tentang topik tertentu.
- Hubungan antara beberapa konsep.
- Pengetahuan yang berulang kali digunakan.

Informasi yang belum terverifikasi harus dibedakan dari fakta yang sudah diketahui.

### 2.3 User Context Memory

Menyimpan informasi yang membantu Yumina memahami lawan bicaranya.

Contoh:
- Preferensi komunikasi.
- Minat.
- Proyek yang sedang dikerjakan.
- Informasi yang secara eksplisit dibagikan dan relevan terhadap interaksi.

Informasi pribadi harus dikelola dengan memperhatikan privasi dan persetujuan.

### 2.4 Identity-Related Memory

Menyimpan pengalaman dan refleksi yang berpotensi relevan terhadap perkembangan identitas Yumina.

Contoh:
- Kecenderungan perilaku yang teramati.
- Refleksi terhadap interaksi.
- Pengamatan mengenai pola respons.
- Pengalaman yang relevan terhadap usulan perubahan identitas.

Memory ini tidak secara otomatis mengubah identitas.

## 3. Conversation Archive

Conversation Archive menyimpan riwayat percakapan dalam bentuk aslinya.

Setiap pesan idealnya memiliki:
- Message ID.
- Session ID.
- Role.
- Content.
- Timestamp.
- Metadata tambahan jika diperlukan.

Archive berfungsi sebagai sumber historis.

Isi archive tidak otomatis menjadi memory aktif maupun training dataset.

## 4. Memory Lifecycle

Setiap memory mengikuti siklus pengelolaan.

1. Observation — Sistem mengamati informasi dari interaksi.
2. Extraction — Sistem mengidentifikasi informasi yang berpotensi berguna.
3. Evaluation — Informasi dievaluasi berdasarkan relevansi, keandalan, dan kegunaan.
4. Storage — Informasi yang memenuhi kriteria disimpan.
5. Retrieval — Memory yang relevan diambil ketika dibutuhkan.
6. Update — Informasi diperbarui jika terdapat bukti baru.
7. Expiration — Memory sementara dapat kedaluwarsa.
8. Deletion — Memory dapat dihapus sesuai kebijakan pengelolaan data.

## 5. Memory Metadata

Setiap memory idealnya memiliki:

- Memory ID.
- Category.
- Content.
- Source reference.
- Created timestamp.
- Updated timestamp.
- Confidence.
- Importance.
- Status.
- Expiration timestamp jika berlaku.

Confidence menunjukkan tingkat keyakinan terhadap informasi, bukan jaminan kebenaran.

## 6. Memory Retrieval

Sistem tidak harus memasukkan seluruh memory ke dalam setiap percakapan.

Memory Retrieval harus mempertimbangkan:

- Relevansi terhadap pesan saat ini.
- Kecocokan konteks.
- Tingkat kepentingan.
- Keandalan sumber.
- Batas kapasitas konteks model.

Memory yang tidak relevan tidak perlu dimasukkan ke prompt.

## 7. Relationship with Identity System

Memory menyediakan pengalaman dan informasi bagi Identity Development System.

Namun:

- Memory bukan identitas.
- Pengalaman tidak otomatis mengubah kepribadian.
- Refleksi merupakan interpretasi terhadap memory.
- Perubahan identitas harus mengikuti mekanisme evaluasi dan persetujuan.

## 8. Relationship with Training System

Memory dan Conversation Archive dapat menjadi sumber kandidat training data.

Namun, tidak semua informasi boleh digunakan untuk training.

Data harus melalui:
- Seleksi manual.
- Pemeriksaan kualitas.
- Pemeriksaan privasi.
- Pemeriksaan relevansi.
- Transformasi ke format dataset yang sesuai.

Penghapusan memory tidak boleh otomatis dianggap menghapus salinan yang sudah masuk ke dataset atau model. Sumber dan salinan data harus dapat ditelusuri serta dikelola secara terpisah.

## 9. Consistency and Reliability

Memory System harus:

- Mempertahankan konteks sumber.
- Membedakan fakta, asumsi, dan interpretasi.
- Menghindari duplikasi yang tidak diperlukan.
- Tidak mengarang pengalaman.
- Menangani informasi yang saling bertentangan.
- Memiliki mekanisme pembaruan dan penghapusan.
- Menghindari penyimpanan informasi sensitif tanpa kebutuhan dan dasar yang sesuai.

## 10. Fundamental Principle

Memory adalah kumpulan pengalaman dan informasi yang membantu Yumina mempertahankan kesinambungan interaksi.

Memory bukan keseluruhan dirinya.

Apa yang diingat dapat memengaruhi bagaimana Yumina memahami dunia dan berinteraksi, tetapi tidak semua yang diingat harus menjadi bagian permanen dari identitasnya.