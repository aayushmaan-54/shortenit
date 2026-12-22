import logging
from logging.config import dictConfig

from .config import settings
from .request_context import request_id_context

LOG_LEVEL = "DEBUG" if settings.debug else "INFO"
ACTIVE_FORMATTER = "standard" if settings.debug else "json"


# Log filter is log that is actually log info so we add request id to the current log record
class RequestIdFilter(logging.Filter):
    """Attach current request id to every record, so any log inside a request can be traced"""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = request_id_context.get()
        return True


LOGGING_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,  # ensures Uvicorn startup & error loggers logs aren't silenced
    "formatters": {  # Shape of the log output
        "standard": {  # Name of the formatter
            "format": "%(asctime)s - %(name)s - %(levelname)s - [%(request_id)s] - %(message)s",
            "datefmt": "%d-%m-%Y %H:%M:%S",
        },
        "json": {
            "()": "pythonjsonlogger.json.JsonFormatter",
            # JSON keys that will appear in the log output
            "format": "%(asctime)s %(name)s %(levelname)s %(message)s",
        },
    },
    "filters": {
        "request_id": {"()": RequestIdFilter},
    },
    "handlers": {  # Destination of the log output
        "console": {  # Name of the handler
            "class": "logging.StreamHandler",
            "formatter": ACTIVE_FORMATTER,  # formatter name
            "level": LOG_LEVEL,
            "stream": "ext://sys.stdout",  # Default: use stderr, but we want to use stdout for container app
            "filters": ["request_id"],
        },
    },
    "loggers": {  # Define loggers for python
        "root": {  # Root logger
            "handlers": ["console"],
            "level": "WARNING",  # Hardcoded
        },
        "app": {  # Logger name
            "handlers": ["console"],
            "level": LOG_LEVEL,
            "propagate": False,
        },
        # Uvicorn's HTTP access logs; silenced (it only logs at INFO) as
        # `logging_middleware` already logs each request with request id + duration
        "uvicorn.access": {
            "handlers": ["console"],
            "level": "WARNING",  # Hardcoded
            "propagate": False,
        },
        # Override Uvicorn's startup/shutdown & error logs
        "uvicorn.error": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}

dictConfig(LOGGING_CONFIG)

logger = logging.getLogger("app")
