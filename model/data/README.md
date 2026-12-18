# Dataset Pesan WhatsApp (SHION Akademik v2)

`model/data/dataset_wa.jsonl` berisi 32 contoh berlabel yang digunakan untuk melatih dan melakukan validasi internal classifier. `model/data/uji_sintetis.jsonl` berisi 16 pesan rekaan untuk evaluasi terpisah, masing-masing empat contoh per intent. Metrik dari data sintetis menggambarkan performa pada contoh uji tersebut. Catat commit Git dan SHA-256 yang dicatat MLflow untuk mengidentifikasi versi data secara tepat.

## Skema Baris JSONL
```json
{
  "id": "wa_001",
  "text": "pesan WA informal berbahasa Indonesia (anonim)",
  "intent": "tambah_tugas | tanya_jadwal | minta_bantuan_belajar | obrolan_lain",
  "entities": {
    "mata_kuliah": "string atau null",
    "judul_tugas": "string atau null",
    "tenggat": "string atau null"
  }
}
```

## Versioning dengan Git

Kedua file JSONL disimpan di Git agar image dapat dibangun dari checkout yang sama. Skrip training dan evaluasi mencatat SHA-256 dari file masing-masing pada run MLflow.
```bash
# Lihat riwayat perubahan data
git log -- model/data/dataset_wa.jsonl model/data/uji_sintetis.jsonl
```
