# LAPORAN PROYEK UAS SISTEM OPERASI
## SHION Akademik v2: Asisten Akademik & Literasi Digital Kampus (CKAI) Berbasis Microservice, Docker, Kubernetes, dan MLOps

---

## 1. Halaman Judul
- **Mata Kuliah:** Sistem Operasi
- **Dosen Pengampu:** Harmon Prayogi, M.Sc.
- **Program Studi:** S1 Kecerdasan Artifisial, FMIPA, Universitas Negeri Surabaya (UNESA)
- **Tahun Akademik:** Gasal 2026/2027
- **Repository:** `https://github.com/Pyro25-YL/chatbot_wa_V2` (MIT License)
- **Anggota Kelompok:**
  1. **Yoga Candra Putra** (`25032014053`) — Docker, Kubernetes, `requests`/`limits`, cgroups/namespaces & sinyal
  2. **Mutia Alma Sovia** (`25032014058`) — AI (`qwen2.5:3b` & `e5-small`), dataset uji, evaluasi, profiling & analisis CFS/OOM
  3. **Muhammad Ibnu Reza** (`25032014031`) — MLOps (MLflow, DVC, Makefile, Prometheus/Grafana), `chat-simulator`, load test `k6`

---

## 2. Latar Belakang, Masalah, dan Tujuan
- **Target Pengguna:** Mahasiswa S1 aktif (semester 3–7) yang menerima informasi tugas/jadwal melalui grup WhatsApp kelas dan sering menggunakan chatbot AI umum.
- **Permasalahan:** Informasi tenggat tugas & perubahan jadwal tenggelam di grup WA; chatbot AI cloud pihak ketiga tidak terhubung ke pengingat pribadi, mengirim data ke pihak ketiga, dan berpotensi memicu ketergantungan AI.
- **Bukti Masalah (Survei & Observasi):**
  - Hasil survei Google Form (`[ISI JUMLAH RESPONDEN & PERSENTASE]`).
  - Hasil observasi grup WA kelas selama 1 minggu (`[ISI JUMLAH PESAN TUGAS/JADWAL TENGGELAM]`).
- **Tujuan:** Membangun asisten akademik berbasis WhatsApp yang *self-hosted* (lokal), terkontainerisasi (Docker), terorkestrasi (Kubernetes), terpantau (MLOps), dan terukur secara eksperimental dari sisi Sistem Operasi.

---

## 3. Arsitektur Sistem
*(Lampiran diagram arsitektur & alur data lengkap tersedia di `docs/ARCHITECTURE.md`.)*
- **7 Service Terpisah:** `wa-gateway` (Node.js + Baileys, 1 replika), `shion-api` (FastAPI + APScheduler + CKAI deterministik), `intent-service` (`multilingual-e5-small` + LogisticRegression), `llm-service` (Ollama `qwen2.5:3b` `Q4_K_M`), `chat-simulator` (Web UI), `postgres` (StatefulSet), `mlflow` (Tracking Server), plus stack monitoring (`prometheus`, `grafana`, `kube-state-metrics`).
- **Ukuran Docker Image (Multi-stage, Non-root, Tanpa Secret):**
  - `shion-api`: `308 MB` | `wa-gateway`: `324 MB` | `chat-simulator`: `279 MB` | `intent-service`: `2.9 GB` | `postgres`: `435 MB` | `mlflow`: `1.15 GB` | `llm-service`: `8.56 GB`.
- **Catatan Penyesuaian Model:** Model LLM ditingkatkan dari `Qwen2.5-1.5B` ke `qwen2.5:3b` (`Q4_K_M`, `1.93 GB`, SHA256 `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`) untuk meningkatkan konsistensi Bahasa Indonesia & ekstraksi JSON.

---

## 4. Demonstrasi Proyek
- **Antarmuka Utama (WhatsApp) & Cadangan (`chat-simulator`):**
  - `[LAMPIRKAN SCREENSHOT: tambah tugas, daftar tugas, tanya jadwal + link .ics, evaluasi CKAI deterministik + scaffolding]`
- **Status Cluster Kubernetes & Self-Healing:**
  - `[LAMPIRKAN SCREENSHOT: kubectl -n shion-akademik get pods,svc,hpa & demo delete pod -> otomatis Running kembali]`
- **MLflow & Grafana Monitoring:**
  - `[LAMPIRKAN SCREENSHOT: MLflow UI run metrics & Grafana Dashboard (RPS, p95/p99, CPU throttling, memory)]`

---

## 5. Hasil dan Analisis Konsep Sistem Operasi

### 5.1 Evaluasi Model AI (MLflow)
| Metrik | Target Proposal | Hasil Pengujian | Status |
| :--- | :---: | :---: | :---: |
| Validitas JSON LLM (1x retry) | `>= 95%` | `[ISI %]` | `[ ]` |
| F1 Field (`mata_kuliah` / `judul_tugas`) | `>= 0.80` | `[ISI]` | `[ ]` |
| Exact Match `tenggat` | `>= 80%` | `[ISI %]` | `[ ]` |
| Akurasi Intent | `>= 0.85` | `[ISI]` | `[ ]` |
| Macro-F1 Intent | `>= 0.80` | `[ISI]` | `[ ]` |

### 5.2 Hasil Load Test 3 Skenario Resource (`k6`, 3× Pengulangan)
| Skenario (`llm-service`) | VU | p50 (ms) | p95 (ms) | p99 (ms) | RPS | CPU Throttling (%) | OOM / Restart |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Skenario 1 (500m/1 CPU, 1.5Gi/2Gi, No HPA) | 1 / 5 / 10 | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` |
| Skenario 2 (2/2 CPU, 2.5Gi/3Gi, No HPA) | 1 / 5 / 10 | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` |
| Skenario 3 (4/4 CPU, 4Gi/4Gi + HPA) | 1 / 5 / 10 | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` |

### 5.3 Analisis 3 Konsep Sistem Operasi
1. **Penjadwalan CPU (CFS) & CPU Throttling:** Analisis perbandingan `cpu.max` dan `nr_throttled` pada `cpu.stat` terhadap lonjakan latency `p95` di Skenario 1 dibanding Skenario 2 & 3.
2. **Manajemen Memori & OOM Killer:** Analisis `memory.max`, *working set*, pemetaan bobot model lewat `mmap`/page cache, serta kejadian `oom_kill` di `memory.events`.
3. **Cgroups, Namespaces, QoS Pod, & Sinyal (`SIGTERM` / `SIGKILL`):** Analisis isolasi container, perbedaan kelas QoS (`Burstable` vs `Guaranteed`), dan *graceful shutdown* saat uji *self-healing* (`SIGTERM` ditangani oleh `wa-gateway` & `shion-api` sebelum batas terminasi `SIGKILL`).

---

## 6. Kesimpulan
- `[RINGKAS TEMUAN UTAMA EVALUASI AI, PERBANDINGAN 3 SKENARIO RESOURCE, DAN HASIL ANALISIS KONSEP OS]`
