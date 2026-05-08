from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi import File, UploadFile
from fastapi import HTTPException

from app.api.deps import get_container
from app.api.schemas import (
    GlossesToSpeechRequest,
    HealthResponse,
    RecommendRequest,
    RecommendResponse,
    SignToSpeechApiResponse,
    SignToSpeechAudioPayload,
    SignToSpeechRequest,
    SpeechToSignKeypointResponse,
    TextRequest,
)
from app.container import RuntimeContainer
from app.services.sign_to_speech import SignToSpeechService
from app.services.speech_to_sign import SpeechToSignService

router = APIRouter(tags=["translation"])


@router.get("/health", response_model=HealthResponse)
def health(container: RuntimeContainer = Depends(get_container)) -> HealthResponse:
    return HealthResponse(
        status="ok",
        profile=container.settings.profile.name,
        translation_backend=container.settings.translation_backend,
        device=container.device_info,
        models=container.model_status(),
        artifact_root=str(container.settings.static_dir),
    )


@router.post("/sign-to-speech", response_model=SignToSpeechApiResponse)
def sign_to_speech(
    payload: SignToSpeechRequest,
    container: RuntimeContainer = Depends(get_container),
) -> SignToSpeechApiResponse:
    service = SignToSpeechService(container)
    result = service.frames_to_speech([frame.model_dump() for frame in payload.frames])

    gloss = result["gloss"].strip()
    glosses = [token for token in gloss.split() if token]
    audio_url = result.get("audio_url")

    audio = None
    if isinstance(audio_url, str) and audio_url.strip():
        audio = SignToSpeechAudioPayload(
            format="mp3",
            content_type="audio/mpeg",
            url=audio_url,
        )

    return SignToSpeechApiResponse(
        type="sign_to_speech_result",
        source="signer",
        glosses=glosses,
        korean=result["korean"],
        audio_url=audio_url,
        audio=audio,
    )


@router.post("/glosses-to-speech", response_model=SignToSpeechApiResponse)
def glosses_to_speech(
    payload: GlossesToSpeechRequest,
    container: RuntimeContainer = Depends(get_container),
) -> SignToSpeechApiResponse:
    glosses = [gloss.strip() for gloss in payload.glosses if gloss and gloss.strip()]
    
    if not glosses:
        raise HTTPException(status_code=422, detail="Gloss list is empty.")

    service = SignToSpeechService(container)

    ## gloss 를 음성으로 변환
    result = service.gloss_to_speech(" ".join(glosses))

    audio_url = result.get("audio_url")
    audio = None
    if isinstance(audio_url, str) and audio_url.strip():
        audio = SignToSpeechAudioPayload(
            format="mp3",
            content_type="audio/mpeg",
            url=audio_url,
        )

    return SignToSpeechApiResponse(
        type="sign_to_speech_result",
        source="signer",
        glosses=glosses,
        korean=result["korean"],
        audio_url=audio_url,
        audio=audio,
    )


@router.post("/speech-to-sign", response_model=SpeechToSignKeypointResponse)
def speech_to_sign(
    file: UploadFile = File(...),
    container: RuntimeContainer = Depends(get_container),
) -> SpeechToSignKeypointResponse:
    suffix = Path(file.filename or "input.wav").suffix or ".wav"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
        shutil.copyfileobj(file.file, handle)
        tmp_path = Path(handle.name)

    try:
        service = SpeechToSignService(container)
        stt_started_at = time.perf_counter()
        from runtime.speech_to_sign.stt import transcribe_file

        korean = transcribe_file(tmp_path, model=container.get_stt_model())
        stt_elapsed = time.perf_counter() - stt_started_at

        result = service.text_to_keypoints(korean)
        result["timings"] = {
            "stt": round(stt_elapsed, 6),
            **result.get("timings", {}),
        }
        result["source_audio"] = str(tmp_path)
        return SpeechToSignKeypointResponse(**result)
    finally:
        tmp_path.unlink(missing_ok=True)


@router.post("/text-to-sign", response_model=SpeechToSignKeypointResponse)
def text_to_sign(
    payload: TextRequest,
    container: RuntimeContainer = Depends(get_container),
) -> SpeechToSignKeypointResponse:
    service = SpeechToSignService(container)
    return SpeechToSignKeypointResponse(**service.text_to_keypoints(payload.text))


@router.post("/glosses/recommend", response_model=RecommendResponse)
def recommend(req: RecommendRequest) -> RecommendResponse:
    return RecommendResponse(
        recommendations=["나", "아프다", "병원", "어디", "약", "없다", "많이", "심하다"]
    )
