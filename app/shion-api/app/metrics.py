from prometheus_client import Counter, Gauge, Histogram

SHION_REQUESTS_TOTAL = Counter(
    "shion_requests_total",
    "Total incoming requests to shion-api",
    ["intent", "source", "status"],
)

SHION_REQUEST_DURATION = Histogram(
    "shion_request_duration_seconds",
    "End-to-end request processing latency in shion-api",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
)

SHION_ERRORS_TOTAL = Counter(
    "shion_errors_total",
    "Total errors in shion-api by stage",
    ["stage", "error_type"],
)

SHION_LLM_JSON_ATTEMPTS_TOTAL = Counter(
    "shion_llm_json_attempts_total",
    "LLM JSON extraction validation outcomes",
    ["outcome"],  # valid_first_try | valid_after_retry | invalid
)

SHION_LLM_JSON_VALID_RATIO = Gauge(
    "shion_llm_json_valid_ratio",
    "Running ratio of valid JSON responses from LLM (0.0 to 1.0)",
)

SHION_LLM_LATENCY_SECONDS = Histogram(
    "shion_llm_latency_seconds",
    "Latency of Ollama LLM calls in seconds",
    buckets=(0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 40.0),
)

SHION_LLM_REQUESTS_TOTAL = Counter(
    "shion_llm_requests_total",
    "Ollama inference attempts",
    ["model", "outcome"],
)

SHION_LLM_TOKENS_PER_SECOND = Gauge(
    "shion_llm_tokens_per_second",
    "Latest measured Ollama generation throughput in tokens/sec",
)

_json_valid_count = 0
_json_total_count = 0


def record_json_validation(outcome: str) -> None:
    global _json_valid_count, _json_total_count
    SHION_LLM_JSON_ATTEMPTS_TOTAL.labels(outcome=outcome).inc()
    _json_total_count += 1
    if outcome in ("valid_first_try", "valid_after_retry"):
        _json_valid_count += 1
    if _json_total_count > 0:
        SHION_LLM_JSON_VALID_RATIO.set(round(_json_valid_count / _json_total_count, 4))
