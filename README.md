# SHION Akademik v2

Arsitektur microservice untuk asisten akademik & literasi digital kampus (**CKAI**) berbasis WhatsApp (`@whiskeysockets/baileys`), FastAPI, Intent Classifier (`multilingual-e5-small` + `scikit-learn`), Ollama (`qwen2.5:3b` `Q4_K_M`), PostgreSQL, MLflow, Prometheus/Grafana, dan Kubernetes (`kind`).

Proyek ini disusun untuk memenuhi UAS Sistem Operasi — Prodi S1 Kecerdasan Artifisial, Universitas Negeri Surabaya (UNESA) dan dirilis di bawah [MIT License](LICENSE).

---

## Tim & Pembagian Peran

| No | Nama Anggota | NIM | Peran & Konsep yang Ditangani |
| :---: | :--- | :--- | :--- |
| 1 | **Mutia Alma Sovia** | `25032014058` | **AI:** Model `qwen2.5:3b` & `multilingual-e5-small`, dataset uji, script inferensi & evaluasi. **Resource Management:** Profiling awal, analisis CFS & CPU throttling, memori & OOM killer. |
| 2 | **Yoga Candra Putra** | `25032014053` | **Docker:** Multi-stage Dockerfile non-root, `docker-compose.yml`, image di GHCR. **Kubernetes:** Manifest, probe, HPA, cluster `kind`, uji *self-healing*. **Resource Management:** `requests`/`limits` skenario, analisis cgroups, namespaces & sinyal. |
| 3 | **Muhammad Ibnu Reza** | `25032014031` | **MLOps:** MLflow, DVC, `Makefile`, Prometheus & Grafana. **Antarmuka:** `chat-simulator` Web UI. **Resource Management:** Script load test `k6`, data latency `p95`/`p99`, dashboard utilisasi CPU & memori. |

---

## Arsitektur & Daftar 7 Service

Lihat diagram arsitektur dan tabel ukuran image lengkap di [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

| Service | Teknologi | Port | Fungsi Utama |
| :--- | :--- | :---: | :--- |
| `wa-gateway` | Node.js + `@whiskeysockets/baileys` + Express | `3001` | Koneksi WhatsApp (`replicas: 1`), forward pesan masuk ke `shion-api`, endpoint `/send`, `/send-document`, `/groups`, `/healthz`, `/readyz`. |
| `shion-api` | Python FastAPI + APScheduler + `prometheus-client` | `8000` | Orkestrator utama (`/webhook/message`), validasi JSON LLM (1x retry), kalkulator CKAI deterministik + *scaffolding*, rekap Excel, ekspor `.ics`, dan cron reminder. |
| `intent-service` | Python FastAPI + `multilingual-e5-small` + `scikit-learn` | `8001` | Klasifikasi 4 intent pesan WA (`POST /predict`) dengan prefix `"query: "` dan metrik Prometheus (`/metrics`). |
| `llm-service` | Ollama (`qwen2.5:3b` `Q4_K_M`) | `11434` | Inferensi LLM lokal untuk ekstraksi JSON entitas tugas/jadwal, *Analisis Singkat* & *Scaffolding* CKAI, dan chat persona Shion. |
| `chat-simulator` | Python FastAPI + HTML/JS | `8080` | Web UI cadangan demo (mirip WhatsApp) yang menembak langsung `shion-api` `/webhook/message`. |
| `postgres` | PostgreSQL 16 (`absensi_KA` & `mlflow`) | `5432` | Penyimpanan data akademik (`kelas`, `jadwal`, `tugas`, `log_absensi`, `ckai_sessions`, `chat_history`) dan backend MLflow. |
| `mlflow` | MLflow Tracking Server | `5000` | Pencatatan eksperimen training `intent-service` dan evaluasi AI (`scripts/eval/`). |

---

## Struktur Direktori

```text

.
├── .github/workflows/     # CI GitHub Actions (validasi sintaks, YAML, Docker build)
├── services/
│   ├── wa-gateway/        # Node.js + Baileys + Express (non-root Dockerfile)
│   ├── shion-api/         # FastAPI + APScheduler + CKAI + Prometheus (non-root Dockerfile)
│   ├── intent-service/    # FastAPI + e5-small + scikit-learn (CPU-only non-root Dockerfile)
│   ├── llm-service/       # Konfigurasi Ollama & helper SHA256 digest
│   └── chat-simulator/    # Web UI simulator (non-root Dockerfile)
├── db/                    # Skema PostgreSQL (00_create_databases.sql, 01_schema.sql, 02_seed_admin.sql, 03_seed_demo_jadwal.sql)
├── data/                  # Dataset JSONL pesan WA & panduan DVC
├── scripts/
│   ├── eval/              # Evaluasi AI & logging ke MLflow
│   └── loadtest/          # Script k6 & runner 3x pengulangan
├── k8s/
│   ├── kind-config.yaml   # Cluster kind 1 control-plane + 2 worker
│   ├── setup-kind.sh      # Setup kind + metrics-server (--kubelet-insecure-tls)
│   ├── base/              # Namespace, ConfigMap, Secret, PVC, StatefulSet, Deployment, Service

│   ├── hpa/               # HPA (autoscaling/v2, maxReplicas: 3)
│   ├── scenarios/         # Manifest Skenario 1, 2, 3 & variasi HPA
│   └── monitoring/        # Prometheus, kube-state-metrics, Grafana + alert rules
├── docs/
│   ├── ARCHITECTURE.md    # Diagram arsitektur, alur data & ukuran Docker image
│   ├── MODEL_CARD.md      # Lisensi, spesifikasi model & digest SHA256 Ollama
│   ├── OS_EXPERIMENTS.md  # Panduan uji cgroup v2, QoS, self-healing, k6, HPA
│   └── PROJECT_STRUCTURE.md # Penjelasan lengkap fungsi setiap folder & file
├── docker-compose.yml
├── Makefile
├── .env.example
├── LICENSE
└── README.md
```

---

## Cara Menjalankan

### 1. Lokal dengan Docker Compose
```bash
cp .env.example .env
# Edit .env sesuai kredensial Anda
make up
make init-llm
```

### 2. Cluster Kubernetes (`kind` Multi-Node)
```bash
sh k8s/setup-kind.sh
kubectl -n shion-akademik create secret generic shion-secret --from-env-file=.env --dry-run=client -o yaml | kubectl apply -f -
make deploy
```

---

## Daftar Perintah `Makefile`
- `make up` / `make down`: Menyalakan / mematikan seluruh stack Docker Compose.
- `make build` / `make push`: Build dan push image ke GHCR dengan tag commit Git (`git rev-parse --short HEAD`).
- `make deploy`: Menerapkan `k8s/base`, `k8s/monitoring`, dan `k8s/hpa` ke cluster Kubernetes.
- `make init-llm`: Menarik model `qwen2.5:3b` (fallback `qwen2.5:0.5b`) ke `llm-service`.
- `make eval`: Menjalankan evaluasi AI (`scripts/eval/evaluate.py`) dan logging ke MLflow.
- `make smoke-test` / `make loadtest`: Menjalankan smoke test atau load test `k6` 3x pengulangan (`VU = 1, 5, 10`).
