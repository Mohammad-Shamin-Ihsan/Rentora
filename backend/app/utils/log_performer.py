import functools
import inspect
import logging
import time
import uuid

logger = logging.getLogger("rentora")


def _log_start(func) -> tuple[str, float]:
    correlation_id = uuid.uuid4().hex[:8]
    logger.info("start name=%s correlation_id=%s", func.__qualname__, correlation_id)
    return correlation_id, time.monotonic()


def _log_end(func, correlation_id: str, start: float, exc: Exception | None = None) -> None:
    duration_ms = (time.monotonic() - start) * 1000
    if exc is None:
        logger.info("done name=%s correlation_id=%s duration_ms=%.1f", func.__qualname__, correlation_id, duration_ms)
    else:
        logger.warning(
            "fail name=%s correlation_id=%s duration_ms=%.1f error_type=%s",
            func.__qualname__, correlation_id, duration_ms, type(exc).__name__,
        )


def log_performer(func):
    """Logs start/end, duration, success/failure, and a correlation id for
    any function, sync or async. Never touches arguments or return values,
    so it has nothing to accidentally leak (tokens, passwords, private
    messages)."""
    if inspect.iscoroutinefunction(func):
        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            correlation_id, start = _log_start(func)
            try:
                result = await func(*args, **kwargs)
            except Exception as exc:
                _log_end(func, correlation_id, start, exc)
                raise
            _log_end(func, correlation_id, start)
            return result
        return async_wrapper

    @functools.wraps(func)
    def sync_wrapper(*args, **kwargs):
        correlation_id, start = _log_start(func)
        try:
            result = func(*args, **kwargs)
        except Exception as exc:
            _log_end(func, correlation_id, start, exc)
            raise
        _log_end(func, correlation_id, start)
        return result
    return sync_wrapper
