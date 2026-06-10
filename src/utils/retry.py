"""Retry helpers."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar


logger = logging.getLogger(__name__)

T = TypeVar("T")


async def async_retry(
    operation: Callable[[], Awaitable[T]],
    retries: int = 3,
    delay_seconds: float = 1.0,
    backoff: float = 2.0,
    handled_exceptions: tuple[type[BaseException], ...] = (Exception,),
) -> T:
    """Retry an async operation with exponential backoff."""

    current_delay = delay_seconds
    last_error: BaseException | None = None

    for attempt in range(1, retries + 1):
        try:
            return await operation()
        except handled_exceptions as exc:
            last_error = exc
            if attempt == retries:
                break
            logger.warning(
                "Retryable operation failed on attempt %s/%s: %s",
                attempt,
                retries,
                exc,
            )
            await asyncio.sleep(current_delay)
            current_delay *= backoff

    assert last_error is not None
    raise last_error

