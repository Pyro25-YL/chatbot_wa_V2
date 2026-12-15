# Penjelasan Struktur Folder & Fungsi Setiap File — SHION Akademik v2

Dokumen ini menjelaskan fungsi **setiap folder** dan **setiap file aktif** di repository **SHION Akademik v2** (berguna sebagai referensi cepat pengembangan tim maupun sesi tanya jawab UAS Sistem Operasi).

---

## 1. Root Direktori (`/`)
Berisi konfigurasi utama proyek, orkestrasi lokal Docker Compose, otomatisasi perintah (`Makefile`), lisensi, dan dokumentasi utama.

| File | Fungsi |
| :--- | :--- |
| `docker-compose.yml` | Orkestrasi lokal untuk menjalankan 7 service sekaligus (`postgres`, `mlflow`, `llm-service`, `intent-service`, `shion-api`, `wa-gateway`, `chat-simulator`) beserta volume persisten dan healthcheck `/healthz`. |
| `Makefile` | Shortcut perintah yang dapat diulang (*reproducible*): `up`, `down`, `build`, `push` (ke GHCR dengan tag Git SHA), `deploy` (ke Kubernetes), `init-llm`, `eval`, `smoke-test`, `loadtest`, dan `clean`. |
| `.env` | Menyimpan variabel lingkungan & kredensial lokal yang aktif saat runtime (**tidak di-commit ke Git** karena tercantum di `.gitignore`). |
| `.env.example` | Template variabel lingkungan (`POSTGRES_*`, `OLLAMA_*`, `SESSION_DIR`, `WA_GATEWAY_PORT`) tanpa password asli sebagai panduan setup. |
| `.gitignore` | Daftar file/folder yang diabaikan Git (`.env`, `_legacy_v1/`, `node_modules/`, `__pycache__/`, `mlruns/`, sesi WA, artefak model sementara). |
| `.dvcignore` | Daftar folder yang diabaikan DVC saat memindai workspace agar tracking dataset cepat. |
| `.gitattributes` | Pengaturan konsistensi *line endings* Git lintas OS (Windows/Linux). |
| `LICENSE` | Lisensi Open Source **MIT License** atas nama tim penyusun (Syarat Wajib Bagian B.1 UAS). |
| `README.md` | Halaman utama dokumentasi proyek: ringkasan sistem, pembagian peran tim, daftar service, cara menjalankan lokal & Kubernetes, serta daftar perintah `Makefile`. |

---

## 2. Folder `.github/workflows/`
**Fungsi:** Otomatisasi Continuous Integration (CI) di GitHub Actions setiap kali ada `push` atau `pull_request` ke branch `main`.

| File | Fungsi |
| :--- | :--- |
| `.github/workflows/ci.yml` | Mengecek sintaks seluruh file Python (`py_compile`), sintaks Node.js (`node -c`), validitas seluruh file YAML (`docker-compose.yml` & `k8s/**/*.yaml`), serta uji build Docker image. |

---

## 3. Folder `services/`
**Fungsi:** Menyimpan kode sumber 5 microservice utama aplikasi (masing-masing berdiri sendiri dengan `Dockerfile` multi-stage & non-root).

### 3.1 `services/wa-gateway/`
**Fungsi:** Gateway WhatsApp berbasis Node.js + `@whiskeysockets/baileys` + Express (`replicas: 1`). Menerima pesan WhatsApp, meneruskannya ke `shion-api`, dan menyediakan HTTP API untuk pengiriman pesan keluar.

| File | Fungsi |
| :--- | :--- |
| `services/wa-gateway/package.json` | Daftar dependensi Node.js (`@whiskeysockets/baileys`, `express`, `axios`, `pino`, `qrcode-terminal`). |
| `services/wa-gateway/src/index.js` | Server Express & koneksi socket Baileys (`useMultiFileAuthState`), filter pesan kosong/newsletter/broadcast, forwarding ke `shion-api` (`/webhook/message`), endpoint `/healthz`, `/readyz`, `/send`, `/send-document`, `/groups`, dan *graceful shutdown* (`SIGTERM`/`SIGINT`). |
| `services/wa-gateway/src/send_queue.js` | Antrean pengiriman pesan serial dengan *retry* otomatis hingga 3x, normalisasi JID (`@c.us` → `@s.whatsapp.net`), dan proteksi pemblokiran `status@broadcast`. |
| `services/wa-gateway/Dockerfile` | Dockerfile multi-stage (`node:22-alpine`) berjalan sebagai user non-root `node` (UID 1000). |
| `services/wa-gateway/.dockerignore` | Mengecualikan `node_modules`, sesi lokal, dan `.env` saat build image. |

### 3.2 `services/shion-api/`
**Fungsi:** Otak/orkestrator utama berbasis Python FastAPI. Menangani routing intent, sesi CKAI *stateful* & kalkulator skor deterministik, validasi JSON LLM (1x retry), operasi database PostgreSQL, ekspor Excel & `.ics`, penjadwal otomatis (`APScheduler`), dan metrik Prometheus.

| File | Fungsi |
| :--- | :--- |
| `services/shion-api/requirements.txt` | Daftar dependensi Python (`fastapi`, `uvicorn`, `httpx`, `psycopg[binary,pool]`, `apscheduler`, `prometheus-client`, `pydantic`, `openpyxl`, `python-dateutil`). |
| `services/shion-api/app/__init__.py` | Penanda package Python `app`. |
| `services/shion-api/app/config.py` | Membaca seluruh konfigurasi dari environment variables (`DATABASE_URL`, `INTENT_SERVICE_URL`, `OLLAMA_URL`, `OLLAMA_MODEL`, `OLLAMA_NUM_THREAD`, `OLLAMA_TEMPERATURE`, `OLLAMA_MAX_TOKENS`, `OLLAMA_TIMEOUT`, `WA_GATEWAY_URL`). |
| `services/shion-api/app/db.py` | Pool koneksi async PostgreSQL (`psycopg_pool`), pengecekan `/readyz`, helper role (`admin`, `dosen`, `admin_angkatan`, `pj`), query CRUD `kelas`/`jadwal`/`tugas`, `chat_history`, serta manajemen state `ckai_sessions`. |
| `services/shion-api/app/ckai.py` | **Kalkulator CKAI deterministik** (`0.0–10.0`): mengekstrak skala kesulitan (`0–10`), menghitung bobot kata kunci ketergantungan AI vs kerja mandiri, menentukan kategori (`Rendah (Mandiri)`, `Sedang (Kolaboratif)`, `Tinggi (Perlu Pendampingan)`), dan menyusun header hasil penilaian. |
| `services/shion-api/app/llm_client.py` | Klien HTTP ke Ollama (`qwen2.5:3b`) dengan parameter anti-repetisi (`repeat_penalty`, `stop`), ekstraksi entitas JSON akademik bervalidasi Pydantic + **1x retry otomatis**, pembangkitan *Analisis Singkat* & *Scaffolding* CKAI, serta persona chat SHION. |
| `services/shion-api/app/akademik.py` | Logika bisnis akademik: parser tenggat bahasa Indonesia, perintah cepat (`menu`, `admin`, `set kelas`, `unset kelas`, `daftar/info tugas`, `rekap absensi`), generator rekap Excel `.xlsx` (`openpyxl`), dan generator kalender `.ics`. |
| `services/shion-api/app/scheduler.py` | Job berkala `APScheduler` (WIB): reminder tugas bertingkat (3 hari hingga 30 menit sebelum deadline) + auto-delete tugas lewat deadline, reminder kuliah 30 menit sebelum mulai, dan konfirmasi dosen pukul `06:30 WIB`. |
| `services/shion-api/app/metrics.py` | Definisi metrik `prometheus-client`: `shion_requests_total`, `shion_request_duration_seconds`, `shion_errors_total`, `shion_llm_json_attempts_total`, `shion_llm_json_valid_ratio`, `shion_llm_latency_seconds`, dan `shion_llm_tokens_per_second`. |
| `services/shion-api/app/main.py` | Entry point FastAPI: `POST /webhook/message` (cek sesi CKAI aktif dulu sebelum `intent-service`), `GET /calendar/all.ics`, `GET /calendar/{kelas_id}.ics`, `GET /healthz`, `GET /readyz`, `GET /metrics`, serta *graceful shutdown* (`SIGTERM`/`SIGINT`). |
| `services/shion-api/Dockerfile` | Dockerfile multi-stage (`python:3.11-slim`) berjalan sebagai user non-root `appuser` (UID 1000). |
| `services/shion-api/.dockerignore` | Mengecualikan `__pycache__`, `.venv`, dan `.env` saat build image. |

### 3.3 `services/intent-service/`
**Fungsi:** Microservice klasifikasi intent berbasis embedding `intfloat/multilingual-e5-small` + `scikit-learn` Logistic Regression.

| File | Fungsi |
| :--- | :--- |
| `services/intent-service/requirements.txt` | Dependensi Python (`fastapi`, `uvicorn`, `sentence-transformers`, `scikit-learn`, `joblib`, `prometheus-client`, `mlflow`, `pydantic`, `numpy`). |
| `services/intent-service/train.py` | Script training classifier intent dari `data/dataset_wa.jsonl` (dengan prefix `"query: "` e5), evaluasi akurasi & macro-F1, penyimpanan artefak `.joblib`, dan logging ke MLflow (dengan fallback lokal). |
| `services/intent-service/app.py` | API FastAPI untuk `POST /predict`, `GET /healthz`, `GET /readyz` (cek model & classifier di memori), `GET /metrics`, *auto-train* jika artefak belum ada, dan *graceful shutdown*. |
| `services/intent-service/Dockerfile` | Dockerfile multi-stage (`python:3.11-slim`) yang memasang **PyTorch CPU-only** sebelum `sentence-transformers` dan berjalan sebagai user non-root `appuser` (UID 1000). |
| `services/intent-service/.dockerignore` | Mengecualikan cache model lokal, artefak sementara, dan `mlruns/` saat build. |

### 3.4 `services/llm-service/`
**Fungsi:** Konfigurasi & utilitas untuk server LLM lokal **Ollama** (`qwen2.5:3b` `Q4_K_M`, fallback `qwen2.5:0.5b`).

| File | Fungsi |
| :--- | :--- |
| `services/llm-service/Modelfile` | Template konfigurasi model Ollama (`FROM qwen2.5:3b`, parameter konteks & system prompt). |
| `services/llm-service/init_model.sh` | Script inisialisasi untuk menarik `qwen2.5:3b` ke volume `/root/.ollama` dengan fallback otomatis ke `qwen2.5:0.5b`. |
| `services/llm-service/get_model_digest.py` | Helper Python untuk membaca tag, ukuran, kuantisasi, dan **digest SHA256** model aktif dari Ollama `/api/tags`. |
| `services/llm-service/README.md` | Dokumentasi environment variable inferensi (`OLLAMA_NUM_THREAD`, `OLLAMA_TEMPERATURE`, `OLLAMA_MAX_TOKENS`) dan cara inisialisasi model. |

### 3.5 `services/chat-simulator/`
**Fungsi:** Web UI cadangan demonstrasi (tampilan mirip WhatsApp) yang menembak endpoint `POST /webhook/message` milik `shion-api`.

| File | Fungsi |
| :--- | :--- |
| `services/chat-simulator/requirements.txt` | Dependensi Python (`fastapi`, `uvicorn`, `httpx`, `pydantic`). |
| `services/chat-simulator/app.py` | Backend FastAPI yang menyajikan halaman web, proxy `POST /api/chat` ke `shion-api`, proxy unduh kalender `GET /api/calendar`, serta probe `/healthz` dan `/readyz`. |
| `services/chat-simulator/static/index.html` | Antarmuka chat WhatsApp lengkap dengan badge metadata (`intent`, `confidence`, `CKAI`, `latency_ms`), 4 tombol *quick test* intent, dan tombol unduh `.ics`. |
| `services/chat-simulator/Dockerfile` | Dockerfile multi-stage (`python:3.11-slim`) berjalan sebagai user non-root `appuser` (UID 1000). |

---

## 4. Folder `db/`
**Fungsi:** Skrip SQL inisialisasi PostgreSQL yang dijalankan otomatis saat container `postgres` pertama kali dibuat (di-mount ke `/docker-entrypoint-initdb.d`).

| File | Fungsi |
| :--- | :--- |
| `db/00_create_databases.sql` | Membuat database terpisah bernama `mlflow` untuk backend tracking MLflow. |
| `db/01_schema.sql` | Mendefinisikan seluruh skema tabel di database `absensi_KA` (`kelas`, `dosen`, `mata_kuliah`, `jadwal`, `jadwal_khusus`, `mahasiswa`, `log_absensi`, `tugas`, `pj`, `admin`, `admin_angkatan`, `ortu`, `chat_history`, `ckai_sessions`). |
| `db/02_seed_admin.sql` | Mengisi data awal Super Admin / Teknisi di tabel `public.admin` (diambil dari v1). |
| `db/03_seed_demo_jadwal.sql` | Mengisi data contoh `kelas` (`2025A`), `mata_kuliah`, `dosen`, dan `jadwal` (Senin–Jumat) agar fitur `tanya_jadwal` dan ekspor `.ics` siap didemokan. |

---

## 5. Folder `data/`
**Fungsi:** Penyimpanan dataset pesan WhatsApp yang sudah dianonimkan dan siap di-versioning menggunakan DVC.

| File | Fungsi |
| :--- | :--- |
| `data/dataset_wa.jsonl` | Dataset pesan WA informal berbahasa Indonesia dalam format JSON Lines (memuat `id`, `text`, `intent`, dan `entities`: `mata_kuliah`, `judul_tugas`, `tenggat`). |
| `data/README.md` | Dokumentasi skema JSONL dan panduan perintah versioning DVC (`dvc init`, `dvc add`, `git tag data-v1`/`data-v2`). |

---

## 6. Folder `scripts/`
**Fungsi:** Kumpulan skrip pengujian evaluasi model AI dan pengujian beban (*load testing*) untuk eksperimen resource.

### 6.1 `scripts/eval/`
| File | Fungsi |
| :--- | :--- |
| `scripts/eval/requirements.txt` | Dependensi Python untuk menjalankan evaluasi (`httpx`, `mlflow`, `scikit-learn`, `numpy`, `pydantic`). |
| `scripts/eval/evaluate.py` | Mengevaluasi akurasi & macro-F1 intent, validitas JSON LLM (1x retry), F1 tingkat field (`mata_kuliah`, `judul_tugas`), exact match `tenggat`, latency avg/p95, tokens/sec, mengambil digest SHA256 Ollama, lalu mencatat semua hasil & artefak error ke MLflow. |

### 6.2 `scripts/loadtest/`
| File | Fungsi |
| :--- | :--- |
| `scripts/loadtest/k6_shion.js` | Script `k6` untuk mengirim campuran pesan WA realistis ke `shion-api` (mendukung `VUS`, `DURATION`, mode `SMOKE=true`) dan mengekspor ringkasan `p50`, `p95`, `p99`, RPS, dan *error rate*. |
| `scripts/loadtest/run_experiments.py` | Runner Python lintas-OS untuk menjalankan `k6_shion.js` sebanyak **3x pengulangan** per skenario VU (`1, 5, 10`) dan menggabungkan hasil ke CSV & JSON. |

---

## 7. Folder `k8s/`
**Fungsi:** Seluruh manifest Kubernetes, konfigurasi cluster `kind`, HPA, skenario eksperimen resource, dan stack monitoring.

### 7.1 Root `k8s/`
| File | Fungsi |
| :--- | :--- |
| `k8s/kind-config.yaml` | Definisi cluster `kind` multi-node: **1 `control-plane` + 2 `worker`**. |
| `k8s/setup-kind.sh` | Script otomatis membuat cluster `kind`, memasang `metrics-server`, dan mem-patch `--kubelet-insecure-tls`. |

### 7.2 `k8s/base/`
| File | Fungsi |
| :--- | :--- |
| `k8s/base/namespace.yaml` | Membuat namespace `shion-akademik`. |
| `k8s/base/configmap.yaml` | Konfigurasi non-rahasia (`OLLAMA_MODEL`, `OLLAMA_NUM_THREAD`, URL antar-service, `SESSION_DIR`). |
| `k8s/base/secret.yaml` | Template `Secret` untuk kredensial database & MLflow (tanpa password asli yang di-hardcode). |
| `k8s/base/pvc.yaml` | PersistentVolumeClaim untuk `wa-gateway` (sesi WA), `llm-service` (model Ollama), dan `mlflow` (artefak). |
| `k8s/base/postgres.yaml` | `StatefulSet` PostgreSQL (`volumeClaimTemplates` 5Gi) + `Service` (`ClusterIP:5432`). |
| `k8s/base/mlflow.yaml` | `Deployment` & `Service` MLflow Tracking Server (backend PostgreSQL). |
| `k8s/base/llm-service.yaml` | `Deployment` & `Service` Ollama lengkap dengan `startupProbe`, `livenessProbe`, dan `readinessProbe`. |
| `k8s/base/intent-service.yaml` | `Deployment` & `Service` `intent-service` dengan probe `/healthz` & `/readyz` serta anotasi scrape Prometheus. |
| `k8s/base/shion-api.yaml` | `Deployment` & `Service` `shion-api` dengan probe `/healthz` & `/readyz` serta anotasi scrape Prometheus. |
| `k8s/base/wa-gateway.yaml` | `Deployment` (`replicas: 1`, strategy `Recreate`) & `Service` `wa-gateway` dengan mount PVC sesi Baileys. |
| `k8s/base/chat-simulator.yaml` | `Deployment` & `Service` Web UI `chat-simulator`. |
| `k8s/base/kustomization.yaml` | Daftar seluruh manifest dasar agar bisa di-deploy sekaligus dengan `kubectl apply -k k8s/base`. |

### 7.3 `k8s/hpa/` & `k8s/scenarios/`
| File | Fungsi |
| :--- | :--- |
| `k8s/hpa/hpa.yaml` | `HorizontalPodAutoscaler` (`autoscaling/v2`, `minReplicas: 1`, `maxReplicas: 3`, target CPU 70%) untuk `shion-api`, `intent-service`, dan `llm-service`. |
| `k8s/scenarios/scenario-1-tight.yaml` | Patch **Skenario 1 (Ketat, tanpa HPA)**: `llm-service` CPU `500m`/`1`, Mem `1.5Gi`/`2Gi` (QoS *Burstable*). |
| `k8s/scenarios/scenario-2-profiling.yaml` | Patch **Skenario 2 (Hasil Profiling, tanpa HPA)**: `llm-service` CPU `2`/`2`, Mem `2.5Gi`/`3Gi`. |
| `k8s/scenarios/scenario-3-loose-hpa.yaml` | Patch **Skenario 3 (Longgar + HPA)**: `llm-service` CPU `4`/`4`, Mem `4Gi`/`4Gi` (QoS *Guaranteed*). |
| `k8s/scenarios/scenario-2-hpa-llm.yaml` | Variasi HPA `llm-service` (1–3 replika) pada Skenario 2 untuk mengukur jeda *scale-up*. |

### 7.4 `k8s/monitoring/`
| File | Fungsi |
| :--- | :--- |
| `k8s/monitoring/kube-state-metrics.yaml` | RBAC, `Deployment`, & `Service` `kube-state-metrics` untuk memantau status pod, restart, dan OOMKilled. |
| `k8s/monitoring/prometheus.yaml` | RBAC, `ConfigMap` (scrape `shion-api`, `intent-service`, `kube-state-metrics`, cAdvisor + alert rule `ShionHighErrorRate` & `ShionHighP95Latency`), `Deployment`, & `Service`. |
| `k8s/monitoring/grafana.yaml` | Auto-provisioning datasource Prometheus & dashboard JSON (RPS, latency `p50`/`p95`/`p99`, error rate, JSON valid ratio, CPU/Mem working set, rasio CPU throttling CFS, dan pod restart/OOMKilled). |

---

## 8. Folder `docs/`
**Fungsi:** Dokumentasi teknis, spesifikasi model, diagram arsitektur, dan panduan eksperimen Sistem Operasi untuk laporan & presentasi UAS.

| File | Fungsi |
| :--- | :--- |
| `docs/ARCHITECTURE.md` | Diagram arsitektur Mermaid, alur data end-to-end, dan tabel ukuran Docker image hasil build nyata. |
| `docs/MODEL_CARD.md` | Model Card resmi (`qwen2.5:3b` + digest SHA256 terverifikasi & `multilingual-e5-small`), lisensi, dan target evaluasi. |
| `docs/OS_EXPERIMENTS.md` | Panduan langkah demi langkah setup `kind`, load test 3 skenario `k6`, uji HPA, *self-healing*, simulasi OOMKill, inspeksi cgroup v2 (`cpu.max`, `cpu.stat`, `memory.max`, `memory.events`), dan uji sinyal `SIGTERM`. |
| `docs/PROJECT_STRUCTURE.md` | Dokumen ini — panduan lengkap fungsi setiap folder dan file di seluruh proyek. |

---

> **Catatan tentang `_legacy_v1/`:** Folder `_legacy_v1/` (diabaikan oleh `.gitignore`) hanya menyimpan arsip kode lama v1 (`whatsapp-web.js`) sebagai referensi selama migrasi dan tidak ikut di-commit ke Git atau dijalankan oleh sistem v2.
