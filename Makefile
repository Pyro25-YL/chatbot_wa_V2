.PHONY: up down build ps logs init-llm eval loadtest clean

up:
	docker compose up -d --build

down:
	docker compose down

build:
	docker compose build

ps:
	docker compose ps

logs:
	docker compose logs -f --tail=100

init-llm:
	docker compose exec llm-service ollama pull qwen2.5:1.5b-instruct-q4_K_M

eval:
	python scripts/eval/evaluate.py

loadtest:
	k6 run scripts/loadtest/k6_shion.js

clean:
	docker compose down -v
