"""
Sign Language API Server

모든 모델을 서버 시작 시 1회 로드 → 이후 요청은 추론만 실행.

실행:
    cd poc
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

API 문서:
    http://localhost:8000/docs
"""
import time
from contextlib import asynccontextmanager
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi import FastAPI
from app.state import state


@asynccontextmanager
async def lifespan(app: FastAPI):
    total_t0 = time.perf_counter()
    print("\n" + "=" * 50)
    print("[startup] 모델 로딩 시작...")
    print("=" * 50)

    # 1. 글로스 RAG 인덱스 + SentenceTransformer
    t0 = time.perf_counter()
    from data_utils.gloss_retriever import GlossRetriever
    state.retriever = GlossRetriever()
    print(f"  [RAG 인덱스] {time.perf_counter() - t0:.2f}s")

    # 2. word_db (영상 클립 경로)
    t0 = time.perf_counter()
    from speech_to_sign.gloss_to_video import load_word_db
    state.word_db = load_word_db()
    print(f"  [word_db] {time.perf_counter() - t0:.2f}s  ({len(state.word_db)}개 글로스)")

    # 3. T5 번역 모델 (TRANSLATION_BACKEND == "t5" 일 때)
    t0 = time.perf_counter()
    try:
        from config import TRANSLATION_BACKEND
        if TRANSLATION_BACKEND == "t5":
            from seq2seq.infer import _get_translator
            state.translator = _get_translator()
            print(f"  [T5 모델] {time.perf_counter() - t0:.2f}s")
        else:
            print(f"  [T5 모델] 스킵 (TRANSLATION_BACKEND={TRANSLATION_BACKEND!r})")
    except Exception as e:
        print(f"  [T5 모델] 로드 실패 → ollama fallback ({e})")

    total = time.perf_counter() - total_t0
    print(f"{'='*50}")
    print(f"[startup] 완료 — 총 {total:.2f}s")
    print(f"[startup] API 문서: http://localhost:8000/docs")
    print(f"{'='*50}\n")

    yield

    print("[shutdown] 서버 종료")


app = FastAPI(
    title="Sign Language API",
    description="농인 ↔ 청인 양방향 수어 번역 API",
    version="0.1.0",
    lifespan=lifespan,
)

from app.routers import speech_to_sign, sign_to_speech

app.include_router(
    speech_to_sign.router,
    prefix="/speech-to-sign",
    tags=["Speech-to-Sign (청인→농인)"],
)
app.include_router(
    sign_to_speech.router,
    prefix="/sign-to-speech",
    tags=["Sign-to-Speech (농인→청인)"],
)


@app.get("/health", tags=["상태"])
def health():
    return {
        "status": "ok",
        "models": {
            "retriever":  state.retriever  is not None,
            "translator": state.translator is not None,
            "word_db":    len(state.word_db) if state.word_db else 0,
            "stt":        state.stt_model  is not None,
        },
    }


@app.get("/", tags=["상태"])
def root():
    return {"message": "Sign Language API", "docs": "/docs"}
