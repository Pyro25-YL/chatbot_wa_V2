# ---- Stage 1: Python Dependencies Builder (CPU-only PyTorch) ----
FROM python:3.11-slim AS builder

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install PyTorch CPU-only terlebih dahulu agar tidak menarik paket CUDA besar
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch

COPY app/intent-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ---- Stage 2: Non-root Runtime ----
FROM python:3.11-slim AS runner

WORKDIR /app

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/app/hf_cache \
    ARTIFACT_DIR=/app/artifacts \
    DATASET_PATH=/app/data/dataset_wa.jsonl \
    TZ=Asia/Jakarta

RUN groupadd -g 1000 appgroup && \
    useradd -u 1000 -g appgroup -m -s /bin/bash appuser && \
    mkdir -p /app/artifacts /app/hf_cache /app/data && \
    chown -R appuser:appgroup /app

COPY --from=builder /opt/venv /opt/venv
COPY --chown=appuser:appgroup app/intent-service/app.py model/train.py ./
COPY --chown=appuser:appgroup model/data/dataset_wa.jsonl /app/data/dataset_wa.jsonl

USER appuser

EXPOSE 8001

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8001"]
