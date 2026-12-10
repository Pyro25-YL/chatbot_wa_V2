# Panduan Eksperimen Sistem Operasi & Resource — SHION Akademik v2

## 1. Setup Cluster `kind` Multi-Node & Monitoring
```bash
sh k8s/setup-kind.sh
make deploy
kubectl -n shion-akademik get pods -o wide
```

---

## 2. Profiling Awal & 3 Skenario Load Test `k6`
1. **Smoke Test (1 VU, 30 detik):**
   ```bash
   kubectl -n shion-akademik port-forward svc/shion-api 8000:8000 &
   make smoke-test
   ```
2. **Skenario 1 — Resource Ketat (Tanpa HPA, QoS `Burstable`):**
   ```bash
   kubectl -n shion-akademik delete -f k8s/hpa/hpa.yaml --ignore-not-found
   kubectl -n shion-akademik patch deployment llm-service --patch-file k8s/scenarios/scenario-1-tight.yaml
   python scripts/loadtest/run_experiments.py --vus 1 5 10 --duration 5m --reps 3
   ```
3. **Skenario 2 — Hasil Profiling (Tanpa HPA):**
   ```bash
   kubectl -n shion-akademik patch deployment llm-service --patch-file k8s/scenarios/scenario-2-profiling.yaml
   python scripts/loadtest/run_experiments.py --vus 1 5 10 --duration 5m --reps 3
   ```
4. **Skenario 3 — Resource Longgar + HPA (QoS `Guaranteed`):**
   ```bash
   kubectl -n shion-akademik patch deployment llm-service --patch-file k8s/scenarios/scenario-3-loose-hpa.yaml
   kubectl apply -f k8s/hpa/hpa.yaml
   python scripts/loadtest/run_experiments.py --vus 1 5 10 --duration 5m --reps 3
   ```
5. **Variasi Uji HPA `llm-service` (1–3 Replika pada Skenario 2):**
   ```bash
   kubectl -n shion-akademik patch deployment llm-service --patch-file k8s/scenarios/scenario-2-profiling.yaml
   kubectl apply -f k8s/scenarios/scenario-2-hpa-llm.yaml
   kubectl -n shion-akademik get hpa -w
   ```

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
     --limits='memory=64Mi' -- python -c "a = bytearray(200 * 1024 * 1024)"
   kubectl -n shion-akademik describe pod oom-test | grep -E "Reason|Exit Code|OOMKilled"
   ```

---

## 4. Inspeksi cgroup v2 & Sinyal Proses (`SIGTERM` / `SIGKILL`)
Masuk ke node worker `kind` untuk melihat batas cgroup v2 aktual:
```bash
docker exec -it shion-cluster-worker bash

# Cek CPU quota/period (cpu.max) & statistik throttling (nr_throttled)
cat /sys/fs/cgroup/kubelet.slice/*/cpu.max
cat /sys/fs/cgroup/kubelet.slice/*/cpu.stat | grep -E "nr_periods|nr_throttled|throttled_usec"

# Cek batas memori (memory.max) & kejadian OOM (oom_kill)
cat /sys/fs/cgroup/kubelet.slice/*/memory.max
cat /sys/fs/cgroup/kubelet.slice/*/memory.events
```

### Uji Graceful Shutdown (`SIGTERM`) vs Force Kill (`SIGKILL`)
```bash
# Kirim SIGTERM ke PID 1 di container shion-api / wa-gateway (graceful shutdown)
kubectl -n shion-akademik exec deploy/wa-gateway -- kill -SIGTERM 1
kubectl -n shion-akademik logs deploy/wa-gateway --previous
```
