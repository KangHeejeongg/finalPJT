"""
Pipeline-B FastAPI 서버 — SignToSpeech (농인→청인)

엔드포인트:
  WebSocket /ws/v1/sign-to-speech   — 키포인트 스트림 → 인식 결과 실시간
  POST      /api/v1/sign-to-speech  — 단일 발화 동기 처리
  GET       /api/v1/model/status    — 모델 상태 조회
  GET       /health

실행:
  uvicorn pipeline_b.api_server:app --host 0.0.0.0 --port 8002 --workers 1
"""

from __future__ import annotations

import json
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from shared.db import get_pg_pool, close_pg_pool, get_async_redis, close_async_redis
from shared.timing import step_banner
from shared.keypoint_schema import KeypointSequence, KeypointFrame, dict_to_frame
from pipeline_b.recognition.model_selector import (
    load_recognition_model,
    recognize_word,
    _loaded_method,
    _loaded_num_classes,
)
from pipeline_b.recognition.feature_extractor import FeatureConfig, extract_features
from pipeline_b.ws_receiver.keypoint_receiver import handle_session
from pipeline_b.gloss_to_korean.llm_gen import generate_korean
from pipeline_b.tts.tts_selector import synthesize
from shared.ws_protocol import encode_result


# ──────────────────────────────────────────────
# 전역 설정 (환경 변수 또는 기본값)
# ──────────────────────────────────────────────

import os
NUM_CLASSES = int(os.environ.get("NUM_CLASSES", "50"))   # 초기: 50단어


# ──────────────────────────────────────────────
# 애플리케이션 수명 주기
# ──────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    step_banner(0, "Pipeline-B 서버 초기화")
    await get_pg_pool()
    await get_async_redis()
    load_recognition_model(num_classes=NUM_CLASSES)
    print("  [server-b] 초기화 완료 — 요청 수신 준비")
    yield
    await close_pg_pool()
    await close_async_redis()
    print("  [server-b] 서버 종료")


app = FastAPI(
    title="손편지 Pipeline-B — SignToSpeech",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ──────────────────────────────────────────────
# 발화 완성 콜백 (WS 세션에서 호출)
# ──────────────────────────────────────────────

async def on_utterance_complete(
    session_id: str,
    frames: list[KeypointFrame],
    websocket: WebSocket,
) -> None:
    """
    발화가 완성되면 인식 → 글로스→한국어 → TTS → 결과 전송까지 처리한다.
    """
    t0 = time.perf_counter()
    redis = await get_async_redis()

    # 1. 모델 로드
    method, model, device = load_recognition_model(num_classes=NUM_CLASSES)

    # 2. 피처 추출
    seq = KeypointSequence(clip_id="live", gloss="", frames=frames)
    features = extract_features(seq, FeatureConfig(target_len=60, augment=False))

    import torch
    feat_tensor = torch.from_numpy(features)

    # 3. 수어 인식
    pred_id, confidence = recognize_word(method, model, device, feat_tensor)

    # 정수 ID → 글로스 문자열 (글로스 매핑 없으면 ID 그대로 사용)
    # 실제 배포 시 gloss_to_id 역매핑 파일 로드 필요
    gloss = pred_id

    print(f"  [server-b] 인식: {gloss} (conf={confidence:.3f})")

    # 4. 글로스 → 한국어 문장 생성
    gen_result = await generate_korean([gloss])
    korean_text = gen_result["korean_text"]

    # 5. TTS
    tts_result = await synthesize(korean_text)

    # 6. 클라이언트에 결과 전송
    total_latency_ms = (time.perf_counter() - t0) * 1000
    result_bytes = encode_result(
        session_id=session_id,
        gloss=gloss,
        confidence=confidence,
        korean_text=korean_text,
        latency_ms=total_latency_ms,
        tts_url=tts_result.get("audio_url"),
    )
    await websocket.send_bytes(result_bytes)

    # TTS 오디오 (base64)가 있으면 추가 전송
    if tts_result.get("audio_b64"):
        await websocket.send_text(json.dumps({
            "type":      "tts_audio",
            "audio_b64": tts_result["audio_b64"],
            "text":      korean_text,
        }))

    print(f"  [server-b] 전체 레이턴시: {total_latency_ms:.0f}ms")


# ──────────────────────────────────────────────
# 엔드포인트
# ──────────────────────────────────────────────

@app.websocket("/ws/v1/sign-to-speech")
async def sign_to_speech_ws(ws: WebSocket):
    """키포인트 스트림 수신 → 실시간 수어 인식 결과 전송."""
    await ws.accept()
    session_id = str(uuid.uuid4())[:8]
    redis = await get_async_redis()

    print(f"  [server-b] 클라이언트 연결: {ws.client} → 세션 {session_id}")

    # on_utterance_complete에 websocket을 바인딩한 partial
    async def on_utterance(sid: str, frames: list[KeypointFrame]):
        await on_utterance_complete(sid, frames, ws)

    await handle_session(ws, session_id, on_utterance=on_utterance, redis=redis)


class FramesInput(BaseModel):
    """동기 API 요청 스키마 — 단일 발화의 키포인트 프레임 목록."""
    frames: list[dict]   # frame_to_dict() 포맷


class SignToSpeechResponse(BaseModel):
    gloss:        str
    confidence:   float
    korean_text:  str
    tts_method:   str
    audio_b64:    str | None
    latency_ms:   float


@app.post("/api/v1/sign-to-speech", response_model=SignToSpeechResponse)
async def sign_to_speech_sync(body: FramesInput):
    """단일 발화(동기)를 처리하여 인식 결과를 반환한다."""
    t0 = time.perf_counter()

    # 프레임 역직렬화
    frames = [dict_to_frame(f) for f in body.frames]
    seq    = KeypointSequence(clip_id="api", gloss="", frames=frames)

    # 피처 추출 → 인식
    features = extract_features(seq, FeatureConfig())
    import torch
    feat_tensor = torch.from_numpy(features)

    method, model, device = load_recognition_model(num_classes=NUM_CLASSES)
    pred_id, confidence = recognize_word(method, model, device, feat_tensor)
    gloss = pred_id

    # 글로스 → 한국어
    gen = await generate_korean([gloss])
    korean_text = gen["korean_text"]

    # TTS
    tts = await synthesize(korean_text)

    return SignToSpeechResponse(
        gloss=gloss,
        confidence=confidence,
        korean_text=korean_text,
        tts_method=tts["method"],
        audio_b64=tts.get("audio_b64"),
        latency_ms=round((time.perf_counter() - t0) * 1000, 1),
    )


@app.get("/api/v1/model/status")
async def model_status():
    """로드된 수어 인식 모델 상태를 반환한다."""
    from shared.device import get_device_config
    cfg = get_device_config()
    return {
        "model_type":   _loaded_method or "not_loaded",
        "vocab_size":   _loaded_num_classes,
        "device":       cfg.device,
        "vram_gb":      cfg.vram_gb,
    }


@app.get("/health")
async def health():
    return {"status": "ok", "model": _loaded_method or "not_loaded"}
