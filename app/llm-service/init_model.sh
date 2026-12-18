#!/usr/bin/env sh
set -eu

PRIMARY_MODEL="${OLLAMA_MODEL:-qwen2.5:3b}"
FALLBACK_MODEL="${OLLAMA_FALLBACK_MODEL:-qwen2.5:0.5b}"

if [ "${1:-}" = "--ready" ]; then
    ollama show "${PRIMARY_MODEL}" >/dev/null 2>&1 || ollama show "${FALLBACK_MODEL}" >/dev/null 2>&1
    exit
fi

if ollama show "${PRIMARY_MODEL}" >/dev/null 2>&1; then
    exit 0
fi

echo "[llm-service] Pulling primary model: ${PRIMARY_MODEL}"
if ollama pull "${PRIMARY_MODEL}"; then
    SELECTED_MODEL="${PRIMARY_MODEL}"
else
    echo "[llm-service] Primary pull failed. Falling back to: ${FALLBACK_MODEL}"
    ollama show "${FALLBACK_MODEL}" >/dev/null 2>&1 || ollama pull "${FALLBACK_MODEL}"
    SELECTED_MODEL="${FALLBACK_MODEL}"
fi

echo "[llm-service] Active model: ${SELECTED_MODEL}"
ollama list
