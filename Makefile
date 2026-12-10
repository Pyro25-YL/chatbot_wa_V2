REGISTRY ?= ghcr.io/pyro25-yl
TAG ?= $(shell git rev-parse --short HEAD 2>/dev/null || echo latest)

.PHONY: up down build push deploy ps logs init-llm eval loadtest smoke-test clean

up:
	docker compose up -d --build

down:
	docker compose down

build:
	docker build -t $(REGISTRY)/shion-wa-gateway:$(TAG) ./services/wa-gateway
	docker build -t $(REGISTRY)/shion-api:$(TAG) ./services/shion-api
	docker build -t $(REGISTRY)/shion-intent-service:$(TAG) ./services/intent-service
	docker build -t $(REGISTRY)/shion-chat-simulator:$(TAG) ./services/chat-simulator

push: build
	docker push $(REGISTRY)/shion-wa-gateway:$(TAG)
	docker push $(REGISTRY)/shion-api:$(TAG)
	docker push $(REGISTRY)/shion-intent-service:$(TAG)
	docker push $(REGISTRY)/shion-chat-simulator:$(TAG)

deploy:
	kubectl apply -k k8s/base
	kubectl apply -f k8s/monitoring/
	kubectl apply -f k8s/hpa/hpa.yaml

ps:
	docker compose ps

logs:
	docker compose logs -f --tail=100

init-llm:
	docker compose exec llm-service sh /llm-config/init_model.sh

eval:
	python scripts/eval/evaluate.py

loadtest:
	python scripts/loadtest/run_experiments.py

smoke-test:
	python scripts/loadtest/run_experiments.py --smoke

clean:
	docker compose down -v
