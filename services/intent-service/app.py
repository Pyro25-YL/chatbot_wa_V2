import os
import signal
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict

import joblib
import numpy as np
from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field
from sentence_transformers import SentenceTransformer

MODEL_NAME = os.getenv("MODEL_NAME", "intfloat/multilingual-e5-small")
ARTIFACT_DIR = Path(os.getenv("ARTIFACT_DIR", str(Path(__file__).resolve().parent / "artifacts")))
ARTIFACT_PATH = ARTIFACT_DIR / "intent_classifier.joblib"
AUTO_TRAIN_IF_MISSING = os.getenv("AUTO_TRAIN_IF_MISSING", "true").lower() == "true"

# --- Prometheus Metrics ---
INTENT_REQUESTS_TOTAL = Counter(
    "intent_requests_total",
    "Total intent prediction requests",
    ["intent", "status"],
)
INTENT_REQUEST_DURATION = Histogram(
    "intent_request_duration_seconds",
    "Latency of intent prediction requests in seconds",
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)
INTENT_ERRORS_TOTAL = Counter(
    "intent_errors_total",
    "Total errors during intent prediction",
    ["error_type"],
)


class AppState:
    embedder: SentenceTransformer | None = None
    classifier = None
    labels: list[str] = []
    shutting_down: bool = False


state = AppState()


def load_models() -> None:
    if not ARTIFACT_PATH.exists() and AUTO_TRAIN_IF_MISSING:
        try:
            from train import train
            print(f"[intent-service] Artifact not found at {ARTIFACT_PATH}. Running auto-train...")
            train()
        except Exception as exc:
            print(f"[intent-service] Auto-train skipped/failed: {exc}")

    print(f"[intent-service] Loading embedding model: {MODEL_NAME}...")
    state.embedder = SentenceTransformer(MODEL_NAME)

    if ARTIFACT_PATH.exists():
        bundle = joblib.load(ARTIFACT_PATH)
        state.classifier = bundle["classifier"]
        state.labels = bundle.get("labels", list(state.classifier.classes_))
        print(f"[intent-service] Loaded classifier from {ARTIFACT_PATH} with labels: {state.labels}")
    else:
        print(f"[intent-service] Warning: Classifier artifact missing at {ARTIFACT_PATH}")


def _handle_shutdown_signal(signum, _frame) -> None:
    print(f"[intent-service] Received signal {signum}. Marking shutting_down=True...")
    state.shutting_down = True


signal.signal(signal.SIGTERM, _handle_shutdown_signal)
signal.signal(signal.SIGINT, _handle_shutdown_signal)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    load_models()
    yield
    state.shutting_down = True
    print("[intent-service] Graceful shutdown complete.")


app = FastAPI(title="SHION Intent Service", version="2.0.0", lifespan=lifespan)


class PredictRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


class PredictResponse(BaseModel):
    intent: str
    confidence: float
    probabilities: Dict[str, float]


@app.get("/healthz")
def healthz():
    if state.shutting_down:
        raise HTTPException(status_code=503, detail="shutting_down")
    return {"status": "ok", "service": "intent-service"}


@app.get("/readyz")
def readyz():
    if state.shutting_down:
        raise HTTPException(status_code=503, detail="shutting_down")
    model_loaded = state.embedder is not None
    classifier_loaded = state.classifier is not None
    if not (model_loaded and classifier_loaded):
        raise HTTPException(
            status_code=503,
            detail={
                "status": "not_ready",
                "model_loaded": model_loaded,
                "classifier_loaded": classifier_loaded,
            },
        )
    return {
        "status": "ready",
        "model_loaded": True,
        "classifier_loaded": True,
        "labels": state.labels,
    }


@app.post("/predict", response_model=PredictResponse)
def predict(req: PredictRequest):
    start = time.perf_counter()
    if state.embedder is None or state.classifier is None:
        INTENT_ERRORS_TOTAL.labels(error_type="model_not_ready").inc()
        INTENT_REQUESTS_TOTAL.labels(intent="unknown", status="503").inc()
        raise HTTPException(status_code=503, detail="Intent model or classifier not ready")

    try:
        # Konvensi multilingual-e5-small: prefix "query: "
        query_text = f"query: {req.text.strip()}"
        emb = state.embedder.encode([query_text], normalize_embeddings=True, show_progress_bar=False)
        X = np.asarray(emb, dtype=np.float32)

        probs = state.classifier.predict_proba(X)[0]
        classes = list(state.classifier.classes_)
        best_idx = int(np.argmax(probs))
        best_intent = str(classes[best_idx])
        confidence = float(probs[best_idx])
        prob_map = {str(cls): round(float(p), 4) for cls, p in zip(classes, probs)}

        elapsed = time.perf_counter() - start
        INTENT_REQUEST_DURATION.observe(elapsed)
        INTENT_REQUESTS_TOTAL.labels(intent=best_intent, status="200").inc()

        return PredictResponse(
            intent=best_intent,
            confidence=round(confidence, 4),
            probabilities=prob_map,
        )
    except Exception as exc:
        INTENT_ERRORS_TOTAL.labels(error_type=type(exc).__name__).inc()
        INTENT_REQUESTS_TOTAL.labels(intent="unknown", status="500").inc()
        raise HTTPException(status_code=500, detail=f"Prediction error: {exc}") from exc


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
