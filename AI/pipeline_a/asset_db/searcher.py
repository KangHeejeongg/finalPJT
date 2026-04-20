"""
수어 에셋 검색기.

Redis → PostgreSQL 순서의 fallback 체인으로 글로스를 검색한다.
자주 검색되는 단어는 Redis에 캐시되어 p95 < 30ms 목표를 달성한다.

캐시 키 형식:
    gloss:{gloss_token} → msgpack(KeypointSequence 직렬화)
    TTL: 3600초 (1시간)
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Optional

# msgpack이 없으면 json fallback
try:
    import msgpack
    _USE_MSGPACK = True
except ImportError:
    _USE_MSGPACK = False


CACHE_TTL = 3600  # 초


@dataclass
class GlossMatch:
    """글로스 검색 결과."""
    gloss: str
    clip_id: str
    frame_count: int
    frames_json: str      # JSONB 직렬화 문자열 (API 응답용)
    source: str


# ──────────────────────────────────────────────
# 단일 글로스 검색
# ──────────────────────────────────────────────

async def search_gloss(
    gloss: str,
    pool,
    redis=None,
) -> Optional[GlossMatch]:
    """
    글로스 1개의 키포인트 시퀀스를 반환한다.

    탐색 순서:
      1. Redis 캐시 확인 (hit → 즉시 반환)
      2. PostgreSQL 조회 (miss → DB에서 읽고 Redis 캐시 갱신)

    Parameters
    ----------
    gloss : str
        검색할 글로스 (예: "안녕하세요").
    pool : asyncpg.Pool
    redis : redis.asyncio.Redis | None
        None이면 캐시 없이 DB만 사용.
    """
    cache_key = f"gloss:{gloss}"

    # ── Redis 캐시 확인 ──
    if redis is not None:
        try:
            cached = await redis.get(cache_key)
            if cached:
                data = json.loads(cached)
                return GlossMatch(**data)
        except Exception as e:
            print(f"  [searcher] Redis 조회 실패 ({gloss}): {e}")

    # ── PostgreSQL 조회 ──
    t0 = time.perf_counter()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT sg.gloss, sg.canonical_clip_id AS clip_id,
                   ks.frame_count, ks.frames::text AS frames_json,
                   sc.source
            FROM sign_glosses sg
            JOIN sign_clips sc        ON sc.clip_id = sg.canonical_clip_id
            JOIN keypoint_sequences ks ON ks.clip_id = sg.canonical_clip_id
            WHERE sg.gloss = $1
               OR $1 = ANY(sg.aliases)
            LIMIT 1
            """,
            gloss,
        )

    elapsed_ms = (time.perf_counter() - t0) * 1000

    if row is None:
        return None

    match = GlossMatch(
        gloss=row["gloss"],
        clip_id=row["clip_id"],
        frame_count=row["frame_count"],
        frames_json=row["frames_json"],
        source=row["source"],
    )

    # ── Redis 캐시 갱신 ──
    if redis is not None:
        try:
            payload = json.dumps({
                "gloss":       match.gloss,
                "clip_id":     match.clip_id,
                "frame_count": match.frame_count,
                "frames_json": match.frames_json,
                "source":      match.source,
            })
            await redis.setex(cache_key, CACHE_TTL, payload)
        except Exception as e:
            print(f"  [searcher] Redis 캐시 저장 실패 ({gloss}): {e}")

    if elapsed_ms > 30:
        print(f"  [searcher] 느린 쿼리 경고 {gloss}: {elapsed_ms:.1f}ms")

    return match


# ──────────────────────────────────────────────
# 배치 검색 (글로스 시퀀스 → 키포인트 시퀀스)
# ──────────────────────────────────────────────

async def search_gloss_batch(
    glosses: list[str],
    pool,
    redis=None,
) -> list[Optional[GlossMatch]]:
    """
    글로스 목록을 병렬로 검색하여 순서 보존 결과를 반환한다.

    OOV(어휘 외) 글로스는 None으로 반환한다.
    → 상위 레이어에서 지화(finger-spelling) fallback 처리 필요.

    Parameters
    ----------
    glosses : list[str]
        수어 어순 변환 결과 글로스 목록.

    Returns
    -------
    list[Optional[GlossMatch]]
        glosses 와 동일 길이. 검색 실패 위치는 None.
    """
    import asyncio

    tasks = [search_gloss(g, pool, redis) for g in glosses]
    results = await asyncio.gather(*tasks, return_exceptions=False)

    # OOV 로깅
    oov = [g for g, r in zip(glosses, results) if r is None]
    if oov:
        print(f"  [searcher] OOV 글로스 {len(oov)}개: {oov[:5]}{'...' if len(oov)>5 else ''}")

    return list(results)
