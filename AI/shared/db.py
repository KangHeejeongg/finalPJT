"""
PostgreSQL (asyncpg) 및 Redis 연결 팩토리.

모든 모듈이 DB 연결을 직접 만들지 않고 이 모듈의 함수를 통해
공유 커넥션 풀을 사용한다.

환경 변수:
  DATABASE_URL  PostgreSQL DSN (예: postgresql://user:pw@localhost/sonpyeonji)
  REDIS_URL     Redis URL      (예: redis://localhost:6379/0)
"""

from __future__ import annotations

import os
from typing import Optional

# 모듈 레벨 싱글턴
_pg_pool = None
_redis_client = None


# ──────────────────────────────────────────────
# PostgreSQL
# ──────────────────────────────────────────────

async def get_pg_pool():
    """
    asyncpg 커넥션 풀을 반환한다.
    최초 호출 시 풀을 생성하고 이후 재사용한다.
    """
    global _pg_pool
    if _pg_pool is not None:
        return _pg_pool

    try:
        import asyncpg
    except ImportError:
        raise RuntimeError("asyncpg가 설치되지 않았습니다: pip install asyncpg")

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError("환경 변수 DATABASE_URL이 설정되지 않았습니다.")

    print(f"  [db] PostgreSQL 커넥션 풀 생성 중... ({dsn.split('@')[-1]})")
    _pg_pool = await asyncpg.create_pool(
        dsn=dsn,
        min_size=2,
        max_size=10,
        command_timeout=30,
    )
    print("  [db] PostgreSQL 풀 생성 완료")
    return _pg_pool


async def close_pg_pool() -> None:
    """FastAPI 종료 시 풀을 닫는다."""
    global _pg_pool
    if _pg_pool is not None:
        await _pg_pool.close()
        _pg_pool = None
        print("  [db] PostgreSQL 풀 종료")


# ──────────────────────────────────────────────
# Redis
# ──────────────────────────────────────────────

def get_redis():
    """
    redis-py 클라이언트를 반환한다.
    최초 호출 시 생성하고 이후 재사용한다.

    동기/비동기 혼용 환경을 위해 일반 클라이언트를 반환한다.
    순수 비동기 환경이면 get_async_redis()를 사용할 것.
    """
    global _redis_client
    if _redis_client is not None:
        return _redis_client

    try:
        import redis
    except ImportError:
        raise RuntimeError("redis가 설치되지 않았습니다: pip install redis")

    url = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    print(f"  [db] Redis 연결: {url}")
    _redis_client = redis.from_url(url, decode_responses=False)
    return _redis_client


_async_redis_client = None


async def get_async_redis():
    """비동기 redis-py 클라이언트를 반환한다."""
    global _async_redis_client
    if _async_redis_client is not None:
        return _async_redis_client

    try:
        import redis.asyncio as aioredis
    except ImportError:
        raise RuntimeError("redis[asyncio]가 설치되지 않았습니다: pip install 'redis[asyncio]'")

    url = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    print(f"  [db] Redis(async) 연결: {url}")
    _async_redis_client = aioredis.from_url(url, decode_responses=False)
    return _async_redis_client


async def close_async_redis() -> None:
    """FastAPI 종료 시 비동기 Redis 클라이언트를 닫는다."""
    global _async_redis_client
    if _async_redis_client is not None:
        await _async_redis_client.close()
        _async_redis_client = None
        print("  [db] Redis(async) 종료")
