<p align="center">
  <strong>Cloud-Native Order Service</strong><br/>
  Production-grade микросервис + полный DevOps-стек: Docker, Terraform, Kubernetes, Helm, CI/CD, Observability
</p>

---

## Что это

Эталонный **cloud-native проект** для демонстрации DevOps/SRE-навыков:

1. **Приложение** — асинхронный микросервис на **FastAPI + SQLAlchemy 2.0 (async) + PostgreSQL + Redis**:
   - CRUD заказов, товарные позиции, клиенты;
   - транзакции с `SELECT FOR UPDATE`, миграции **Alembic**;
   - кеш-слой **Redis** (cache-aside) с деградацией при недоступности;
   - structured logging на **structlog** (JSON);
   - метрики **Prometheus** (`http_requests_total`, `http_request_duration_seconds`, `orders_total` и др.);
   - Kubernetes-пробки `/healthz/live` и `/healthz/ready`.
2. **Контейнеризация** — multi-stage `Dockerfile`, non-root пользователь, минимальный базовый образ,
   healthcheck, официальные best practices.
3. **IaC** — `Terraform` (провайдер KinD) разворачивает локальный K8s-кластер одной командой.
4. **Оркестрация** — полноценный **Helm-чарт**: Deployment, Service, Ingress, HPA, ConfigMap,
   Secret, миграционный Job (Helm hooks), ServiceMonitor.
5. **CI/CD** — **GitHub Actions**: lint → tests → сборка и push образа в **GHCR** → деплой в кластер.
6. **Observability** — инструкция по установке **kube-prometheus-stack** и сборке метрик через `ServiceMonitor`.

---

## Архитектура

```
                        ┌──────────────────────────┐
  Client ──► Ingress ──►│  Service (ClusterIP)     │
                        └────────────┬─────────────┘
                                     │
                        ┌────────────▼─────────────┐
                        │  Deployment (Pods)       │
                        │  FastAPI + uvicorn       │
                        │  HPA: CPU/Memory auto    │
                        └───────┬─────────┬────────┘
                                │         │
                     ┌──────────▼─┐   ┌───▼────────┐
                     │ PostgreSQL │   │   Redis    │
                     │ (Alembic)  │   │ (cache)    │
                     └────────────┘   └────────────┘
                                │
                     ┌──────────▼─────────┐
                     │ Prometheus         │
                     │ (ServiceMonitor /metrics) │
                     │       + Grafana    │
                     └────────────────────┘
```

### Стек

| Слой            | Технология                                               |
|-----------------|----------------------------------------------------------|
| Backend         | Python 3.12, FastAPI, SQLAlchemy 2.0 async, asyncpg      |
| Data            | PostgreSQL 16, Redis 7, Alembic                          |
| Контейнеры      | Docker (multi-stage, distroless-like slim, non-root)     |
| IaC             | Terraform + KinD                                         |
| K8s             | Kubernetes, Helm, HPA, Ingress-NGINX                     |
| CI/CD           | GitHub Actions, GHCR                                     |
| Observability   | Prometheus, Grafana, ServiceMonitor, structlog           |
| Качество        | pytest, ruff (lint+format), mypy                         |

---

## Структура репозитория

```
.
├── app/                      # Приложение FastAPI
│   ├── api/v1/               # Роуты: orders, system (health, metrics)
│   ├── core/                 # config (12-factor), logging, metrics, database, redis
│   ├── models/               # SQLAlchemy-модели (Customer, Order, OrderItem)
│   ├── schemas/              # Pydantic-схемы
│   └── services/             # Бизнес-логика (OrderService)
├── migrations/               # Alembic (versions/)
├── tests/                    # pytest + httpx (SQLite in-memory)
├── helm/order-service/       # Helm-чарт (templates/)
├── terraform/kind-cluster/   # Terraform: KinD-кластер + деплой
├── monitoring/               # Observable-инструкции (см. README ниже)
├── .github/workflows/         # GitHub Actions CI/CD
├── Dockerfile                # multi-stage, non-root
├── docker-compose.yml        # Локальный стек: db + redis + migrate + api
└── Makefile                  # Все команды в одном месте
```

---

## Быстрый старт (локально)

### 1. Вариант через docker compose (максимально просто)

```bash
sudo apt install docker compose      # один раз
make docker-up                       # Postgres + Redis + миграции + API
curl http://localhost:8001/api/v1/healthz/ready   # -> ready
open http://localhost:8001/docs
```

### 2. Вариант без Docker (ручной запуск)

```bash
make install                         # venv + зависимости
# поднимите Postgres и Redis локально или укажите URL в .env
cp .env.example .env
make migrate
make run                             # uvicorn
```

### 3. Запуск тестов

```bash
make lint-check typecheck test
```

---

## Развёртывание в Kubernetes

### Способ 1 — Terraform (KinD)

```bash
make tf-apply                        # создаст кластер + установит приложение через Helm
make tf-destroy                      # удалить всё
```

### Способ 2 — вручную

```bash
make kind-create                     # значения из terraform/kind-cluster/cluster.yaml
# установите ingress-контроллер (например, ingress-nginx)
make prometheus-setup                # kube-prometheus-stack (мониторинг)
make helm-install APP_IMAGE=ghcr.io/your-user/order-service APP_TAG=1.0.0
make grafana-port                    # Grafana на http://localhost:3000 (admin/prom-operator)
```

> **Как трафик доходит до Pod?** `Ingress` (host: `order-service.local`) → `Service ClusterIP` → Pod по
> selector-меткам → контейнер на порту 8000. HPA масштабирует Deployment по CPU/Memory.

### Метрики и ServiceMonitor

После установки `kube-prometheus-stack` Prometheus находит приложение через
`ServiceMonitor` (в `helm/order-service/templates/servicemonitor.yaml`), который
по лейблам `/api/v1/metrics` подбирает наш `Service`. Собственные дашборды Grafana
можно строить на `http_requests_total` и `orders_total`.

---

## CI/CD (GitHub Actions)

Пайплайн `.github/workflows/deploy.yml` при **push в `main`**:

1. **job `test`** — `ruff lint`, `ruff format`, `mypy`, `pytest`, `helm lint` + `helm template`;
2. **job `build-push`** — Buildx → login в **GHCR** → push образа с тегами `sha-*` и `latest`;
3. **helm upgrade/install** — если задан секрет `KUBECONFIG` (пример использования секретов в CI).

Секреты (токены GHCR, kubeconfig) хранятся в **Settings → Secrets and variables → Actions**.

---

## Тонкие места (почему так сделано)

| Решение | Зачем |
|---------|-------|
| Multi-stage build | Библиотеки (`asyncpg`, `greenlet`) собираются в builder-стадии, в рантайме — только `.whl`, образ ~120 МБ |
| Non-root + `runAsNonRoot` | Контейнер запускается от UID 100; минимизация последствий при RCE |
| `pool_pre_ping=true` | Защита от сломанных соединений после перезапуска БД |
| Cache-aside + try/except | Redis недоступен → запрос не падает, только кеш деградирует |
| Readiness = DB + Redis ping | K8s не отдаст трафик в Pod, который не готов обслуживать |
| HPA двуметричный | Автоскейлинг по CPU **и** Memory |
| Helm hooks (pre-install) | Миграции выполняются до старта Pod'ов |

---

## Дорожная карта

- [x] FastAPI-приложение + PostgreSQL + Redis + Alembic
- [x] Prometheus-метрики и health-пробки
- [x] Docker (multi-stage, non-root)
- [x] Terraform (KinD)
- [x] Helm-чарт (Deployment/Service/Ingress/HPA/ConfigMap/Secret/Job/ServiceMonitor)
- [x] GitHub Actions (lint/test/build/push/deploy)
- [ ] Очередь задач через Redis Streams (отложенная обработка)
- [ ] ArgoCD / GitOps-манифесты
- [ ] Loki + Grafana для логов
- [ ] k6 / locust нагрузочные тесты

---

## Лицензия

MIT — используйте свободно как портфолио-проект.