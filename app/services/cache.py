import json
from typing import Any

from app.core.redis import get_redis

DEFAULT_TTL = 300


async def cache_get(key: str) -> Any | None:
    r = await get_redis()
    data = await r.get(key)
    if data is not None:
        return json.loads(data)
    return None


async def cache_set(key: str, value: Any, ttl: int = DEFAULT_TTL) -> None:
    r = await get_redis()
    await r.setex(key, ttl, json.dumps(value, default=str))


async def cache_delete(key: str) -> None:
    r = await get_redis()
    await r.delete(key)
