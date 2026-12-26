import logging
from time import time

from fastapi import HTTPException, Request
from redis.exceptions import RedisError

from app.cache.redis_client import redis_client

logger = logging.getLogger(__name__)
ATTEMPT_LIMIT = 5
WINDOW_SECONDS = 60


def limit_auth_attempts(request: Request):
    """Reserve a slot before authentication and release it on success."""
    now = int(time())
    window, elapsed = divmod(now, WINDOW_SECONDS)
    client = request.client.host if request.client else "unknown"
    key = f"auth_attempts:{request.url.path}:{client}:{window}"

    try:
        with redis_client.pipeline() as transaction:
            transaction.incr(key)
            transaction.expire(key, WINDOW_SECONDS * 2, nx=True)
            attempts, _ = transaction.execute()
    except RedisError as error:
        logger.warning("Could not check authentication rate limit", exc_info=True)
        raise HTTPException(status_code=503, detail="Authentication temporarily unavailable") from error

    if attempts > ATTEMPT_LIMIT:
        raise HTTPException(
            status_code=429,
            detail="Too many attempts. Try again shortly.",
            headers={"Retry-After": str(WINDOW_SECONDS - elapsed)},
        )

    yield

    try:
        with redis_client.pipeline() as transaction:
            transaction.decr(key)
            transaction.expire(key, WINDOW_SECONDS * 2, nx=True)
            transaction.execute()
    except RedisError:
        logger.warning("Could not release authentication rate limit slot", exc_info=True)
