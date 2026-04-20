"""
Pipeline-A FastAPI 서버 — SpeechToSign (청인→농인)

엔드포인트:
  WebSocket /ws/v1/stt                — 오디오 스트림 → 실시간 전사
  POST      /api/v1/speech-to-sign    — {text} → 키포인트 시퀀스
  POST      /api/v1/text-to-gloss     — {text} → 글로스 목록
  GET       /api/v1/gloss/{gloss}     — 단일 글로스 키포인트 조회
  GET       /health

실행:
  uvicorn pipeline_a.api_server:app --host 0.0.0.0 --port 8001 --workers 1
"""

from __future__ import annotations

import json
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from shared.db import get_pg_pool, close_pg_pool, get_async_redis, close_async_redis
from shared.timing import step_banner
from pipeline_a.stt.whisper_streaming import load_whisper_model, stream_transcribe
from pipeline_a.ordering.hybrid_reorder import reorder
from pipeline_a.asset_db.searcher import search_gloss, search_gloss_batch


# ──────────────────────────────────────────────
# 애플리케이션 수명 주기
# ──────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """서버 시작/종료 시 리소스를 초기화/정리한다."""
    step_banner(0, "Pipeline-A 서버 초기화")

    # DB 연결 풀 초기화
    await get_pg_pool()
    await get_async_redis()

    # Whisper 모델 예열 로딩
    load_whisper_model()

    print("  [server-a] 초기화 완료 — 요청 수신 준비")
    yield

    # 종료 시 정리
    await close_pg_pool()
    await close_async_redis()
    print("  [server-a] 서버 종료")


# ──────────────────────────────────────────────
# FastAPI 앱
# ──────────────────────────────────────────────

app = FastAPI(
    title="손편지 Pipeline-A — SpeechToSign",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # 실서비스 시 도메인 제한 필요
    allow_methods=["*"],
    allow_headers=["*"],
)


# ──────────────────────────────────────────────
# 요청/응답 스키마
# ──────────────────────────────────────────────

class TextInput(BaseModel):
    text: str


class GlossResponse(BaseModel):
    glosses: list[str]
    method: str         # "rule" | "llm" | "cache"
    confidence: float
    latency_ms: float


class SpeechToSignResponse(BaseModel):
    glosses:          list[str]
    keypoint_clips:   list[dict]   # GlossMatch 직렬화 목록
    oov_glosses:      list[str]    # 에셋 DB에 없는 글로스
    total_latency_ms: float


# ──────────────────────────────────────────────
# 엔드포인트
# ──────────────────────────────────────────────

@app.websocket("/ws/v1/stt")
async def stt_ws(ws: WebSocket):
    """오디오 스트림 수신 → 실시간 Whisper 전사."""
    await ws.accept()
    print(f"  [server-a] STT 클라이언트 연결: {ws.client}")
    await stream_transcribe(ws)


@app.post("/api/v1/text-to-gloss", response_model=GlossResponse)
async def text_to_gloss(body: TextInput):
    """
    한국어 텍스트를 KSL 글로스 어순으로 변환한다.
    어순 변환만 수행하며, 에셋 DB 검색은 포함하지 않는다.
    """
    redis = await get_async_redis()
    result = await reorder(body.text, redis=redis)
    return GlossResponse(**result)


@app.post("/api/v1/speech-to-sign", response_model=SpeechToSignResponse)
async def speech_to_sign(body: TextInput):
    """
    한국어 텍스트 → 수어 키포인트 시퀀스 반환.

    1. 어순 변환 (hybrid_reorder)
    2. 에셋 DB 검색 (searcher.search_gloss_batch)
    3. 결과 조합
    """
    t0 = time.perf_counter()

    pool  = await get_pg_pool()
    redis = await get_async_redis()

    # 어순 변환
    order_result = await reorder(body.text, redis=redis)
    glosses = order_result["glosses"]

    # 에셋 DB 배치 검색
    matches = await search_gloss_batch(glosses, pool=pool, redis=redis)

    # 결과 직렬화
    clips = []
    oov   = []
    for gloss, match in zip(glosses, matches):
        if match is None:
            oov.append(gloss)
        else:
            clips.append({
                "gloss":       match.gloss,
                "clip_id":     match.clip_id,
                "frame_count": match.frame_count,
                "frames":      json.loads(match.frames_json),
            })

    total_ms = (time.perf_counter() - t0) * 1000
    return SpeechToSignResponse(
        glosses=glosses,
        keypoint_clips=clips,
        oov_glosses=oov,
        total_latency_ms=round(total_ms, 1),
    )


@app.get("/api/v1/gloss/{gloss}")
async def get_gloss(gloss: str):
    """단일 글로스의 키포인트 시퀀스를 반환한다."""
    pool  = await get_pg_pool()
    redis = await get_async_redis()

    match = await search_gloss(gloss, pool=pool, redis=redis)
    if match is None:
        raise HTTPException(status_code=404, detail=f"글로스 '{gloss}' 없음")

    return {
        "gloss":       match.gloss,
        "clip_id":     match.clip_id,
        "frame_count": match.frame_count,
        "frames":      json.loads(match.frames_json),
    }


@app.get("/health")
async def health():
    """서버 상태 확인."""
    from pipeline_a.stt.whisper_streaming import _whisper_model_name
    return {
        "status":       "ok",
        "whisper_model": _whisper_model_name or "not_loaded",
    }
