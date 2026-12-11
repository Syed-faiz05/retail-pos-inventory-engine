from datetime import datetime, timezone
from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import check_database_connectivity

router = APIRouter(tags=["health"])


@router.get("/health")
def get_health(request: Request) -> dict[str, str]:
    settings = get_settings()
    correlation_id = request.headers.get("x-correlation-id", "")
    return {
        "status": "ok",
        "service": "transaction-engine",
        "environment": settings.app_env,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "correlation_id": correlation_id,
    }


@router.get("/health/db")
def get_database_health() -> JSONResponse:
    connected, detail = check_database_connectivity()
    http_status = status.HTTP_200_OK if connected else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(
        status_code=http_status,
        content={
            "status": "ok" if connected else "degraded",
            "service": "transaction-engine",
            "database": detail,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
