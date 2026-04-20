"""
FastAPI WebSocket 기반 Whisper 스트리밍 STT.

클라이언트로부터 PCM 오디오 청크를 수신하여
Whisper로 실시간 전사한다.

통과 기준: 정확도 95%↑, 레이턴시 800ms↓

WebSocket 메시지 포맷:
  클라이언트→서버: raw PCM bytes (16kHz, mono, float32)
  서버→클라이언트:
    {"type": "partial", "text": "...", "ts_ms": int}
    {"type": "final",   "text": "...", "latency_ms": float, "glosses": [...]}
"""

from __future__ import annotations

import io
import time
from typing import Optional

import numpy as np

from shared.device import get_device_config, select_model_size
from shared.timing import step_banner

# ──────────────────────────────────────────────
# Whisper 모델 (Lazy 로딩)
# ──────────────────────────────────────────────

_whisper_model = None
_whisper_model_name: str = ""

# VRAM → 모델 크기 매핑 (한국어 STT 최적화)
_WHISPER_SIZE_MAP = {
    10.0: "large-v3",    # GPU VRAM ≥ 10GB
    6.0:  "medium",      # GPU VRAM ≥ 6GB
    3.0:  "small",       # GPU VRAM ≥ 3GB
}


def load_whisper_model():
    """
    VRAM 크기에 맞는 Whisper 모델을 로드한다.
    결과는 모듈 레벨에 캐시된다 (재호출 시 재로드 없음).
    """
    global _whisper_model, _whisper_model_name
    if _whisper_model is not None:
        return _whisper_model, _whisper_model_name

    try:
        import whisper
    except ImportError:
        raise RuntimeError("openai-whisper 미설치: pip install openai-whisper")

    cfg = get_device_config()
    model_name = select_model_size(cfg.vram_gb, _WHISPER_SIZE_MAP, default="base")

    print(f"  [stt] Whisper 모델 로딩: {model_name} (device={cfg.device})")
    t0 = time.perf_counter()

    try:
        _whisper_model = whisper.load_model(model_name, device=cfg.device)
    except Exception as e:
        print(f"  [stt] {model_name} 로딩 실패 ({e}), base 모델로 재시도")
        _whisper_model = whisper.load_model("base", device="cpu")
        model_name = "base"

    elapsed = time.perf_counter() - t0
    _whisper_model_name = model_name
    print(f"  [stt] Whisper {model_name} 로딩 완료 ({elapsed:.1f}s)")
    return _whisper_model, _whisper_model_name


# ──────────────────────────────────────────────
# 침묵 감지 (VAD)
# ──────────────────────────────────────────────

_SILENCE_THRESHOLD_DB = -40.0   # dB 이하면 침묵으로 판단
_SILENCE_MIN_FRAMES   = 10      # 연속 침묵 프레임 수 (10 × 청크 길이)


def detect_silence(audio_chunk: np.ndarray, threshold_db: float = _SILENCE_THRESHOLD_DB) -> bool:
    """
    오디오 청크가 침묵인지 판단한다.

    Parameters
    ----------
    audio_chunk : np.ndarray  float32, shape (N,)
    threshold_db : float      에너지 임계값 (dB)
    """
    if len(audio_chunk) == 0:
        return True
    rms = np.sqrt(np.mean(audio_chunk ** 2))
    if rms < 1e-10:
        return True
    db = 20 * np.log10(rms)
    return db < threshold_db


# ──────────────────────────────────────────────
# 단일 오디오 전사
# ──────────────────────────────────────────────

def transcribe_audio(audio: np.ndarray) -> dict:
    """
    numpy 오디오 배열을 Whisper로 전사한다.

    Parameters
    ----------
    audio : np.ndarray  float32, shape (N,), 16kHz mono

    Returns
    -------
    dict
        {"text": str, "language": str, "segments": [...]}
    """
    model, name = load_whisper_model()
    t0 = time.perf_counter()

    result = model.transcribe(
        audio,
        language="ko",          # 한국어 강제 지정
        task="transcribe",
        fp16=get_device_config().use_fp16,
        verbose=False,
    )

    elapsed_ms = (time.perf_counter() - t0) * 1000
    print(f"  [stt] 전사 완료: '{result['text'][:30]}...' ({elapsed_ms:.0f}ms, {name})")
    return result


# ──────────────────────────────────────────────
# FastAPI WebSocket 핸들러
# ──────────────────────────────────────────────

async def stream_transcribe(websocket) -> None:
    """
    WebSocket 연결을 통해 오디오 청크를 수신하고
    실시간으로 전사 결과를 반환한다.

    프로토콜:
      - 클라이언트는 2초 단위 PCM float32 청크를 전송
      - 침묵 감지 시 버퍼 flush + 전사
      - 연결 종료 시 잔여 버퍼 전사
    """
    import json

    CHUNK_DURATION_S = 2.0       # 청크 길이 (초)
    SAMPLE_RATE      = 16000
    CHUNK_SAMPLES    = int(CHUNK_DURATION_S * SAMPLE_RATE)

    audio_buffer = np.array([], dtype=np.float32)
    silence_count = 0
    utterance_start_ms = int(time.time() * 1000)

    try:
        async for message in websocket.iter_bytes():
            # PCM float32 bytes → numpy
            chunk = np.frombuffer(message, dtype=np.float32)
            audio_buffer = np.concatenate([audio_buffer, chunk])

            # 침묵 감지
            if detect_silence(chunk):
                silence_count += 1
            else:
                silence_count = 0

            # 버퍼가 충분히 쌓였거나 침묵이 지속되면 전사
            should_transcribe = (
                len(audio_buffer) >= CHUNK_SAMPLES * 3 or   # 6초 이상 누적
                (silence_count >= _SILENCE_MIN_FRAMES and len(audio_buffer) > CHUNK_SAMPLES)
            )

            if should_transcribe:
                t0 = time.perf_counter()
                result = transcribe_audio(audio_buffer)
                latency_ms = (time.perf_counter() - t0) * 1000

                text = result["text"].strip()
                if text:
                    await websocket.send_text(json.dumps({
                        "type":       "final",
                        "text":       text,
                        "latency_ms": round(latency_ms, 1),
                        "ts_ms":      int(time.time() * 1000),
                    }, ensure_ascii=False))

                # 버퍼 초기화
                audio_buffer = np.array([], dtype=np.float32)
                silence_count = 0

    except Exception as e:
        print(f"  [stt] WebSocket 오류: {e}")

    finally:
        # 연결 종료 시 잔여 버퍼 처리
        if len(audio_buffer) > CHUNK_SAMPLES // 2:
            try:
                import json as _json
                result = transcribe_audio(audio_buffer)
                text = result["text"].strip()
                if text:
                    await websocket.send_text(_json.dumps({
                        "type": "final",
                        "text": text,
                        "latency_ms": 0,
                        "ts_ms": int(time.time() * 1000),
                    }, ensure_ascii=False))
            except Exception:
                pass


# ──────────────────────────────────────────────
# FastAPI 앱 팩토리
# ──────────────────────────────────────────────

def create_stt_app():
    """STT 전용 FastAPI 앱을 생성하여 반환 (pipeline_a/api_server.py에 마운트)."""
    from fastapi import FastAPI, WebSocket

    app = FastAPI(title="손편지 STT")

    @app.on_event("startup")
    async def on_startup():
        step_banner(1, "Whisper 모델 예열 로딩")
        load_whisper_model()

    @app.websocket("/ws/stt")
    async def stt_endpoint(ws: WebSocket):
        await ws.accept()
        print(f"  [stt] 클라이언트 연결: {ws.client}")
        await stream_transcribe(ws)

    return app
