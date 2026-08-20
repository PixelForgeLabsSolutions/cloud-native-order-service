# Observability: Prometheus + Grafana

## Установка kube-prometheus-stack

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace \
  --set prometheus.prometheusSpec.serviceMonitorSelectorNilUsesHelmValues=false \
  --set prometheus.prometheusSpec.podMonitorSelectorNilUsesHelmValues=false
```

Второй `--set` позволяет Prometheus подбирать **все** ServiceMonitor в кластере,
а не только с лейблом `release: kube-prometheus-stack`.

## Как Prometheus находит наше приложение

1. Наш Service (`ClusterIP`) помечен лейблами из `_helpers.tpl`.
2. `ServiceMonitor` (см. `helm/order-service/templates/servicemonitor.yaml`)
   выбирает Service по этим лейблам через `selector.matchLabels`.
3. Prometheus сканирует `/api/v1/metrics` каждые 15s (задаётся в `serviceMonitor.interval`).

```yaml
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: order-service
  labels:
    release: prometheus
spec:
  selector:
    matchLabels:
      app: order-service
  endpoints:
    - port: http
      path: /api/v1/metrics
      interval: 15s
```

## Grafana

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80
# http://localhost:3000, логин: admin / prom-operator
```

Импортируйте дашборд по источнику данных Prometheus; найдутся метрики:
`http_requests_total`, `http_request_duration_seconds`, `orders_total`,
`order_create_duration_seconds`, `cache_hit_total` / `cache_miss_total`.

## Что мониторить сразу

| Метрика | Смысл |
|---------|-------|
| `http_requests_total{status="5.."}` | Доля 5xx — SLO/бюджет ошибок |
| `http_request_duration_seconds` | p95/p99 латентности |
| `orders_total` | Бизнес-пропускная способность |
| `cache_hit_total / (hit+miss)` | Эффективность Redis-кеша |
| `go_*` (от prometheus-client) | Память воркера, goroutines |