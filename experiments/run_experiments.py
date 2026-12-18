import argparse
import csv
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from tempfile import mkdtemp
from typing import List
from urllib.parse import urlencode
from urllib.request import urlopen

RESULTS_DIR = Path(__file__).resolve().parent / "results"
K6_SCRIPT = Path(__file__).resolve().parent / "k6_shion.js"


def run_once(vus: int, duration: str, rep: int, shion_url: str, smoke: bool, results_dir: Path) -> dict:
    out_file = results_dir / f"run_vu{vus}_rep{rep}.json"
    k6_bin = shutil.which("k6")

    print(f"[loadtest] Running VU={vus}, duration={duration}, rep={rep} ({'local k6' if k6_bin else 'docker grafana/k6'})...")
    started_at = datetime.now(timezone.utc)

    if k6_bin:
        env = os.environ.copy()
        env["SHION_API_URL"] = shion_url
        env["VUS"] = str(vus)
        env["DURATION"] = duration
        env["SMOKE"] = "true" if smoke else "false"
        env["SUMMARY_OUT"] = str(out_file)
        completed = subprocess.run([k6_bin, "run", str(K6_SCRIPT)], env=env)
    else:
        exp_dir = K6_SCRIPT.parent.resolve()
        rel_out = out_file.resolve().relative_to(exp_dir).as_posix()
        docker_url = re.sub(r"://(localhost|127\.0\.0\.1)\b", "://host.docker.internal", shion_url)
        cmd = [
            "docker", "run", "--rm",
            "--add-host=host.docker.internal:host-gateway",
            "-v", f"{exp_dir}:/work",
            "-w", "/work",
            "-e", f"SHION_API_URL={docker_url}",
            "-e", f"VUS={vus}",
            "-e", f"DURATION={duration}",
            "-e", f"SMOKE={'true' if smoke else 'false'}",
            "-e", f"SUMMARY_OUT=/work/{rel_out}",
            "grafana/k6", "run", "/work/k6_shion.js",
        ]
        completed = subprocess.run(cmd)

    ended_at = datetime.now(timezone.utc)
    if not out_file.is_file():
        raise RuntimeError(f"k6 exited with status {completed.returncode} without writing {out_file}")

    data = json.loads(out_file.read_text(encoding="utf-8"))
    data.update(
        rep=rep,
        started_at=started_at.isoformat(),
        ended_at=ended_at.isoformat(),
        k6_exit_code=completed.returncode,
    )
    return data


def capture_resources(prometheus_url: str, namespace: str, run: dict) -> dict:
    started_at = datetime.fromisoformat(run["started_at"])
    ended_at = datetime.fromisoformat(run["ended_at"])
    elapsed = max(30, int((ended_at - started_at).total_seconds()))
    selector = f'namespace={json.dumps(namespace)},pod!="",container!="",container!="POD"'
    window = f"[{elapsed}s]"
    cpu = f"container_cpu_usage_seconds_total{{{selector}}}{window}"
    throttled = f"container_cpu_cfs_throttled_periods_total{{{selector}}}{window}"
    periods = f"container_cpu_cfs_periods_total{{{selector}}}{window}"
    queries = {
        "cpu_average_cores": f"sum by (pod, container) (rate({cpu}))",
        "memory_peak_bytes": f"max by (pod, container) (max_over_time(container_memory_working_set_bytes{{{selector}}}{window}))",
        "cpu_throttled_fraction": (
            f"sum by (pod, container) (increase({throttled})) / "
            f"sum by (pod, container) (increase({periods}))"
        ),
        "container_oom_events": f"sum by (pod, container) (increase(container_oom_events_total{{{selector}}}{window}))",
        "container_restarts": (
            "sum by (pod, container) (increase(kube_pod_container_status_restarts_total"
            f"{{namespace={json.dumps(namespace)}}}{window}))"
        ),
    }
    resources = {}
    for name, query in queries.items():
        params = urlencode({"query": query, "time": ended_at.timestamp()})
        with urlopen(f"{prometheus_url.rstrip('/')}/api/v1/query?{params}", timeout=10) as response:
            result = json.load(response)
        if result["status"] != "success":
            raise RuntimeError(f"Prometheus query failed for {name}: {result}")
        resources[name] = result["data"]["result"]
    return resources


def main() -> None:
    parser = argparse.ArgumentParser(description="Run k6 SHION load test experiments (3x repetitions)")
    parser.add_argument("--vus", type=int, nargs="+", default=[1, 5, 10], help="Daftar skenario VU")
    parser.add_argument("--duration", type=str, default="5m", help="Durasi tiap run (default: 5m)")
    parser.add_argument("--reps", type=int, default=3, help="Jumlah pengulangan per skenario (default: 3)")
    parser.add_argument("--url", type=str, default="http://localhost:8000", help="URL shion-api")
    parser.add_argument("--scenario", default="default", help="Nama konfigurasi resource")
    parser.add_argument("--prometheus-url", help="URL Prometheus untuk merekam resource setiap container")
    parser.add_argument("--namespace", default="shion-akademik", help="Namespace pengujian")
    parser.add_argument("--smoke", action="store_true", help="Mode smoke test singkat (1 VU, 30s, 1x)")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.scenario):
        parser.error("--scenario hanya menerima huruf, angka, garis bawah, dan tanda hubung")
    if args.reps < 1 or min(args.vus) < 1:
        parser.error("--vus dan --reps harus lebih besar dari nol")

    vus_list = [1] if args.smoke else args.vus
    reps = 1 if args.smoke else args.reps
    duration = "30s" if args.smoke else args.duration

    scenario_dir = RESULTS_DIR / args.scenario
    scenario_dir.mkdir(parents=True, exist_ok=True)
    prefix = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-")
    results_dir = Path(mkdtemp(prefix=prefix, dir=scenario_dir))
    print(f"[loadtest] Results directory: {results_dir}")
    all_runs: List[dict] = []
    failed = False
    for v in vus_list:
        for r in range(1, reps + 1):
            res = run_once(v, duration, r, args.url, args.smoke, results_dir)
            res["scenario"] = args.scenario
            failed |= res["k6_exit_code"] != 0
            if args.prometheus_url:
                try:
                    res["resources"] = capture_resources(args.prometheus_url, args.namespace, res)
                except (OSError, RuntimeError, ValueError) as exc:
                    res["resource_error"] = str(exc)
                    print(f"[loadtest] Resource capture failed for VU={v}, rep={r}: {exc}")
                    failed = True
            all_runs.append(res)

    json_out = results_dir / "experiment_summary.json"
    csv_out = results_dir / "experiment_summary.csv"

    json_out.write_text(json.dumps(all_runs, indent=2), encoding="utf-8")
    fieldnames = [
        "scenario", "vus", "rep", "duration", "started_at", "ended_at", "k6_exit_code",
        "total_requests", "rps", "error_rate", "avg_ms", "p50_ms", "p95_ms", "p99_ms",
        "resource_error",
    ]
    with csv_out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_runs)

    print(f"[loadtest] Saved summary to {csv_out} and {json_out}")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
