SHELL := /bin/bash
APP_IMAGE ?= order-service
APP_TAG ?= local

.PHONY: help install lint format lint-check test typecheck build run docker-up docker-down \
        migrate tf-init tf-plan tf-apply tf-destroy helm-lint helm-template helm-install \
        kind-create kind-delete prometheus-setup grafana-port

help: ## Список команд
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-18s\033[0m %s\n", $$1, $$2}'

# ---------- Локальная разработка ----------
install: ## Установить зависимости в venv
	python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt

lint: ## Ruff: проверить код
	.venv/bin/ruff check .

format: ## Ruff: отформатировать код
	.venv/bin/ruff format .

lint-check: ## Ruff: проверить формат
	.venv/bin/ruff check . && .venv/bin/ruff format --check .

typecheck: ## Mypy: проверить типы
	.venv/bin/mypy app --ignore-missing-imports

test: ## Запустить юнит-тесты
	.venv/bin/pytest

# ---------- Docker ----------
build: ## Собрать образ (multi-stage, non-root)
	docker build -t $(APP_IMAGE):$(APP_TAG) .

run: ## Запустить приложение локально (uvicorn, 1 воркер)
	ENVIRONMENT=development LOG_FORMAT=text .venv/bin/uvicorn app.main:app --reload

docker-up: ## Поднять compose-стек: Postgres + Redis + миграции + API
	docker compose up -d --build

docker-down: ## Остановить compose-стек
	docker compose down

migrate: ## Применить миграции БД
	docker compose run --rm migrate

# ---------- Kubernetes (KinD) ----------
tf-init: ## Terraform: инициализация провайдеров
	cd terraform/kind-cluster && terraform init

tf-apply: tf-init ## Terraform: создать KinD-кластер и поставить приложение
	cd terraform/kind-cluster && terraform apply -auto-approve

tf-destroy: ## Terraform: уничтожить кластер
	cd terraform/kind-cluster && terraform destroy -auto-approve

tf-plan: tf-init ## Terraform: показать план изменений
	cd terraform/kind-cluster && terraform plan

kind-create: ## Быстро создать кластер без Terraform
	kind create cluster --name dev-cluster --config terraform/kind-cluster/cluster.yaml

kind-delete: ## Удалить кластер
	kind delete cluster --name dev-cluster || true

# ---------- Helm ----------
helm-lint: ## Helm: проверка чарта
	helm lint helm/order-service

helm-template: ## Helm: рендер манифестов
	helm template order-service helm/order-service

helm-install: ## Helm: поставить приложение в текущий кластер
	helm upgrade --install order-service helm/order-service \
		--namespace order-service --create-namespace \
		--set image.repository=$(APP_IMAGE) --set versionTag=$(APP_TAG)

# ---------- Мониторинг ----------
prometheus-setup: ## Установить kube-prometheus-stack в кластер
	helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
	helm repo update
	helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
		--namespace monitoring --create-namespace \
		--set prometheus.prometheusSpec.serviceMonitorSelectorNilUsesHelmValues=false \
		--set prometheus.prometheusSpec.podMonitorSelectorNilUsesHelmValues=false

grafana-port: ## Проброс порта Grafana (логин admin/prom-operator)
	kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80