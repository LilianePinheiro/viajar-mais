"""Redis: evita repetir consultas idênticas e impede execuções simultâneas. Sem Redis, o sistema segue sem cache."""
import json
import logging
from contextlib import contextmanager
from functools import lru_cache

import redis

from ..config import get_settings

log = logging.getLogger("viajar.cache")


@lru_cache
def client() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url, decode_responses=True, socket_timeout=3,
                                socket_connect_timeout=3)


def get(key: str):
    try:
        v = client().get(key)
        return json.loads(v) if v else None
    except redis.RedisError as e:
        log.warning("cache indisponível: %s", type(e).__name__)
        return None


def put(key: str, value, ttl: int) -> None:
    try:
        client().set(key, json.dumps(value), ex=ttl)
    except redis.RedisError as e:
        log.warning("cache indisponível: %s", type(e).__name__)


def ping() -> bool:
    try:
        return bool(client().ping())
    except redis.RedisError:
        return False


@contextmanager
def lock(name: str, ttl: int):
    """Entrega True se obteve a trava. Se o Redis cair, entrega False: melhor pular que duplicar gastos."""
    lk = client().lock(f"lock:{name}", timeout=ttl, blocking=False)
    try:
        got = lk.acquire()
    except redis.RedisError:
        got = False
    try:
        yield got
    finally:
        if got:
            try:
                lk.release()
            except redis.RedisError:
                pass


def hit_limit(key: str, limit: int, window: int) -> bool:
    """True quando a chave passou do limite na janela (usado no login)."""
    try:
        n = client().incr(key)
        if n == 1:
            client().expire(key, window)
        return n > limit
    except redis.RedisError:
        return False
