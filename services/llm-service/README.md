# LLM Service (Ollama)

Service ini menjalankan server **Ollama** dengan model default `qwen2.5:1.5b-instruct-q4_K_M` (dan fallback `qwen2.5:0.5b`) yang disimpan di volume persisten `/root/.ollama`.

## Environment Variables Inferensi (Profiling & CPU Throttling)
- `OLLAMA_MODEL` (default: `qwen2.5:1.5b-instruct-q4_K_M`)
- `OLLAMA_FALLBACK_MODEL` (default: `qwen2.5:0.5b`)
- `OLLAMA_NUM_THREAD` (default: `4`)
- `OLLAMA_TEMPERATURE` (default: `0.3`)
- `OLLAMA_MAX_TOKENS` (default: `256`)
- `OLLAMA_KEEP_ALIVE` (default: `24h`)

## Inisialisasi & Cek Digest SHA256
```bash
docker compose exec llm-service sh /llm-config/init_model.sh
python services/llm-service/get_model_digest.py
```
