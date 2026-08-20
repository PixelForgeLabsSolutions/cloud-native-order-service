from fastapi import APIRouter, Response, status

from app.core.database import check_database_health
from app.core.logging import get_logger
from app.core.metrics import metrics_output
from app.core.redis import check_redis_health

logger = get_logger(__name__)

router = APIRouter(tags=["system"])


@router.get(
    "/healthz/live",
    summary="Liveness probe",
    include_in_schema=False,
)
async def liveness() -> dict[str, str]:
    return {"status": "alive"}


@router.get(
    "/healthz/ready",
    summary="Readiness probe",
    include_in_schema=False,
)
async def readiness() -> Response:
    db_ok = await check_database_health()
    redis_ok = await check_redis_health()
    if not db_ok or not redis_ok:
        logger.warning("readiness_failed", db=db_ok, redis=redis_ok)
        return Response(
            content="not ready",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            media_type="text/plain",
        )
    return Response(content="ready", status_code=status.HTTP_200_OK)


@router.get(
    "/metrics",
    summary="Prometheus metrics",
    include_in_schema=False,
)
async def metrics() -> Response:
    return Response(
        content=metrics_output(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
