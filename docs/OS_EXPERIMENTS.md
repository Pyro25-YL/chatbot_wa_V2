# Panduan Eksperimen Sistem Operasi & Resource — SHION Akademik v2

## 1. Setup Cluster `kind` Multi-Node & Monitoring
Ikuti langkah deployment pada [README](../README.md) untuk menyiapkan Secret, image, dan cluster. Tunggu pergantian pod LLM dan classifier selesai sebelum menguji. Untuk merekam metrik pada rentang waktu yang sama dengan k6, buka dua sesi terminal:

```bash
kubectl -n shion-akademik port-forward svc/shion-api 8000:8000
kubectl -n shion-akademik port-forward svc/prometheus 9090:9090
```

---

## 2. Profiling Awal & 3 Skenario Load Test `k6`
1. **Smoke test dan profiling awal.** Pancing inferensi sebelum pengukuran, lalu ambil baseline dengan konfigurasi bawaan. Gunakan metrik CPU rata-rata, memori puncak, dan throttling tiap container untuk menentukan requests dan limits. Ulangi pengukuran pada beban representatif bila baseline 1 VU terlalu kecil.
   ```bash
   make smoke-test
   python experiments/run_experiments.py --scenario profiling-awal --vus 1 5 --duration 5m --reps 1 --prometheus-url http://localhost:9090
   ```
2. **Skenario 1 — Resource ketat, HPA dinonaktifkan.**
   ```bash
   kubectl -n shion-akademik delete -f k8s/hpa/hpa.yaml --ignore-not-found
   kubectl -n shion-akademik scale deployment intent-service --replicas=1
   kubectl -n shion-akademik patch deployment llm-service --patch-file k8s/scenarios/scenario-1-tight.yaml
   kubectl -n shion-akademik rollout status deployment/llm-service --timeout=15m
   python experiments/run_experiments.py --scenario ketat --prometheus-url http://localhost:9090
   ```
3. **Skenario 2 — Konfigurasi pembanding, HPA dinonaktifkan.** Perbarui nilai contoh dalam patch berdasarkan profiling yang dicatat pada langkah 1.
   ```bash
   kubectl -n shion-akademik patch deployment llm-service --patch-file k8s/scenarios/scenario-2-profiling.yaml
   kubectl -n shion-akademik rollout status deployment/llm-service --timeout=15m
   python experiments/run_experiments.py --scenario hasil-profiling --prometheus-url http://localhost:9090
   ```
4. **Skenario 3 — Resource longgar untuk Ollama, HPA pada classifier.** Bandingkan konfigurasi longgar dengan HPA tetap mati apabila ingin mengisolasi dampak resource. Jalankan sekali lagi setelah HPA diaktifkan untuk mengukur perubahan replika.
   ```bash
   kubectl -n shion-akademik patch deployment llm-service --patch-file k8s/scenarios/scenario-3-loose-hpa.yaml
   kubectl -n shion-akademik rollout status deployment/llm-service --timeout=15m
   python experiments/run_experiments.py --scenario longgar --prometheus-url http://localhost:9090
   kubectl apply -f k8s/hpa/hpa.yaml
   python experiments/run_experiments.py --scenario longgar-hpa --prometheus-url http://localhost:9090
   ```

Gunakan database demo karena sebagian pesan menambah tugas dan riwayat chat. Catat waktu rollout dan jenis model yang aktif. Default k6 menggunakan VU 1, 5, dan 10 selama lima menit dengan tiga pengulangan. Urutan pesan per VU konsisten antarskenario dan tiap eksekusi membuat folder hasil unik. Nilai resource yang kosong di JSON berarti Prometheus belum menyediakan seri metrik tersebut. Gunakan Grafana untuk grafik dan periksa kejadian OOM melalui status pod bila metrik OOM tidak tersedia.

---

## 3. Uji Self-Healing & Simulasi OOMKill
1. **Self-Healing (Hapus Pod):**
   ```bash
   kubectl -n shion-akademik delete pod -l app=shion-api
   kubectl -n shion-akademik get pods -l app=shion-api -w
   ```
2. **Simulasi OOMKill & Observasi Restart:**
   ```bash
   # Cek kelas QoS pod
   kubectl -n shion-akademik get pod -l app=llm-service -o jsonpath='{.items[0].status.qosClass}'; echo

   # Trigger alokasi memori berlebih di dalam container sementara atau pod uji
   kubectl -n shion-akademik run oom-test --image=python:3.11-slim --restart=Never \
     --overrides='{"spec":{"containers":[{"name":"oom-test","image":"python:3.11-slim","command":["python","-c","bytearray(200 * 1024 * 1024)"],"resources":{"limits":{"memory":"64Mi"}}}]}}'
   kubectl -n shion-akademik describe pod oom-test | grep -E "Reason|Exit Code|OOMKilled"
   ```

---

## 4. Inspeksi cgroup v2 & Sinyal Proses (`SIGTERM` / `SIGKILL`)
Periksa cgroup v2 dari dalam pod Ollama:
```bash
kubectl -n shion-akademik exec deploy/llm-service -- sh -c 'cat /proc/self/cgroup; cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/cpu.stat /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory.events'
```

### Uji Graceful Shutdown (`SIGTERM`) vs Force Kill (`SIGKILL`)
```bash
# Jalankan log follow di terminal terpisah sebelum menghapus pod.
kubectl -n shion-akademik logs -f deploy/shion-api
kubectl -n shion-akademik delete pod -l app=shion-api --grace-period=30
```
