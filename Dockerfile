# =============================================================================
# STAGE 1: builder
#   Собираем зависимости поверх полного образа официального Python.
#   Все тяжёлые компиляции (asyncpg, cffi, greenlet) происходят здесь;
#   в конечный образ попадают только .whl-артефакты.
# =============================================================================
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Тулзы для сборки native-расширений, не нужные в рантайме
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libpq-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /wheels

COPY requirements.txt .

RUN pip wheel --wheel-dir=/wheels -r requirements.txt

# =============================================================================
# STAGE 2: runtime
#   Минимальный образ: python + зависимости + код + non-root пользователь.
# =============================================================================
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# (Опционально) системные библиотеки для запуска asyncpg и т.д.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Не-root пользователь, от которого будет работать приложение
RUN addgroup --system app && adduser --system --ingroup app app

WORKDIR /app

COPY requirements.txt /app/requirements.txt

COPY --from=builder /wheels /wheels
RUN pip install --no-index --find-links=/wheels -r /app/requirements.txt \
    && rm -rf /wheels

# Сначала кладём код, затем каталог исключений (переклейка слоёв при изменениях)
COPY --chown=app:app app /app/app
COPY --chown=app:app alembic.ini /app/alembic.ini
COPY --chown=app:app migrations /app/migrations

USER app

EXPOSE 8000

# Уведомляем Prometheus/K8s о горячем старте
STOPSIGNAL SIGINT

HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/healthz/live', timeout=3).status==200 else 1)"

# run_web.sh: при старте применяем миграции, затем запускаем uvicorn.
# Переопределяется через docker-compose/K8s (без миграций на каждый под).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]