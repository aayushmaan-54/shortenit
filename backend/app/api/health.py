import asyncio
from collections.abc import Awaitable, Callable

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.clients import redis_client
from app.core import logger
from app.repositories import BaseRepository

router = APIRouter(prefix="/health", tags=["system"])

# Maximum time allowed for each readiness check (seconds)
CHECK_TIMEOUT_S = 1.0


async def _check_redis() -> None:
    await redis_client.ping()


READINESS_CHECKS = {
    "mongodb": BaseRepository.ping,
    "redis": _check_redis,
}


async def _run_check(name: str, check: Callable[[], Awaitable[None]]):
    """Run one check with a timeout; never raise, so one failure can't break the others"""
    try:
        await asyncio.wait_for(check(), timeout=CHECK_TIMEOUT_S)
        return name, True
    except Exception:
        logger.warning("Readiness check failed: %s", name, exc_info=True)
        return name, False


# Check if Application Process is live
@router.get("/live", summary="Liveness probe")
async def live():
    """Process is up; checks no dependencies so a DB/Redis blip doesn't trigger restarts"""
    return {"status": "ok"}


# Check can Application handle traffic
@router.get("/ready", summary="Readiness probe")
async def ready():
    """
    All dependencies reachable;
    returns 503 if any check fails so the load balancer stops routing traffic here;
    """
    results = await asyncio.gather(
        *(_run_check(name, check) for name, check in READINESS_CHECKS.items())
    )
    healthy = all(ok for _, ok in results)

    return JSONResponse(
        status_code=200 if healthy else 503,
        content={
            "status": "ok" if healthy else "unavailable",
            "checks": {name: "ok" if ok else "down" for name, ok in results},
        },
    )
