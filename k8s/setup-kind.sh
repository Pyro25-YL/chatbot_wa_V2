#!/usr/bin/env sh
set -eu

CLUSTER_NAME="${KIND_CLUSTER_NAME:-shion-cluster}"
METRICS_SERVER_VERSION="${METRICS_SERVER_VERSION:-v0.8.0}"

echo "[kind] Creating multi-node cluster (${CLUSTER_NAME}: 1 control-plane + 2 workers)..."
kind create cluster --name "${CLUSTER_NAME}" --config k8s/kind-config.yaml

echo "[kind] Installing metrics-server..."
kubectl apply -f "https://github.com/kubernetes-sigs/metrics-server/releases/download/${METRICS_SERVER_VERSION}/components.yaml"

echo "[kind] Patching metrics-server with --kubelet-insecure-tls for kind..."
kubectl -n kube-system patch deployment metrics-server --type='json' \
  -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'

kubectl -n kube-system rollout status deployment/metrics-server --timeout=120s
echo "[kind] Cluster & metrics-server ready!"
