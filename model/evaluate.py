import argparse
import csv
import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import mlflow
import numpy as np
from pydantic import BaseModel, ValidationError
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = Path(__file__).resolve().parent / "data" / "uji_sintetis.jsonl"
OUT_DIR = ROOT_DIR / "mlops" / "eval" / "results"

INTENT_SERVICE_URL = os.getenv("INTENT_SERVICE_URL", "http://localhost:8001").rstrip("/")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_NUM_THREAD = int(os.getenv("OLLAMA_NUM_THREAD", "4"))
OLLAMA_TEMPERATURE = float(os.getenv("OLLAMA_TEMPERATURE", "0.2"))
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "180"))
PROMPT_VERSION = os.getenv("PROMPT_VERSION", "v2.0")


class ExtractedEntities(BaseModel):
    mata_kuliah: Optional[str] = None
    judul_tugas: Optional[str] = None
    tenggat: Optional[str] = None
    hari: Optional[str] = None


def normalize_text(val: Optional[str]) -> str:
    if not val:
        return ""
    return re.sub(r"\s+", " ", str(val).strip().lower())


def token_f1(pred: Optional[str], gold: Optional[str]) -> Optional[float]:
    if gold is None and pred is None:
        return None
    p_toks = normalize_text(pred).split()
    g_toks = normalize_text(gold).split()
    if not g_toks and not p_toks:
        return 1.0
    if not g_toks or not p_toks:
        return 0.0
    common = sum(min(p_toks.count(t), g_toks.count(t)) for t in set(p_toks))
    if common == 0:
        return 0.0
    prec = common / len(p_toks)
    rec = common / len(g_toks)
    return 2 * prec * rec / (prec + rec)


def fetch_ollama_digest() -> Dict[str, Any]:
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(f"{OLLAMA_URL}/api/tags")
            resp.raise_for_status()
            models = resp.json().get("models", [])
            matched = next((m for m in models if m.get("name") == OLLAMA_MODEL), None)
            if matched:
                details = matched.get("details", {})
                return {
                    "model_tag": matched.get("name"),
                    "model_digest_sha256": matched.get("digest"),
                    "quantization": details.get("quantization_level"),
                    "parameter_size": details.get("parameter_size"),
                }
    except Exception:
        pass
    return {
        "model_tag": OLLAMA_MODEL,
        "model_digest_sha256": "unavailable",
        "quantization": "unavailable",
        "parameter_size": "unavailable",
    }


def extract_json_block(raw: str) -> str:
    cleaned = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence:
        return fence.group(1)
    brace = re.search(r"\{.*\}", cleaned, re.DOTALL)
    return brace.group(0) if brace else cleaned


def call_llm_extract(client: httpx.Client, text: str, intent: str) -> Tuple[Optional[ExtractedEntities], bool, float, Optional[float]]:
    system_msg = (
        "You are an accurate academic entity extractor for Indonesian WhatsApp messages. "
        "Return ONLY valid JSON matching schema: "
        '{"mata_kuliah": string|null, "judul_tugas": string|null, "tenggat": string|null, "hari": string|null}.'
    )
    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": f"Intent: {intent}\nPesan: {text}"},
    ]

    total_latency = 0.0
    last_tps: Optional[float] = None

    for attempt in (1, 2):
        t0 = time.perf_counter()
        try:
            resp = client.post(
                f"{OLLAMA_URL}/api/chat",
                json={
                    "model": OLLAMA_MODEL,
                    "messages": messages,
                    "stream": False,
                    "format": "json",
                    "options": {
                        "temperature": OLLAMA_TEMPERATURE,
                        "num_predict": 96,
                        "num_ctx": 1024,
                        "num_thread": OLLAMA_NUM_THREAD,
                        "repeat_penalty": 1.2,
                    },
                },
                timeout=OLLAMA_TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json()
            total_latency += time.perf_counter() - t0
        except httpx.TimeoutException:
            total_latency += time.perf_counter() - t0
            continue

        ec, ed = data.get("eval_count"), data.get("eval_duration")
        if ec and ed and ed > 0:
            last_tps = float(ec) / (float(ed) / 1e9)

        raw = data.get("message", {}).get("content", "")
        try:
            parsed = ExtractedEntities.model_validate_json(extract_json_block(raw))
            return parsed, True, total_latency, last_tps
        except (ValidationError, json.JSONDecodeError) as exc:
            if attempt == 1:
                messages.append({"role": "assistant", "content": raw})
                messages.append({
                    "role": "user",
                    "content": f"Output bukan JSON valid ({exc}). Perbaiki dan kembalikan HANYA JSON.",
                })

    return None, False, total_latency, last_tps


def load_rows(path: Path) -> List[Dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate SHION Akademik v2 AI Pipeline")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--test-ratio", type=float, help="Proporsi opsional untuk mengambil subset dari data uji")
    parser.add_argument("--all", action="store_true", help="Evaluasi seluruh dataset tanpa split")
    parser.add_argument("--skip-llm", action="store_true", help="Lewati evaluasi ekstraksi LLM (hanya intent-service)")
    parser.add_argument("--output-dir", type=Path, default=OUT_DIR)
    args = parser.parse_args()

    rows = load_rows(args.dataset)
    if not rows:
        parser.error(f"Data uji kosong: {args.dataset}")
    if args.test_ratio is not None and not args.all:
        labels = [r["intent"] for r in rows]
        _, eval_rows = train_test_split(rows, test_size=args.test_ratio, random_state=42, stratify=labels)
    else:
        eval_rows = rows

    print(f"[eval] Evaluating {len(eval_rows)} samples from {args.dataset}...")

    y_true: List[str] = []
    y_pred: List[str] = []
    intent_latencies: List[float] = []
    llm_latencies: List[float] = []
    tps_values: List[float] = []
    json_valid_flags: List[bool] = []
    mk_f1s: List[float] = []
    judul_f1s: List[float] = []
    tenggat_ems: List[float] = []

    predictions_log: List[Dict[str, Any]] = []
    errors_log: List[Dict[str, Any]] = []

    with httpx.Client() as client:
        for row in eval_rows:
            t0 = time.perf_counter()
            r_intent = client.post(f"{INTENT_SERVICE_URL}/predict", json={"text": row["text"]}, timeout=15.0)
            r_intent.raise_for_status()
            intent_lat = time.perf_counter() - t0
            intent_latencies.append(intent_lat)

            pred_intent = r_intent.json()["intent"]
            gold_intent = row["intent"]
            y_true.append(gold_intent)
            y_pred.append(pred_intent)

            record: Dict[str, Any] = {
                "id": row.get("id"),
                "text": row["text"],
                "gold_intent": gold_intent,
                "pred_intent": pred_intent,
                "intent_correct": pred_intent == gold_intent,
            }

            if pred_intent != gold_intent:
                errors_log.append({
                    "id": row.get("id"),
                    "stage": "intent",
                    "text": row["text"],
                    "expected": gold_intent,
                    "predicted": pred_intent,
                })

            if not args.skip_llm and gold_intent in ("tambah_tugas", "tanya_jadwal"):
                gold_ent = row.get("entities") or {}
                extracted, is_valid, llm_lat, tps = call_llm_extract(client, row["text"], pred_intent)
                json_valid_flags.append(is_valid)
                llm_latencies.append(llm_lat)
                if tps is not None:
                    tps_values.append(tps)

                record["json_valid"] = is_valid
                if is_valid and extracted is not None:
                    record["pred_entities"] = extracted.model_dump()
                    if gold_ent.get("mata_kuliah") is not None:
                        f1_mk = token_f1(extracted.mata_kuliah, gold_ent.get("mata_kuliah"))
                        if f1_mk is not None:
                            mk_f1s.append(f1_mk)
                    if gold_ent.get("judul_tugas") is not None:
                        f1_j = token_f1(extracted.judul_tugas, gold_ent.get("judul_tugas"))
                        if f1_j is not None:
                            judul_f1s.append(f1_j)
                    if gold_ent.get("tenggat") is not None:
                        em = 1.0 if normalize_text(extracted.tenggat) == normalize_text(gold_ent.get("tenggat")) else 0.0
                        tenggat_ems.append(em)
                        if em == 0.0:
                            errors_log.append({
                                "id": row.get("id"),
                                "stage": "tenggat_em",
                                "text": row["text"],
                                "expected": gold_ent.get("tenggat"),
                                "predicted": extracted.tenggat,
                            })
                else:
                    errors_log.append({
                        "id": row.get("id"),
                        "stage": "llm_json",
                        "text": row["text"],
                        "expected": "valid_json",
                        "predicted": "invalid_json",
                    })

            predictions_log.append(record)

    metrics: Dict[str, float] = {
        "intent_accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "intent_macro_f1": round(float(f1_score(y_true, y_pred, average="macro")), 4),
        "intent_latency_avg_ms": round(float(np.mean(intent_latencies) * 1000), 2) if intent_latencies else 0.0,
        "intent_latency_p95_ms": round(float(np.percentile(intent_latencies, 95) * 1000), 2) if intent_latencies else 0.0,
    }
    if json_valid_flags:
        metrics["llm_json_validity_rate"] = round(sum(json_valid_flags) / len(json_valid_flags), 4)
    if mk_f1s:
        metrics["field_f1_mata_kuliah"] = round(float(np.mean(mk_f1s)), 4)
    if judul_f1s:
        metrics["field_f1_judul_tugas"] = round(float(np.mean(judul_f1s)), 4)
    if tenggat_ems:
        metrics["exact_match_tenggat"] = round(float(np.mean(tenggat_ems)), 4)
    if llm_latencies:
        metrics["llm_latency_avg_s"] = round(float(np.mean(llm_latencies)), 3)
        metrics["llm_latency_p95_s"] = round(float(np.percentile(llm_latencies, 95)), 3)
    if tps_values:
        metrics["llm_tokens_per_sec_avg"] = round(float(np.mean(tps_values)), 2)

    model_meta = {} if args.skip_llm else fetch_ollama_digest()
    params = {
        "prompt_version": PROMPT_VERSION,
        "dataset_path": str(args.dataset),
        "dataset_sha256": hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
        "eval_samples": len(eval_rows),
        "ollama_num_thread": OLLAMA_NUM_THREAD,
        "ollama_temperature": OLLAMA_TEMPERATURE,
        **model_meta,
    }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    pred_file = args.output_dir / "eval_predictions.json"
    err_file = args.output_dir / "eval_errors.csv"
    report = {"parameters": params, "metrics": metrics, "predictions": predictions_log}
    pred_file.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    with err_file.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "stage", "text", "expected", "predicted"])
        writer.writeheader()
        writer.writerows(errors_log)

    tracking_uri = os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000")
    try:
        mlflow.set_tracking_uri(tracking_uri)
        mlflow.set_experiment("shion-akademik-eval")
        with mlflow.start_run(run_name=f"eval-{PROMPT_VERSION}"):
            mlflow.log_params(params)
            mlflow.log_metrics(metrics)
            mlflow.log_artifact(str(pred_file))
            mlflow.log_artifact(str(err_file))
        print(f"[eval] Logged evaluation to MLflow: {tracking_uri}")
    except Exception as exc:
        local_uri = (ROOT_DIR / "mlruns").as_uri()
        print(f"[eval] MLflow server unreachable ({exc}); logging to {local_uri}")
        mlflow.set_tracking_uri(local_uri)
        mlflow.set_experiment("shion-akademik-eval")
        with mlflow.start_run(run_name=f"eval-{PROMPT_VERSION}"):
            mlflow.log_params(params)
            mlflow.log_metrics(metrics)
            mlflow.log_artifact(str(pred_file))
            mlflow.log_artifact(str(err_file))

    print("\n=== SHION Akademik v2 Evaluation Metrics ===")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
