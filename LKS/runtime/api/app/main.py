"""
Sign Language API Server

모든 모델을 서버 시작 시 1회 로드 → 이후 요청은 추론만 실행.

실행:
    cd LKS
    uvicorn runtime.api.main:app --host 0.0.0.0 --port 8000 --reload

API 문서:
    http://localhost:8000/docs
"""
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from runtime.api.app.state import state

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    total_t0 = time.perf_counter()
    from core.config import TRAIN_CSV, TRANSLATION_BACKEND, VAL_CSV
    from runtime.sign_to_speech.infer import get_runtime_device_info

    print("\n" + "=" * 50)
    print("[startup] 모델 로딩 시작...")
    print("=" * 50)

    state.device_info = get_runtime_device_info()
    print(
        "  [device] "
        f"{state.device_info['device']}"
        + (
            f" | {state.device_info['gpu_name']} | VRAM {state.device_info['vram_gb']:.1f}GB"
            if state.device_info["gpu_name"]
            else ""
        )
    )

    # 1. 글로스 RAG 인덱스 + SentenceTransformer
    t0 = time.perf_counter()
    if TRANSLATION_BACKEND in {"ollama", "openai"}:
        from core.data_utils.gloss_retriever import GlossRetriever
        state.retriever = GlossRetriever()
        print(f"  [RAG 인덱스] {time.perf_counter() - t0:.2f}s")
    else:
        state.retriever = None
        print(f"  [RAG 인덱스] 스킵 (TRANSLATION_BACKEND={TRANSLATION_BACKEND!r})")

    # 2. word_db (영상 클립 경로)
    t0 = time.perf_counter()
    from runtime.speech_to_sign.gloss_to_video import load_word_db
    state.word_db = load_word_db()
    print(f"  [word_db] {time.perf_counter() - t0:.2f}s  ({len(state.word_db)}개 글로스)")

    # 3. T5 번역 모델 (TRANSLATION_BACKEND == "t5" 일 때)
    t0 = time.perf_counter()
    try:
        if TRANSLATION_BACKEND == "t5":
            from core.seq2seq.infer import _get_translator
            state.translator = _get_translator()
            print(f"  [T5 모델] {time.perf_counter() - t0:.2f}s")
        else:
            print(f"  [T5 모델] 스킵 (TRANSLATION_BACKEND={TRANSLATION_BACKEND!r})")
    except Exception as e:
        print(f"  [T5 모델] 로드 실패 → ollama fallback ({e})")

    # 4. 정답 레이블 인덱스 (CSV → {video_stem: gloss})
    t0 = time.perf_counter()
    try:
        import csv
        label_index: dict = {}
        for csv_path in [TRAIN_CSV, VAL_CSV]:
            if not csv_path.exists():
                continue
            with open(csv_path, encoding="euc-kr", errors="replace") as f:
                for row in csv.DictReader(f):
                    stem = Path(row["Filename"]).stem   # .mp4 제거
                    label_index[stem] = row["Kor"]
        state.label_index = label_index
        print(f"  [레이블 인덱스] {time.perf_counter() - t0:.2f}s  ({len(label_index)}개)")
    except Exception as e:
        print(f"  [레이블 인덱스] 로드 실패 ({e})")

    # 5. SignLSTM CTC 모델 (converter 연동 추론용)
    t0 = time.perf_counter()
    try:
        from runtime.sign_to_speech.infer import load_model as load_ctc_model
        state.ctc_model, state.ctc_vocab = load_ctc_model()
        state.ctc_model.eval()
        print(f"  [CTC 모델] {time.perf_counter() - t0:.2f}s  "
              f"(vocab={len(state.ctc_vocab.tokens)})")
    except Exception as e:
        print(f"  [CTC 모델] 로드 실패 → 추론 불가 ({e})")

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

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

from runtime.api.app.routers import inference, sign_to_speech, speech_to_sign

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
app.include_router(
    inference.router,
    prefix="/inference",
    tags=["Inference (converter 연동)"],
)


@app.get("/health", tags=["상태"])
def health():
    return {
        "status": "ok",
        "device": state.device_info,
        "models": {
            "retriever":  state.retriever  is not None,
            "translator": state.translator is not None,
            "word_db":    len(state.word_db) if state.word_db else 0,
            "stt":        state.stt_model  is not None,
            "ctc_model":  state.ctc_model  is not None,
        },
    }


@app.get("/demo", tags=["상태"], include_in_schema=False)
def demo():
    return FileResponse(STATIC_DIR / "demo.html")


@app.get("/", tags=["상태"])
def root():
    return {"message": "Sign Language API", "docs": "/docs", "demo": "/demo"}
