import json
import os
import urllib.request

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b-instruct-q4_K_M")


def fetch_model_metadata(model_name: str = OLLAMA_MODEL) -> dict:
    with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=10) as resp:
        tags_data = json.loads(resp.read().decode("utf-8"))

    matched = next(
        (m for m in tags_data.get("models", []) if m.get("name") == model_name),
        None,
    )
    if not matched and tags_data.get("models"):
        matched = tags_data["models"][0]

    if not matched:
        return {"model": model_name, "digest": None, "status": "not_found"}

    details = matched.get("details", {})
    return {
        "model": matched.get("name"),
        "digest": matched.get("digest"),
        "size_bytes": matched.get("size"),
        "family": details.get("family"),
        "parameter_size": details.get("parameter_size"),
        "quantization_level": details.get("quantization_level"),
    }


if __name__ == "__main__":
    meta = fetch_model_metadata()
    print(json.dumps(meta, indent=2))
