import argparse
import csv
import json
import os
import subprocess
from pathlib import Path
from typing import List

RESULTS_DIR = Path(__file__).resolve().parent / "results"
K6_SCRIPT = Path(__file__).resolve().parent / "k6_shion.js"


def run_once(vus: int, duration: str, rep: int, shion_url: str, smoke: bool) -> dict:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_file = RESULTS_DIR / f"run_vu{vus}_rep{rep}.json"

    env = os.environ.copy()
    env["SHION_API_URL"] = shion_url
    env["VUS"] = str(vus)
    env["DURATION"] = duration
    env["SMOKE"] = "true" if smoke else "false"
    env["SUMMARY_OUT"] = str(out_file)

    print(f"[loadtest] Running VU={vus}, duration={duration}, rep={rep}...")
    subprocess.run(["k6", "run", str(K6_SCRIPT)], env=env, check=True)

    data = json.loads(out_file.read_text(encoding="utf-8"))
    data["rep"] = rep
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description="Run k6 SHION load test experiments (3x repetitions)")
    parser.add_argument("--vus", type=int, nargs="+", default=[1, 5, 10], help="Daftar skenario VU")
    parser.add_argument("--duration", type=str, default="5m", help="Durasi tiap run (default: 5m)")
    parser.add_argument("--reps", type=int, default=3, help="Jumlah pengulangan per skenario (default: 3)")
    parser.add_argument("--url", type=str, default="http://localhost:8000", help="URL shion-api")
    parser.add_argument("--smoke", action="store_true", help="Mode smoke test singkat (1 VU, 30s, 1x)")
    args = parser.parse_args()

    vus_list = [1] if args.smoke else args.vus
    reps = 1 if args.smoke else args.reps
    duration = "30s" if args.smoke else args.duration

    all_runs: List[dict] = []
    for v in vus_list:
        for r in range(1, reps + 1):
            res = run_once(v, duration, r, args.url, args.smoke)
            all_runs.append(res)

    json_out = RESULTS_DIR / "experiment_summary.json"
    csv_out = RESULTS_DIR / "experiment_summary.csv"

    json_out.write_text(json.dumps(all_runs, indent=2), encoding="utf-8")
    fieldnames = ["vus", "rep", "duration", "total_requests", "rps", "error_rate", "avg_ms", "p50_ms", "p95_ms", "p99_ms"]
    with csv_out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_runs)

    print(f"[loadtest] Saved summary to {csv_out} and {json_out}")


if __name__ == "__main__":
    main()
