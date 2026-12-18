# LLM Service (Ollama)

Service menjalankan Ollama dengan model utama `qwen2.5:3b` dan fallback `qwen2.5:0.5b`. Model disimpan di volume persisten `/var/lib/ollama`, dengan proses berjalan sebagai UID 10001.

## Environment Variables Inferensi (Profiling & CPU Throttling)
- `OLLAMA_MODEL` (default: `qwen2.5:3b`)
- `OLLAMA_FALLBACK_MODEL` (default: `qwen2.5:0.5b`)
- `OLLAMA_NUM_THREAD` (default: `8`)
- `OLLAMA_TEMPERATURE` (default: `0.2`)
- `OLLAMA_MAX_TOKENS` (default: `512`)
- `OLLAMA_TIMEOUT` (default: `120`)
- `OLLAMA_KEEP_ALIVE` (default: `24h`)

## Inisialisasi & Cek Digest SHA256
```bash
docker compose exec llm-service /usr/local/bin/init_model.sh --ready
python app/llm-service/get_model_digest.py
```
