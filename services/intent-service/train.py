import json
import os
from pathlib import Path
from typing import Tuple, List

import joblib
import mlflow
import mlflow.sklearn
import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import train_test_split

MODEL_NAME = os.getenv("MODEL_NAME", "intfloat/multilingual-e5-small")
_P = Path(__file__).resolve()
DEFAULT_DATASET = (
    _P.parent / "data" / "dataset_wa.jsonl"
    if (_P.parent / "data" / "dataset_wa.jsonl").exists()
    else (_P.parents[2] / "data" / "dataset_wa.jsonl" if len(_P.parents) > 2 else Path("/app/data/dataset_wa.jsonl"))
)
DATASET_PATH = Path(os.getenv("DATASET_PATH", str(DEFAULT_DATASET)))
ARTIFACT_DIR = Path(os.getenv("ARTIFACT_DIR", str(Path(__file__).resolve().parent / "artifacts")))
ARTIFACT_PATH = ARTIFACT_DIR / "intent_classifier.joblib"

TARGET_ACCURACY = 0.85
TARGET_MACRO_F1 = 0.80


def load_dataset(path: Path) -> Tuple[List[str], List[str]]:
    if not path.exists():
        raise FileNotFoundError(f"Dataset tidak ditemukan di: {path}")

    texts: List[str] = []
    labels: List[str] = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            text = (row.get("text") or "").strip()
            intent = (row.get("intent") or "").strip()
            if not text or not intent:
                raise ValueError(f"Baris {line_no} tidak memiliki 'text' atau 'intent'")
            # Konvensi multilingual-e5-small: tambahkan prefix "query: "
            texts.append(f"query: {text}")
            labels.append(intent)
    return texts, labels


def log_to_mlflow(params: dict, metrics: dict, clf: LogisticRegression, artifact_path: Path) -> None:
    tracking_uri = os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000")
    experiment_name = os.getenv("MLFLOW_EXPERIMENT_NAME", "shion-intent-classifier")

    def _run_log(uri: str) -> None:
        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment(experiment_name)
        with mlflow.start_run(run_name="e5-small-logreg"):
            mlflow.log_params(params)
            mlflow.log_metrics(metrics)
            mlflow.sklearn.log_model(clf, artifact_path="classifier")
            mlflow.log_artifact(str(artifact_path), artifact_path="bundle")

    try:
        _run_log(tracking_uri)
        print(f"[train] Metrics & model logged to MLflow server: {tracking_uri}")
    except Exception as exc:
        local_uri = f"file://{(Path(__file__).resolve().parent / 'mlruns').as_posix()}"
        print(f"[train] MLflow server unreachable ({exc}); falling back to local: {local_uri}")
        try:
            _run_log(local_uri)
            print("[train] Logged to local mlruns fallback.")
        except Exception as local_exc:
            print(f"[train] Warning: MLflow local fallback failed: {local_exc}")


def train() -> dict:
    print(f"[train] Loading dataset from {DATASET_PATH}...")
    texts, labels = load_dataset(DATASET_PATH)
    print(f"[train] Loaded {len(texts)} samples across {len(set(labels))} intents.")

    print(f"[train] Loading embedding model: {MODEL_NAME}...")
    embedder = SentenceTransformer(MODEL_NAME)
    embeddings = embedder.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    X = np.asarray(embeddings, dtype=np.float32)
    y = np.asarray(labels)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    params = {
        "embedding_model": MODEL_NAME,
        "classifier": "LogisticRegression",
        "max_iter": 1000,
        "C": 2.0,
        "class_weight": "balanced",
        "test_size": 0.25,
        "random_state": 42,
        "num_samples": len(texts),
    }

    clf = LogisticRegression(
        max_iter=params["max_iter"],
        C=params["C"],
        class_weight=params["class_weight"],
        random_state=params["random_state"],
    )
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)
    acc = float(accuracy_score(y_test, y_pred))
    macro_f1 = float(f1_score(y_test, y_pred, average="macro"))

    print("\n=== Evaluation Report ===")
    print(classification_report(y_test, y_pred, zero_division=0))
    print(f"Accuracy : {acc:.4f} (Target >= {TARGET_ACCURACY})")
    print(f"Macro-F1 : {macro_f1:.4f} (Target >= {TARGET_MACRO_F1})")

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    bundle = {
        "classifier": clf,
        "model_name": MODEL_NAME,
        "labels": list(clf.classes_),
        "metrics": {"accuracy": acc, "macro_f1": macro_f1},
    }
    joblib.dump(bundle, ARTIFACT_PATH)
    print(f"[train] Saved classifier artifact to {ARTIFACT_PATH}")

    log_to_mlflow(params, {"accuracy": acc, "macro_f1": macro_f1}, clf, ARTIFACT_PATH)
    return bundle


if __name__ == "__main__":
    train()
