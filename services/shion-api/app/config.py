import os


class Settings:
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://postgres:postgres@postgres:5432/absensi_KA",
    )
    INTENT_SERVICE_URL: str = os.getenv("INTENT_SERVICE_URL", "http://intent-service:8001").rstrip("/")
    OLLAMA_URL: str = os.getenv("OLLAMA_URL", "http://llm-service:11434").rstrip("/")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b-instruct-q4_K_M")
    OLLAMA_FALLBACK_MODEL: str = os.getenv("OLLAMA_FALLBACK_MODEL", "qwen2.5:0.5b")
    OLLAMA_NUM_THREAD: int = int(os.getenv("OLLAMA_NUM_THREAD", "4"))
    OLLAMA_TEMPERATURE: float = float(os.getenv("OLLAMA_TEMPERATURE", "0.2"))
    OLLAMA_MAX_TOKENS: int = int(os.getenv("OLLAMA_MAX_TOKENS", "256"))
    OLLAMA_TIMEOUT: float = float(os.getenv("OLLAMA_TIMEOUT", "120"))
    WA_GATEWAY_URL: str = os.getenv("WA_GATEWAY_URL", "http://wa-gateway:3001").rstrip("/")
    MAX_HISTORY_TURNS: int = int(os.getenv("MAX_HISTORY_TURNS", "10"))
    PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")


settings = Settings()
