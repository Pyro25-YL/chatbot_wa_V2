# Eksperimen Load Test & Resource Management (`k6`)

Runner menyimpan CSV, JSON, dan keluaran mentah tiap pengulangan di `experiments/results/<skenario>/<waktu-id>/`. Opsi `--prometheus-url` menambahkan CPU, memori, throttling, OOM, dan restart per container ke ringkasan JSON.

## Cara Menjalankan
```bash
# 1. Smoke test singkat (1 VU, 30 detik)
python experiments/run_experiments.py --smoke --scenario smoke

# 2. Eksperimen penuh (VU 1, 5, 10 × 5 menit × 3 pengulangan)
python experiments/run_experiments.py --scenario ketat --prometheus-url http://localhost:9090
```

Lihat panduan lengkap 3 skenario resource Kubernetes, uji HPA, self-healing, OOMKill, dan inspeksi cgroup v2 di [docs/OS_EXPERIMENTS.md](../docs/OS_EXPERIMENTS.md).
