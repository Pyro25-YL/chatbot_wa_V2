REGISTRY ?= ghcr.io/pyro25-yl
TAG ?= $(shell git rev-parse --short HEAD 2>/dev/null || echo latest)
KIND_CLUSTER_NAME ?= shion-cluster
SERVICES := wa-gateway shion-api intent-service chat-simulator postgres mlflow llm-service
IMAGE_NAMES := $(addprefix shion-,$(patsubst shion-%,%,$(SERVICES)))
APP_CONTEXT_SERVICES := wa-gateway shion-api chat-simulator
SCENARIO ?= default
LOADTEST_ARGS ?=

.PHONY: up down build push load-kind deploy ps logs init-llm eval loadtest smoke-test clean

up:
	docker compose up -d --build

down:
	docker compose down

build:
	@set -e; for service in $(SERVICES); do \
		context=.; \
		case " $(APP_CONTEXT_SERVICES) " in *" $$service "*) context=./app/$$service ;; esac; \
		docker build -f docker/$$service.Dockerfile -t $(REGISTRY)/shion-$${service#shion-}:$(TAG) "$$context"; \
	done

push: build
	@set -e; for image in $(IMAGE_NAMES); do docker push $(REGISTRY)/$$image:$(TAG); done

load-kind: build
	kind load docker-image --name $(KIND_CLUSTER_NAME) $(foreach image,$(IMAGE_NAMES),$(REGISTRY)/$(image):$(TAG))

deploy:
	REGISTRY=$(REGISTRY) TAG=$(TAG) sh k8s/deploy.sh

ps:
	docker compose ps

logs:
	docker compose logs -f --tail=100

init-llm:
	docker compose exec llm-service /usr/local/bin/init_model.sh

eval:
	python model/evaluate.py

loadtest:
	python experiments/run_experiments.py --scenario $(SCENARIO) $(LOADTEST_ARGS)

smoke-test:
	python experiments/run_experiments.py --smoke --scenario smoke $(LOADTEST_ARGS)

clean:
	docker compose down -v
