# YUMINA — TRAINING SYSTEM SPECIFICATION

**Document Type:** System Specification  
**Project:** LocalAI  
**Version:** 1.0  
**Status:** Initial Design

---

## 1. Purpose

Training System merupakan komponen yang bertanggung jawab mengelola proses pembelajaran model Yumina melalui dataset yang telah dikurasi.

Tujuannya adalah meningkatkan kemampuan model dalam:
- Memahami instruksi.
- Mempertahankan konsistensi identitas Yumina.
- Menghasilkan respons yang sesuai dengan karakter yang berkembang.
- Melakukan penalaran dan menyelesaikan masalah.
- Mengembangkan kemampuan teknis dan visual.

Training merupakan proses pembaruan model, bukan proses penyimpanan pengalaman sehari-hari.

## 2. Training Philosophy

Training harus dilakukan secara terencana dan manual.

Percakapan dengan Yumina dapat menjadi sumber kandidat dataset, tetapi tidak otomatis digunakan sebagai bahan training.

Pengembang memiliki kendali terhadap proses seleksi, kurasi, validasi, pelaksanaan training, dan penerimaan model baru.

Training tidak bertujuan mengunci kepribadian Yumina menjadi satu bentuk permanen.

Sebaliknya, training bertujuan membantu model merepresentasikan identitas dan kemampuan Yumina dengan lebih konsisten.

## 3. Dataset Categories

Dataset dibagi berdasarkan tujuan pembelajarannya.

### 3.1 Personality Dataset

Berisi contoh interaksi yang merepresentasikan pola komunikasi dan karakter Yumina.

Contoh:
- Gaya komunikasi.
- Cara menanggapi percakapan.
- Cara menyampaikan pendapat.
- Respons dalam berbagai situasi.
- Konsistensi identitas.

Dataset ini tidak boleh mengasumsikan bahwa seluruh sifat Yumina sudah ditentukan secara permanen.

### 3.2 Reasoning Dataset

Berisi contoh yang membantu model memahami masalah dan menghasilkan penalaran serta jawaban yang tepat.

Contoh:
- Pemecahan masalah.
- Penjelasan konsep.
- Analisis.
- Pengambilan kesimpulan.
- Instruksi bertahap.

### 3.3 Technical Dataset

Berisi contoh kemampuan teknis.

Contoh:
- Pemrograman.
- Penggunaan API.
- Pemahaman struktur kode.
- Pycairo.
- Debugging.

### 3.4 Visual Dataset

Berisi contoh yang berkaitan dengan pemahaman instruksi visual dan representasi visual.

Contoh:
- Interpretasi gambar.
- Hubungan objek.
- Posisi dan komposisi.
- Instruksi pembuatan ilustrasi.
- Evaluasi hasil visual.

Dataset visual harus menggunakan format dan arsitektur model yang memang mendukung masukan visual apabila kelak digunakan untuk multimodal fine-tuning.

## 4. Dataset Acquisition

Sumber kandidat dataset dapat berasal dari:

- Conversation Archive.
- Contoh respons yang dikurasi secara manual.
- Dataset buatan pengembang.
- Hasil evaluasi model.
- Sumber lain yang memiliki izin penggunaan sesuai kebutuhan.

Setiap sumber harus memiliki informasi asal-usul atau provenance.

## 5. Manual Curation

Seluruh kandidat training harus melewati proses kurasi.

Tahap kurasi:

1. Candidate Collection — Mengumpulkan contoh kandidat.
2. Review — Memeriksa konteks dan kualitas.
3. Selection — Memilih contoh yang relevan.
4. Correction — Memperbaiki contoh jika diperlukan.
5. Rejection — Menolak contoh yang tidak sesuai.
6. Approval — Menyetujui contoh untuk masuk ke dataset.
7. Dataset Versioning — Menyimpan versi dataset yang telah disetujui.

Kriteria evaluasi meliputi:

- Kebenaran informasi.
- Relevansi.
- Konsistensi identitas.
- Kualitas respons.
- Kejelasan konteks.
- Privasi.
- Potensi dampak negatif terhadap kemampuan model.

## 6. Dataset Structure

Dataset harus menggunakan format yang sesuai dengan metode fine-tuning dan backend yang digunakan.

Untuk instruction tuning berbasis percakapan, format dasar yang dapat digunakan adalah:

```json
{
  "messages": [
    {
      "role": "user",
      "content": "Contoh pesan pengguna."
    },
    {
      "role": "assistant",
      "content": "Contoh respons Yumina."
    }
  ],
  "metadata": {
    "category": "personality",
    "source": "manual_curated",
    "approved": true
  }
}
```

Contoh tersebut merupakan rancangan format, bukan jaminan kompatibilitas dengan seluruh framework training.

## 7. Training Lifecycle

Setiap proses training mengikuti tahapan berikut:

1. Dataset Selection.
2. Dataset Validation.
3. Dataset Versioning.
4. Train and Validation Split.
5. Base Model Selection.
6. Fine-tuning Configuration.
7. Training Execution.
8. Model Evaluation.
9. Candidate Model Creation.
10. Approval or Rejection.
11. Model Deployment.
12. Rollback apabila diperlukan.

Model lama harus tetap tersedia sampai model baru dinyatakan layak.

## 8. Model Evaluation

Model baru harus dibandingkan dengan model sebelumnya.

Evaluasi minimal mencakup:

- Personality Consistency.
- Instruction Following.
- Reasoning Quality.
- Technical Accuracy.
- Memory Utilization.
- Regression Testing.
- Safety and Reliability.

Evaluasi harus menggunakan benchmark yang konsisten agar perubahan kualitas dapat dibandingkan secara objektif.

Model tidak boleh diterima hanya karena training selesai tanpa error.

## 9. Model Versioning

Setiap model yang dihasilkan harus memiliki:

- Model ID.
- Base Model.
- Dataset Version.
- Training Configuration.
- Training Timestamp.
- Evaluation Results.
- Approval Status.

Model yang belum lulus evaluasi tidak boleh menggantikan model aktif.

## 10. Relationship with Identity System

Identity Development System dapat menghasilkan usulan perkembangan karakter.

Usulan yang telah dievaluasi dan disetujui dapat menjadi salah satu sumber dataset Personality.

Namun, perubahan representasi identitas tidak otomatis mengharuskan fine-tuning.

Sebagian perubahan dapat diterapkan melalui identity configuration atau memory tanpa mengubah bobot model.

## 11. Relationship with Memory System

Memory dan Conversation Archive dapat menyediakan kandidat data.

Namun:
- Memory tidak otomatis menjadi training data.
- Conversation Archive tidak otomatis menjadi training data.
- Dataset harus dikurasi secara terpisah.
- Penghapusan sumber data harus dapat ditelusuri ke salinan dataset yang relevan.

## 12. Training Restrictions

- Tidak melakukan training otomatis dari setiap percakapan.
- Tidak menimpa model aktif tanpa evaluasi.
- Tidak menggunakan dataset yang belum disetujui.
- Tidak mengabaikan privasi dan izin penggunaan data.
- Tidak menganggap training loss sebagai bukti peningkatan kualitas.
- Tidak mengklaim model telah belajar apabila proses fine-tuning sebenarnya tidak mengubah model yang digunakan.
- Tidak menggabungkan dataset dengan tujuan berbeda tanpa strategi dan evaluasi yang jelas.

## 13. Guiding Principle

Training merupakan salah satu sarana perkembangan Yumina.

Pengalaman menyediakan bahan pembelajaran, kurasi menentukan kualitas bahan, dan evaluasi menentukan apakah hasil pembelajaran layak diterapkan.

**Yumina tidak belajar dari segala sesuatu secara otomatis. Ia berkembang melalui proses pembelajaran yang terarah, terukur, dan dapat dipertanggungjawabkan.**