#!/usr/bin/env sh
set -eu

PRIMARY_MODEL="${OLLAMA_MODEL:-qwen2.5:1.5b-instruct-q4_K_M}"
FALLBACK_MODEL="${OLLAMA_FALLBACK_MODEL:-qwen2.5:0.5b}"

echo "[llm-service] Pulling primary model: ${PRIMARY_MODEL}"
if ollama pull "${PRIMARY_MODEL}"; then
    SELECTED_MODEL="${PRIMARY_MODEL}"
else
    echo "[llm-service] Primary pull failed. Falling back to: ${FALLBACK_MODEL}"
    ollama pull "${FALLBACK_MODEL}"
    SELECTED_MODEL="${FALLBACK_MODEL}"
fi

echo "[llm-service] Active model: ${SELECTED_MODEL}"
ollama list
