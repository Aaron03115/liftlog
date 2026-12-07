"""Optional Redis cache. Every failure is treated as a cache miss, so the app keeps working
without Redis; it is only slower."""

import json
import logging
from typing import Any

import redis
from flask import Flask, current_app

log = logging.getLogger(__name__)
EXTENSION = "liftlog_cache"


def init_app(app: Flask) -> None:
    """Connect to REDIS_URL if it is set; otherwise caching is disabled."""
    url = app.config.get("REDIS_URL")
    app.extensions[EXTENSION] = (
        redis.Redis.from_url(url, socket_connect_timeout=1, socket_timeout=1, decode_responses=True)
        if url
        else None
    )


def _client() -> redis.Redis | None:
    return current_app.extensions.get(EXTENSION)


def get_json(key: str) -> Any | None:
    """The cached value for `key`, or None if it is missing or Redis is unavailable."""
    client = _client()
    if client is None:
        return None
    try:
        raw = client.get(key)
    except redis.RedisError as exc:
        log.warning("Cache read failed for %s: %s", key, type(exc).__name__)
        return None
    return None if raw is None else json.loads(raw)


def set_json(key: str, value: Any, ttl_seconds: int) -> None:
    """Store `value` as JSON for `ttl_seconds`. Failures are logged and ignored."""
    client = _client()
    if client is None:
        return
    try:
        client.set(key, json.dumps(value), ex=ttl_seconds)
    except redis.RedisError as exc:
        log.warning("Cache write failed for %s: %s", key, type(exc).__name__)


def delete(*keys: str) -> None:
    """Remove keys. Failures are logged and ignored; entries also expire on their own."""
    client = _client()
    if client is None or not keys:
        return
    try:
        client.delete(*keys)
    except redis.RedisError as exc:
        log.warning("Cache delete failed: %s", type(exc).__name__)


def status() -> str:
    """'ok', 'unavailable' or 'disabled', for the health check."""
    client = _client()
    if client is None:
        return "disabled"
    try:
        client.ping()
    except redis.RedisError:
        return "unavailable"
    return "ok"
