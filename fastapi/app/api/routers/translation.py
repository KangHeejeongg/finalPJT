from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi import File, UploadFile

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
from app.api.utils.translation import (
    build_sign_to_speech_response,
    normalize_glosses,
    save_upload_to_temp_file,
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
    gloss = str(result["gloss"]).strip()
    glosses = [token for token in gloss.split() if token]
    return build_sign_to_speech_response(result, glosses=glosses)


@router.post("/glosses-to-speech", response_model=SignToSpeechApiResponse)
def glosses_to_speech(
    payload: GlossesToSpeechRequest,
    container: RuntimeContainer = Depends(get_container),
) -> SignToSpeechApiResponse:
    glosses = normalize_glosses(payload.glosses)
    service = SignToSpeechService(container)
    result = service.gloss_to_speech(" ".join(glosses))
    return build_sign_to_speech_response(result, glosses=glosses)


@router.post("/speech-to-sign", response_model=SpeechToSignKeypointResponse)
def speech_to_sign(
    file: UploadFile = File(...),
    container: RuntimeContainer = Depends(get_container),
) -> SpeechToSignKeypointResponse:
    tmp_path = save_upload_to_temp_file(file, "input.wav")

    try:
        service = SpeechToSignService(container)
        return SpeechToSignKeypointResponse(**service.audio_to_keypoints(tmp_path))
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
