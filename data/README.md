# Dataset Pesan WhatsApp (SHION Akademik v2)

File utama: `data/dataset_wa.jsonl` (format JSON Lines, sudah dianonimkan).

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

## Versioning dengan DVC
```bash
# Inisialisasi DVC (sekali saja)
dvc init

# Track dataset versi v1
dvc add data/dataset_wa.jsonl
git add data/dataset_wa.jsonl.dvc .gitignore
git commit -m "chore(data): track dataset v1"
git tag data-v1

# Saat dataset diperbarui (mis. 300 pesan asli v2)
dvc add data/dataset_wa.jsonl
git add data/dataset_wa.jsonl.dvc
git commit -m "chore(data): update dataset v2 (300 pesan)"
git tag data-v2
```
