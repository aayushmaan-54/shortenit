import time

from fastapi import Request

from app.core import logger


async def logging_middleware(request: Request, call_next):
    """
    Log each request with its method, path, status code, and processing time.
    """
    start_time = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        process_time = time.perf_counter() - start_time
        logger.exception(
            "%s %s - 500 (%.1f ms)",
            request.method,
            request.url.path,
            process_time * 1000,
            extra={"process_time_s": round(process_time, 4)},
        )
        raise
    process_time = time.perf_counter() - start_time

    logger.info(
        "%s %s - %s (%.1f ms)",
        request.method,
        request.url.path,
        response.status_code,
        process_time * 1000,
        extra={"process_time_s": round(process_time, 4)},
    )

    return response
