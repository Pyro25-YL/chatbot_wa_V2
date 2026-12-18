# Model, Dataset, Training & Evaluasi — SHION Akademik v2

Folder `model/` merupakan pusat referensi dataset dan artefak model AI dalam proyek **SHION Akademik v2**:

- **Data latihan dan uji:** `model/data/dataset_wa.jsonl` untuk classifier dan `model/data/uji_sintetis.jsonl` untuk evaluasi. Keduanya didokumentasikan di [README data](data/README.md).
- **Dokumentasi Model & Digest SHA256:** [docs/MODEL_CARD.md](../docs/MODEL_CARD.md)
  - LLM: `qwen2.5:3b` (`Q4_K_M`, [Qwen Research License](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE), digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`)
  - Embedding + Classifier: `intfloat/multilingual-e5-small` (MIT) + `scikit-learn` `LogisticRegression`
- **Kode Training Classifier:** [model/train.py](train.py)
- **Kode Inferensi:** [app/intent-service/app.py](../app/intent-service/app.py) & [app/llm-service/](../app/llm-service/)
- **Kode Evaluasi & Logging MLflow:** [model/evaluate.py](evaluate.py)

## Cara Menjalankan Training & Evaluasi
```bash
python -m pip install -r app/intent-service/requirements.txt -r mlops/eval/requirements.txt

# Training intent classifier (auto-log ke MLflow)
python model/train.py

# Evaluasi end-to-end (validitas JSON, F1 field, exact match tenggat, akurasi & macro-F1 intent)
python model/evaluate.py
```
