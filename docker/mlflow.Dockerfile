FROM ghcr.io/mlflow/mlflow:v2.16.2 AS builder
RUN pip install --no-cache-dir --target /opt/shion-db psycopg2-binary==2.9.10

FROM ghcr.io/mlflow/mlflow:v2.16.2
COPY --from=builder /opt/shion-db /opt/shion-db
ENV PYTHONPATH=/opt/shion-db
RUN groupadd --gid 1000 appgroup && useradd --uid 1000 --gid 1000 --create-home appuser \
    && install -d -o appuser -g appgroup /mlflow/artifacts
WORKDIR /mlflow
USER appuser
