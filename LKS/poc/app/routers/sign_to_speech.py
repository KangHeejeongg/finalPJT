"""
Sign-to-Speech 라우터

POST /sign-to-speech/gloss  — 글로스 시퀀스 → 한국어 → TTS
POST /sign-to-speech/video  — 수어 영상 → CTC → 글로스 → 한국어 → TTS
"""
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile, File

import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from app.schemas import GlossRequest, SignToSpeechResponse
from app.state  import state
from app.timer  import PipelineTimer

router = APIRouter()

OUTPUT_AUDIO = Path(__file__).parent.parent.parent / "output_speech.mp3"


@router.post("/gloss", response_model=SignToSpeechResponse)
def gloss_to_speech(req: GlossRequest):
    """글로스 시퀀스 → 한국어 → TTS"""
    timer = PipelineTimer("Sign-to-Speech / gloss")

    from sign_to_speech.gloss_to_korean import gloss_to_korean
    from sign_to_speech.tts             import speak

    with timer.step("글로스→한국어"):
        korean = gloss_to_korean(req.gloss)

    if not korean:
        raise HTTPException(status_code=422, detail="한국어 변환 결과 없음")

    print(f"    → {korean}")

    with timer.step("TTS"):
        audio_path = speak(korean, output_path=OUTPUT_AUDIO, play=False)

    timings = timer.finish()

    return SignToSpeechResponse(
        gloss=req.gloss,
        korean=korean,
        audio_path=str(audio_path) if audio_path else None,
        timings=timings,
    )


@router.post("/video", response_model=SignToSpeechResponse)
def video_to_speech(file: UploadFile = File(...)):
    """수어 영상 → CTC 모델 → 글로스 → 한국어 → TTS (학습된 모델 필요)"""
    timer = PipelineTimer("Sign-to-Speech / video")

    suffix = Path(file.filename).suffix if file.filename else ".mp4"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = Path(tmp.name)

    try:
        from sign_to_speech.gloss_to_korean import gloss_to_korean
        from sign_to_speech.tts             import speak

        with timer.step("CTC 추론"):
            from sign_to_speech.infer import infer
            result = infer(video_path=tmp_path, do_tts=False)
            gloss_str = result.get("gloss", "")

        if not gloss_str:
            raise HTTPException(status_code=422, detail="CTC 추론 결과 없음 (모델 학습 필요)")

        print(f"    → {gloss_str}")

        with timer.step("글로스→한국어"):
            korean = gloss_to_korean(gloss_str)

        print(f"    → {korean}")

        with timer.step("TTS"):
            audio_path = speak(korean, output_path=OUTPUT_AUDIO, play=False)

        timings = timer.finish()

        return SignToSpeechResponse(
            gloss=gloss_str,
            korean=korean,
            audio_path=str(audio_path) if audio_path else None,
            timings=timings,
        )
    finally:
        tmp_path.unlink(missing_ok=True)
