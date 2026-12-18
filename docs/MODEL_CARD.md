# Model Card — SHION Akademik v2

## 1. Large Language Model (`llm-service`)
- **Nama Model:** `Qwen2.5-3B-Instruct` (`qwen2.5:3b`, 3.1B parameter, kuantisasi `Q4_K_M`)
- **Fallback Ringan:** `Qwen2.5-0.5B` (`qwen2.5:0.5b`)
- **Sumber:** [Qwen2.5-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct) dan [build Q4_K_M di Ollama Library](https://ollama.com/library/qwen2.5%3A3b-instruct-q4_K_M)
- **Lisensi bobot 3B:** [Qwen Research License Agreement](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE)
- **Kuantisasi:** `Q4_K_M` (4-bit, ukuran bobot ~1.93 GB)
- **Catatan Perubahan dari Proposal:** Ditingkatkan dari `Qwen2.5-1.5B-Instruct` ke `Qwen2.5-3B` (`Q4_K_M`, ~1.93 GB) berdasarkan uji coba langsung di WhatsApp untuk meningkatkan konsistensi Bahasa Indonesia, kepatuhan skema JSON, dan kualitas *scaffolding* CKAI, sembari tetap muat dijalankan di CPU lokal (< 2 GB bobot).
- **Fungsi di Sistem:**
  - Ekstraksi entitas JSON (`mata_kuliah`, `judul_tugas`, `tenggat`, `hari`) dengan validasi Pydantic + 1x retry otomatis.
  - Generasi *Analisis Singkat* & *Pertanyaan Scaffolding* pendamping skor deterministik **CKAI Index (0.0–10.0)**.
  - Percakapan santai persona Shion.

### Pencatatan Versi & Digest SHA256 Ollama (Terverifikasi)

| Model Tag | Parameter Size | Quantization | Ukuran | Ollama Digest (SHA256) | Tanggal Verifikasi |
| :--- | :---: | :---: | :---: | :--- | :---: |
| `qwen2.5:3b` | `3.1B` | `Q4_K_M` | `1.93 GB` | `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b` | `2026-12-15` |

---

## 2. Embedding & Intent Classifier (`intent-service`)
- **Embedding Model:** `intfloat/multilingual-e5-small` (~118M parameter)
- **Sumber:** [`intfloat/multilingual-e5-small` di Hugging Face](https://huggingface.co/intfloat/multilingual-e5-small)
- **Lisensi:** MIT License
- **Classifier:** `scikit-learn` `LogisticRegression` (`max_iter=1000`, `C=2.0`, `class_weight="balanced"`)
- **Konvensi Input:** Setiap pesan wajib diberi prefix `"query: "` sebelum di-encode.
- **Label Intent (4 Kelas):** `tambah_tugas`, `tanya_jadwal`, `minta_bantuan_belajar`, `obrolan_lain`.
- **Target Evaluasi Proposal:** Akurasi `>= 0.85`, Macro-F1 `>= 0.80`.
