# SHION Akademik v2

Arsitektur microservice untuk asisten akademik & literasi digital kampus (**CKAI**) berbasis WhatsApp (`@whiskeysockets/baileys`), FastAPI, Intent Classifier (`multilingual-e5-small` + `scikit-learn`), Ollama (`qwen2.5:3b` `Q4_K_M`), PostgreSQL, MLflow, Prometheus/Grafana, dan Kubernetes (`kind`).

Proyek ini disusun untuk memenuhi UAS Sistem Operasi — Prodi S1 Kecerdasan Artifisial, Universitas Negeri Surabaya (UNESA) dan dirilis di bawah [MIT License](LICENSE).

---

## Tim & Pembagian Peran

| No | Nama Anggota | NIM | Peran & Konsep yang Ditangani |
| :---: | :--- | :--- | :--- |
| 1 | **Yoga Candra Putra** | `25032014053` | **Docker:** Multi-stage Dockerfile non-root, `docker-compose.yml`, image di GHCR. **Kubernetes:** Manifest, probe, HPA, cluster `kind`, uji *self-healing*. **Resource Management:** `requests`/`limits` skenario, analisis cgroups, namespaces & sinyal. |
| 2 | **Mutia Alma Sovia** | `25032014058` | **AI:** Model `qwen2.5:3b` & `multilingual-e5-small`, dataset uji, script inferensi & evaluasi. **Resource Management:** Profiling awal, analisis CFS & CPU throttling, memori & OOM killer. |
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
| `mlflow` | MLflow Tracking Server | `5000` | Pencatatan eksperimen training dan evaluasi dari `model/`. |

---

## Struktur Direktori (Sesuai Template UAS Bagian B.1)

```text
.
├── app/                   # Kode aplikasi 5 microservice (wa-gateway, shion-api, intent-service, llm-service, chat-simulator)
├── model/                 # Training, evaluasi, contoh latihan, dan data uji sintetis
├── docker/                # Docker Compose dan Dockerfile multi-stage non-root
├── k8s/                   # Manifest Kubernetes (kind, base/, hpa/, scenarios/, monitoring/)
├── mlops/                 # Dependensi serta keluaran evaluasi dan MLflow
├── .github/workflows/     # CI GitHub Actions (validasi sintaks, YAML, Docker build)
├── experiments/           # Script load test k6 & runner 3x pengulangan (k6_shion.js, run_experiments.py)
├── docs/                  # ARCHITECTURE.md, MODEL_CARD.md, OS_EXPERIMENTS.md, PROJECT_STRUCTURE.md
├── db/                    # Skema PostgreSQL (absensi_KA & mlflow)
├── docker-compose.yml     # Memuat docker/compose.yaml dari root repo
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
docker compose ps
```

Ollama menyiapkan model saat startup. Tarikan pertama dan pelatihan classifier membutuhkan waktu. Compose menunggu API model siap sebelum menjalankan API utama.

### 2. Cluster Kubernetes (`kind` Multi-Node)
```bash
sh k8s/setup-kind.sh
kubectl apply -f k8s/base/namespace.yaml
kubectl -n shion-akademik create secret generic shion-secret --from-env-file=/path/to/k8s-secrets.env
make load-kind
make deploy
kubectl -n shion-akademik get pods,svc,hpa
```

File lokal `k8s-secrets.env` harus menyediakan `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL` untuk database `absensi_KA`, dan `MLFLOW_BACKEND_URI` untuk database `mlflow`. Gunakan host `postgres:5432` pada kedua URI dan URL-encode karakter khusus di kredensial. Untuk cluster yang mengambil image dari registry, gunakan `make push` dengan nilai `REGISTRY` dan `TAG` yang sama ketika menjalankan `make deploy`.

Tag default mengikuti commit Git. Jika menguji perubahan yang belum di-commit, berikan tag baru yang sama ke kedua langkah, misalnya `make load-kind TAG=demo-v2` dan `make deploy TAG=demo-v2`.

Untuk membuka simulator, jalankan `kubectl -n shion-akademik port-forward svc/chat-simulator 8080:8080` lalu buka [simulator lokal](http://localhost:8080). PostgreSQL membuat skema pada volume baru. Jika ingin menampilkan contoh jadwal pada database demo, masukkan `db/03_seed_demo_jadwal.sql` melalui `psql`.

---

## Daftar Perintah `Makefile`
- `make up` / `make down`: Menyalakan / mematikan seluruh stack Docker Compose.
- `make build` / `make push` / `make load-kind` membangun semua image dengan tag commit Git dan menyiapkannya di registry atau cluster lokal.
- `make deploy` menerapkan image dengan tag yang sama, memastikan skema PostgreSQL tersedia, dan memasang monitoring serta HPA classifier.
- `make init-llm` mengulang penyiapan model Ollama bila diperlukan.
- `make eval` menjalankan evaluasi AI di `model/evaluate.py` dan mencatat hasil ke MLflow.
- `make smoke-test` dan `make loadtest SCENARIO=ketat` menjalankan k6 dan menyimpan hasil di folder terpisah untuk setiap eksekusi.
