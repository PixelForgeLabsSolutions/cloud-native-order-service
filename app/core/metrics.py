import time
from collections.abc import Callable
from functools import wraps

from fastapi import Request, Response
from prometheus_client import Counter, Histogram, generate_latest
from prometheus_client.registry import REGISTRY

# HTTP-level metrics
HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)
HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

# Business-level metrics
ORDERS_TOTAL = Counter(
    "orders_total",
    "Total orders created",
    ["source"],
)
ORDERS_PROCESSED_TOTAL = Counter(
    "orders_processed_total",
    "Total orders processed by worker",
    ["status"],
)
ORDER_CREATE_DURATION_SECONDS = Histogram(
    "order_create_duration_seconds",
    "Time spent creating an order",
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)
CACHE_HIT_TOTAL = Counter(
    "cache_hit_total",
    "Cache hits",
    ["cache"],
)
CACHE_MISS_TOTAL = Counter(
    "cache_miss_total",
    "Cache misses",
    ["cache"],
)


async def prometheus_middleware(request: Request, call_next: Callable) -> Response:
    start = time.perf_counter()
    response = await call_next(request)
    duration = time.perf_counter() - start
    if not request.url.path.startswith("/metrics"):
        HTTP_REQUESTS_TOTAL.labels(
            method=request.method,
            path=request.url.path,
            status=response.status_code,
        ).inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(method=request.method, path=request.url.path).observe(
            duration
        )
    return response


def observe_order_create(func: Callable) -> Callable:
    @wraps(func)
    async def wrapper(*args, **kwargs):
        start = time.perf_counter()
        result = await func(*args, **kwargs)
        ORDER_CREATE_DURATION_SECONDS.observe(time.perf_counter() - start)
        return result

    return wrapper


def metrics_output() -> bytes:
    return generate_latest(REGISTRY)
