# SHION Akademik v2

Arsitektur microservice untuk asisten akademik & literasi digital kampus (CKAI) berbasis WhatsApp, FastAPI, Intent Classifier (`multilingual-e5-small` + `scikit-learn`), Ollama (`Qwen2.5-1.5B-Instruct Q4_K_M`), PostgreSQL, MLflow, dan Kubernetes.

## Struktur Proyek

```text
.
├── services/
│   ├── wa-gateway/        # Node.js + @whiskeysockets/baileys + Express (/healthz, /readyz)
│   ├── shion-api/         # Python FastAPI + APScheduler + CKAI + prometheus-client
│   ├── intent-service/    # Python FastAPI + multilingual-e5-small + scikit-learn
│   ├── llm-service/       # Konfigurasi Ollama (Qwen2.5-1.5B-Instruct Q4_K_M)
│   └── chat-simulator/    # Web UI simulator (menembak shion-api)
├── db/                    # Skema inisialisasi PostgreSQL (absensi_KA & mlflow)
├── data/                  # Dataset pesan WA (siap versioning dengan DVC)
├── scripts/
│   ├── eval/              # Evaluasi AI & logging ke MLflow
│   └── loadtest/          # Script k6 untuk eksperimen resource
├── k8s/
│   ├── base/              # Namespace, ConfigMap, Secret, PVC, StatefulSet, Deployment, Service
│   ├── hpa/               # HPA untuk shion-api, intent-service, llm-service
│   ├── scenarios/         # Manifest requests/limits Skenario 1, 2, dan 3
│   └── monitoring/        # Prometheus, Grafana dashboard & alert, kube-state-metrics
├── docs/                  # Model card & panduan uji self-healing & OS
├── docker-compose.yml
└── Makefile
```

## Quick Start (Fase 1+)

```bash
make up
make init-llm
```
