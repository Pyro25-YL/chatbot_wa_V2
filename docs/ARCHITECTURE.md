# Arsitektur Sistem & Ukuran Image — SHION Akademik v2

## 1. Diagram Arsitektur Microservice

```mermaid
flowchart LR
    U["Mahasiswa / Dosen<br/>(WhatsApp)"] --> WA["wa-gateway<br/>(Node.js + Baileys, 1 replika)<br/>:3001"]
    SIM["chat-simulator<br/>(Web UI Demo)<br/>:8080"] --> API
    WA -->|"POST /webhook/message"| API["shion-api<br/>(FastAPI + APScheduler + CKAI)<br/>:8000"]
    API -->|"POST /send, /send-document"| WA

    API -->|"POST /predict"| INTENT["intent-service<br/>(e5-small + LogReg)<br/>:8001"]
    API -->|"POST /api/chat"| LLM["llm-service<br/>(Ollama qwen2.5:3b Q4_K_M)<br/>:11434"]
    API <--> PG[("postgres<br/>(StatefulSet, absensi_KA)<br/>:5432")]

    MLF["mlflow<br/>(Experiment Tracking)<br/>:5000"] <--> PG
    INTENT -.->|"log train metrics"| MLF
    EVAL["model/evaluate.py"] -.->|"log eval + SHA-256"| MLF

    PROM["Prometheus<br/>+ kube-state-metrics<br/>+ cAdvisor"] -->|"scrape /metrics"| API
    PROM -->|"scrape /metrics"| INTENT
    PROM --> GRAF["Grafana Dashboard<br/>& Alerts"]
```

---

## 2. Alur Data Utama
1. Pesan WhatsApp masuk ke `wa-gateway` (atau melalui Web UI `chat-simulator`) dan diteruskan ke `shion-api` (`POST /webhook/message`).
2. `shion-api` mengecek apakah pengguna sedang berada dalam **sesi CKAI aktif** (`ckai_sessions`, TTL 15 menit) sebelum memanggil `intent-service`.
3. Jika bukan sesi CKAI aktif, `shion-api` memanggil `intent-service` (`POST /predict`) untuk mengklasifikasikan pesan ke 4 intent (`tambah_tugas`, `tanya_jadwal`, `minta_bantuan_belajar`, `obrolan_lain`).
4. Untuk `tambah_tugas` / `tanya_jadwal`, `shion-api` memanggil `llm-service` (`qwen2.5:3b`) dengan ekstraksi JSON + validasi Pydantic + **1x retry otomatis**, lalu menyimpan/mengambil data dari `postgres`.
5. Untuk `minta_bantuan_belajar` / `ckai`, skor **CKAI Index (0.0–10.0)** dihitung secara deterministik oleh Python (`app/ckai.py`), lalu `llm-service` melengkapi *Analisis Singkat* & *Pertanyaan Scaffolding*.
6. `APScheduler` di `shion-api` menjalankan reminder tugas bertingkat dan reminder kuliah 30 menit sebelum jadwal, mengirim notifikasi keluar melalui `wa-gateway`.

---

## 3. Ukuran Docker Image (Hasil Build Multi-Stage Non-Root)

Ukuran hasil build lokal Linux/amd64 dari `docker image ls`. Bobot Qwen disimpan di volume Ollama.

| Service / Image | Base Image | Ukuran Image | Non-Root User |
| :--- | :--- | :---: | :---: |
| `shion-api` | `python:3.11-slim` | **307 MB** | `appuser` (UID 1000) |
| `wa-gateway` | `node:22-alpine` (multi-stage) | **324 MB** | `node` (UID 1000) |
| `chat-simulator` | `python:3.11-slim` (multi-stage) | **279 MB** | `appuser` (UID 1000) |
| `intent-service` | `python:3.11-slim` + PyTorch CPU-only | **2.85 GB** | `appuser` (UID 1000) |
| `postgres` | `postgres:16-alpine` | **435 MB** | `postgres` (UID 70) |
| `mlflow` | `ghcr.io/mlflow/mlflow:v2.16.2` | **1.16 GB** | `appuser` (UID 1000) |
| `llm-service` | `ollama/ollama` 0.40.22 (digest dipin) | **8.56 GB** | `ollama` (UID 10001) |
