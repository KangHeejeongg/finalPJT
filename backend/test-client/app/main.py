from __future__ import annotations

import asyncio
from typing import Any

from fastapi import FastAPI, Response
from pydantic import BaseModel, Field


SAMPLE_AUDIO_BYTES = b"ID3\x03\x00\x00\x00\x00\x00\x21TEST_MP3_PAYLOAD"
SAMPLE_AUDIO_NAME = "sample-sign2speech.mp3"
SAMPLE_AUDIO_URL = f"/static/audio/{SAMPLE_AUDIO_NAME}"


class LandmarkRequest(BaseModel):
    x: float
    y: float
    z: float
    visibility: float | None = None


class MediaPipeFrameRequest(BaseModel):
    poseLandmarks: list[LandmarkRequest] = Field(default_factory=list)
    leftHandLandmarks: list[LandmarkRequest] = Field(default_factory=list)
    rightHandLandmarks: list[LandmarkRequest] = Field(default_factory=list)
    faceLandmarks: list[LandmarkRequest] = Field(default_factory=list)
    videoWidth: int | None = None
    videoHeight: int | None = None


class Sign2SpeechRequest(BaseModel):
    type: str
    frames: list[MediaPipeFrameRequest] = Field(default_factory=list)


class AudioResponse(BaseModel):
    format: str
    content_type: str
    url: str


class Sign2SpeechResponse(BaseModel):
    type: str
    source: str
    glosses: list[str]
    korean: str
    audio_url: str
    audio: AudioResponse


app = FastAPI(title="sign2speech test client")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/static/audio/{file_name}")
async def get_audio_asset(file_name: str) -> Response:
    if file_name != SAMPLE_AUDIO_NAME:
        return Response(status_code=404)

    return Response(
        content=SAMPLE_AUDIO_BYTES,
        media_type="audio/mpeg",
        headers={"Content-Length": str(len(SAMPLE_AUDIO_BYTES))},
    )


@app.post("/sign2speech", response_model=Sign2SpeechResponse)
async def sign2speech(request: Sign2SpeechRequest) -> Sign2SpeechResponse:
    frame_count = len(request.frames)

    # 테스트용 지연: Spring server의 외부 API 대기 흐름을 확인하기 쉽게 2초 대기한다.
    await asyncio.sleep(2)

    glosses = ["테스트", "수어"]
    korean = f"테스트 응답입니다. type={request.type}, frames={frame_count}"

    return Sign2SpeechResponse(
        type="sign_to_speech_result",
        source="signer",
        glosses=glosses,
        korean=korean,
        audio_url=SAMPLE_AUDIO_URL,
        audio=AudioResponse(
            format="mp3",
            content_type="audio/mpeg",
            url=SAMPLE_AUDIO_URL,
        ),
    )
