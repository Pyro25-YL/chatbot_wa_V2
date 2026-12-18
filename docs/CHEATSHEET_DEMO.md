# Cheatsheet Perintah Terminal & Fungsi Per Baris (Demo & Eksperimen UAS)

Dokumen ini merapikan seluruh perintah dari `kode terminal.docx` beserta penjelasan **fungsi setiap baris** agar mudah dipahami saat demonstrasi dan sesi tanya jawab UAS Sistem Operasi.

- **Login Grafana:** `admin` / `admin`
- **URL Demo (setelah port-forward):**
  - Chat Simulator: `http://127.0.0.1:18080`
  - Grafana: `http://127.0.0.1:13000`
  - MLflow: `http://127.0.0.1:15000`

---

## BAGIAN 1 — Build & Uji Container Docker (Lokal)

| Perintah | Fungsi |
| :--- | :--- |
| `docker compose config --quiet` | Memvalidasi sintaks `docker-compose.yml` dan variabel `.env` tanpa mencetak output panjang (exit code 0 = valid). |
| `docker compose config --services` | Menampilkan daftar nama seluruh service yang didefinisikan di `docker-compose.yml`. |
| `docker compose build` | Membangun (*build*) seluruh Docker image dari masing-masing `Dockerfile` di folder `docker/`. |
| `docker image ls --filter "reference=bot_kampus_wa-*"` | Menampilkan daftar & ukuran image hasil build lokal (bukti ukuran image untuk syarat Docker). |
| `docker build -f docker/shion-api.Dockerfile -t shion-api:test ./app/shion-api` | Contoh build manual 1 service (`-f` = lokasi Dockerfile, `-t` = nama:tag image, `./app/shion-api` = build context). |
| `docker image inspect shion-api:test --format '{{.Config.User}}'` | Membuktikan container berjalan sebagai user **non-root** (`appuser`), bukan `root`. |
| `docker compose up -d --no-build` | Menjalankan seluruh container di latar belakang (`-d`) menggunakan image yang sudah di-build tanpa build ulang. |
| `docker compose ps -a` | Melihat status hidup/mati (`Up`, `healthy`, `Exited`) seluruh container. |
| `docker compose logs --tail 30 llm-service intent-service` | Melihat 30 baris log terakhir dari service LLM (Ollama) dan intent classifier (e5-small). |
| `Invoke-RestMethod 'http://localhost:8000/readyz'` | Menguji readiness probe `shion-api` (memastikan koneksi PostgreSQL siap). |
| `docker compose exec llm-service ollama list` | Mengecek model Ollama yang sudah terunduh di dalam container (`qwen2.5:3b`). |
| `docker compose down` | Menghentikan dan menghapus container Compose (volume data tetap aman). |

---

## BAGIAN 2 — Persiapan Cluster Kubernetes (`kind`) dari Awal

### 2.1 Siapkan Workspace, Build Image & Buat Cluster
| Perintah | Fungsi |
| :--- | :--- |
| `docker compose stop` | Menghentikan container Docker Compose sementara agar RAM/CPU laptop fokus untuk cluster `kind`. |
| `Set-Location 'H:\laragon\www\bot_kampus_wa'` | Pindah ke direktori root proyek. |
| `kind get clusters` | Mengecek apakah cluster `shion-cluster` sudah ada. |
| `& 'C:\Program Files\Git\bin\bash.exe' k8s/setup-kind.sh` | Membuat cluster `kind` multi-node (1 control-plane + 2 worker) dan memasang `metrics-server` (dengan `--kubelet-insecure-tls`) untuk HPA & `kubectl top`. |
| `kubectl config use-context kind-shion-cluster` | Mengarahkan perintah `kubectl` agar menargetkan cluster `kind-shion-cluster`. |
| `kubectl get nodes` | Memastikan 3 node (`control-plane`, `worker`, `worker2`) berstatus `Ready`. |

### 2.2 Muat Image Lokal ke Dalam Cluster `kind`
```powershell
$env:REGISTRY = 'shion-local.invalid'
$env:TAG = 'demo-v2'
$services = @('postgres', 'mlflow', 'llm-service', 'intent-service',
              'shion-api', 'wa-gateway', 'chat-simulator')
foreach ($service in $services) {
    $suffix = $service -replace '^shion-', ''
    $image = "$($env:REGISTRY)/shion-${suffix}:$($env:TAG)"
    docker tag "bot_kampus_wa-${service}:latest" $image
    if ($LASTEXITCODE -ne 0) { throw "Gagal memberi tag untuk $service" }
    kind load docker-image $image --name shion-cluster
    if ($LASTEXITCODE -ne 0) { throw "Gagal memuat $service ke cluster" }
}
```
- **Fungsi blok ini:** Memberi tag lokal pada image hasil build lalu memuatnya (`kind load docker-image`) langsung ke dalam node `kind` agar Kubernetes bisa menjalankan image tanpa harus mengunduh ulang dari internet/registry.
- `if ($LASTEXITCODE -ne 0) { throw ... }`: Pengaman agar skrip langsung berhenti jika ada perintah yang gagal.

### 2.3 Buat Secret dari `.env` & Deploy Manifest
```powershell
if ((kubectl config current-context) -ne 'kind-shion-cluster') {
    throw 'Pilih konteks kind-shion-cluster sebelum deploy'
}
kubectl apply -f k8s/base/namespace.yaml
$config = docker compose config --format json | ConvertFrom-Json
$pg = $config.services.postgres.environment
$user = [Uri]::EscapeDataString($pg.POSTGRES_USER)
$password = [Uri]::EscapeDataString($pg.POSTGRES_PASSWORD)
$dbUri = "postgresql://${user}:${password}@postgres:5432"
$secretArgs = @(
    "--from-literal=POSTGRES_USER=$($pg.POSTGRES_USER)"
    "--from-literal=POSTGRES_PASSWORD=$($pg.POSTGRES_PASSWORD)"
    "--from-literal=DATABASE_URL=$dbUri/absensi_KA"
    "--from-literal=MLFLOW_BACKEND_URI=$dbUri/mlflow"
)
kubectl -n shion-akademik create secret generic shion-secret @secretArgs --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -k k8s/base
kubectl apply -f k8s/monitoring/
kubectl apply -f k8s/hpa/hpa.yaml
kubectl -n shion-akademik get pods -w
```
- **Fungsi blok ini:**
  - Memastikan konteks aktif benar (`kind-shion-cluster`).
  - Membuat Namespace `shion-akademik`.
  - Membaca kredensial PostgreSQL dari `.env` (via `docker compose config`) lalu menginjeksikannya sebagai Kubernetes `Secret` (`shion-secret`) tanpa menaruh password asli di file YAML.
  - Menerapkan seluruh manifest dasar (`k8s/base`), monitoring (`prometheus`, `grafana`, `kube-state-metrics`), dan `HPA`, lalu memantau status pod secara real-time (`-w` = watch).

---

## BAGIAN 3 — Urutan Saat Demonstrasi UAS

### 3.1 Tunjukkan Cluster & Sebaran Pod Antar-Node
| Perintah | Fungsi |
| :--- | :--- |
| `kubectl config current-context` | Membuktikan konteks cluster yang aktif adalah `kind-shion-cluster`. |
| `kubectl get nodes` | Menunjukkan 3 node (`1 control-plane` + `2 worker`) semua berstatus `Ready`. |
| `kubectl -n shion-akademik get pods -o wide` | Menunjukkan seluruh Pod aktif, kolom **`READY`** (`1/1`), IP Pod, dan kolom **`NODE`** (bukti terdistribusi di `worker` & `worker2`). |
| `kubectl -n shion-akademik get svc,hpa` | Menampilkan semua `Service` (`ClusterIP`) dan `HorizontalPodAutoscaler` (`shion-api`, `intent-service`, `llm-service`). |

### 3.2 Demo Chat End-to-End & Bukti Model Lokal
| Perintah | Fungsi |
| :--- | :--- |
| `kubectl -n shion-akademik port-forward svc/chat-simulator 18080:8080` | Membuka akses Web UI `chat-simulator` dari cluster ke browser laptop di `http://127.0.0.1:18080` (biarkan terminal ini tetap terbuka). |
| `kubectl -n shion-akademik exec deploy/llm-service -- ollama list` | Membuktikan ke dosen bahwa model `qwen2.5:3b` benar-benar berjalan lokal (*self-hosted*) di dalam Pod `llm-service`. |

### 3.3 Demo *Self-Healing* Kubernetes
```powershell
$ns = 'shion-akademik'
$oldPod = kubectl -n $ns get pod -l app=shion-api -o 'jsonpath={.items[0].metadata.name}'
Write-Output "Pod awal $oldPod"
kubectl -n $ns delete pod $oldPod
kubectl -n $ns rollout status deployment/shion-api --timeout=120s
kubectl -n $ns get pods -l app=shion-api -o wide
```
- `$oldPod = ...`: Mengambil nama Pod `shion-api` yang sedang aktif saat ini.
- `kubectl delete pod $oldPod`: Menghapus Pod secara paksa (memicu sinyal `SIGTERM` untuk *graceful shutdown*).
- `kubectl rollout status ...`: Menunggu Deployment `shion-api` selesai membuat Pod pengganti sampai `Ready`.
- `kubectl get pods -l app=shion-api -o wide`: Membuktikan **nama Pod berubah** dan statusnya kembali **`1/1 Running`** secara otomatis (*self-healing*).

### 3.4 Tunjukkan Resource, HPA, & Dashboard Monitoring
| Perintah | Fungsi |
| :--- | :--- |
| `kubectl -n shion-akademik top pods` | Menampilkan penggunaan CPU (`millicores`) dan Memori (`MiB`) aktual tiap Pod dari `metrics-server` (bukti profiling). |
| `kubectl -n shion-akademik describe hpa intent-service-hpa` | Menunjukkan target CPU HPA (`70%`), rentang replika (`1–3`), dan status `ScalingActive: True (ValidMetricFound)`. |
| `kubectl -n shion-akademik get hpa -w` | Memantau perubahan jumlah replika HPA secara real-time saat diberi beban `k6`. |
| `kubectl -n shion-akademik port-forward svc/grafana 13000:3000` | Membuka dashboard Grafana di `http://127.0.0.1:13000` (grafik RPS, latency `p50`/`p95`/`p99`, CPU throttling, memori, OOMKilled). |
| `kubectl -n shion-akademik port-forward svc/mlflow 15000:5000` | Membuka MLflow UI di `http://127.0.0.1:15000` (bukti *experiment tracking*, parameter, metrik, dan artefak model). |
