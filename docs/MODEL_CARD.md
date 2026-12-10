# Model Card — SHION Akademik v2

## 1. Large Language Model (`llm-service`)
- **Nama Model:** `Qwen2.5-1.5B-Instruct` (`qwen2.5:1.5b-instruct-q4_K_M`)
- **Fallback Ringan:** `Qwen2.5-0.5B` (`qwen2.5:0.5b`)
- **Sumber:** Hugging Face / Ollama Library (`ollama/ollama`)
- **Lisensi:** Apache License 2.0
- **Kuantisasi:** `Q4_K_M` (4-bit)
- **Fungsi di Sistem:**
  - Ekstraksi entitas JSON (`mata_kuliah`, `judul_tugas`, `tenggat`, `hari`) dengan validasi Pydantic + 1x retry otomatis.
  - Generasi respons *scaffolding* & penilaian literasi digital kampus (**CKAI Index 0–10**).
  - Percakapan santai persona Shion.

### Pencatatan Versi & Digest SHA256 Ollama
Jalankan `python services/llm-service/get_model_digest.py` setelah `make init-llm` dan catat hasilnya di tabel berikut:

| Model Tag | Parameter Size | Quantization | Ollama Digest (SHA256) | Tanggal Verifikasi |
| :--- | :--- | :--- | :--- | :--- |
| `qwen2.5:1.5b-instruct-q4_K_M` | `1.5B` | `Q4_K_M` | `<isi_hasil_get_model_digest.py>` | `<YYYY-MM-DD>` |

---

## 2. Embedding & Intent Classifier (`intent-service`)
- **Embedding Model:** `intfloat/multilingual-e5-small`
- **Sumber:** Hugging Face (`intfloat/multilingual-e5-small`)
- **Lisensi:** MIT License
- **Classifier:** `scikit-learn` `LogisticRegression` (`max_iter=1000`, `C=2.0`, `class_weight="balanced"`)
- **Konvensi Input:** Setiap pesan wajib diberi prefix `"query: "` sebelum di-encode.
- **Label Intent (4 Kelas):** `tambah_tugas`, `tanya_jadwal`, `minta_bantuan_belajar`, `obrolan_lain`.
- **Target Evaluasi Proposal:** Akurasi `>= 0.85`, Macro-F1 `>= 0.80`.
