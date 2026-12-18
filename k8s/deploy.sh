#!/bin/sh
set -eu

REGISTRY="${REGISTRY:-ghcr.io/pyro25-yl}"
TAG="${TAG:-$(git rev-parse --short HEAD)}"
NAMESPACE=shion-akademik

base=$(kubectl kustomize k8s/base)
manifest=$(printf '%s\n' "$base" | sed "s|ghcr.io/pyro25-yl/shion-\([a-z-]*\):latest|${REGISTRY}/shion-\1:${TAG}|g")
if [ "${1:-}" = "--render" ]; then
    printf '%s\n' "$manifest"
    exit 0
fi

kubectl apply -f k8s/base/namespace.yaml
kubectl -n "$NAMESPACE" get secret shion-secret >/dev/null
printf '%s\n' "$manifest" | kubectl apply -f -
kubectl -n "$NAMESPACE" rollout status statefulset/postgres --timeout=180s

# The entrypoint initializes new volumes. Apply the same SQL to pre-existing volumes.
kubectl -n "$NAMESPACE" exec statefulset/postgres -- sh -ec '
    psql --no-psqlrc --set ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
        -f /docker-entrypoint-initdb.d/00_create_databases.sql \
        -f /docker-entrypoint-initdb.d/01_schema.sql
'
kubectl apply -f k8s/monitoring/
kubectl -n "$NAMESPACE" delete hpa shion-api-hpa llm-service-hpa llm-service-hpa-s2 --ignore-not-found
kubectl apply -f k8s/hpa/hpa.yaml
