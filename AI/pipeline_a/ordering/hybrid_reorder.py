"""
하이브리드 한국어 → KSL 글로스 어순 변환기.

규칙 엔진(빠름, <10ms) → confidence 임계값 미달 시 LLM(정확, ~200ms) 순으로
처리하고, LLM 결과는 Redis에 24시간 캐시한다.

통과 기준: 어순 정확도 70%↑, hybrid p95 < 300ms
"""

from __future__ import annotations

import hashlib
import json
import time

from pipeline_a.ordering.rule_engine import korean_to_gloss_order
from pipeline_a.ordering.llm_reorder import call_llm

# confidence 임계값 — 이 미만이면 LLM 호출
_CONFIDENCE_THRESHOLD = 0.65

# Redis 캐시 TTL (초)
_CACHE_TTL = 86400  # 24시간


def _cache_key(korean_text: str) -> str:
    """한국어 텍스트의 Redis 캐시 키를 생성한다."""
    h = hashlib.sha256(korean_text.encode("utf-8")).hexdigest()[:16]
    return f"order:{h}"


async def reorder(
    korean_text: str,
    redis=None,
) -> dict:
    """
    한국어 텍스트를 KSL 글로스 어순으로 변환한다.

    Parameters
    ----------
    korean_text : str
        변환할 한국어 문장.
    redis : redis.asyncio.Redis | None
        None이면 캐시 없이 처리.

    Returns
    -------
    dict
        {
          "glosses":    list[str],       # 글로스 목록
          "method":     str,             # "rule" | "llm" | "cache"
          "confidence": float,           # 규칙 엔진 confidence
          "latency_ms": float,
        }
    """
    t0 = time.perf_counter()
    cache_key = _cache_key(korean_text)

    # ── Redis 캐시 확인 ──
    if redis is not None:
        try:
            cached = await redis.get(cache_key)
            if cached:
                data = json.loads(cached)
                latency_ms = (time.perf_counter() - t0) * 1000
                return {
                    "glosses":    data["glosses"],
                    "method":     "cache",
                    "confidence": data.get("confidence", 1.0),
                    "latency_ms": round(latency_ms, 1),
                }
        except Exception as e:
            print(f"  [hybrid] Redis 조회 실패: {e}")

    # ── 규칙 엔진 ──
    glosses, confidence = korean_to_gloss_order(korean_text)
    method = "rule"

    # ── confidence 낮으면 LLM 호출 ──
    if confidence < _CONFIDENCE_THRESHOLD:
        llm_glosses = await call_llm(korean_text)
        if llm_glosses:
            glosses = llm_glosses
            method = "llm"

    latency_ms = (time.perf_counter() - t0) * 1000

    # ── Redis 캐시 저장 ──
    if redis is not None and method in ("rule", "llm"):
        try:
            payload = json.dumps({"glosses": glosses, "confidence": confidence})
            await redis.setex(cache_key, _CACHE_TTL, payload)
        except Exception as e:
            print(f"  [hybrid] Redis 저장 실패: {e}")

    return {
        "glosses":    glosses,
        "method":     method,
        "confidence": round(confidence, 3),
        "latency_ms": round(latency_ms, 1),
    }
