from __future__ import annotations

import asyncio
from typing import List

from fastapi import FastAPI
from pydantic import BaseModel, Field


class OpenPosePersonRequest(BaseModel):
    pose_keypoints_2d: List[float] = Field(default_factory=list)
    hand_left_keypoints_2d: List[float] = Field(default_factory=list)
    hand_right_keypoints_2d: List[float] = Field(default_factory=list)
    face_keypoints_2d: List[float] = Field(default_factory=list)
    pose_keypoints_3d: List[float] = Field(default_factory=list)
    face_keypoints_3d: List[float] = Field(default_factory=list)
    hand_left_keypoints_3d: List[float] = Field(default_factory=list)
    hand_right_keypoints_3d: List[float] = Field(default_factory=list)


class OpenPoseFrameRequest(BaseModel):
    version: float
    people: List[OpenPosePersonRequest] = Field(default_factory=list)


class Sign2SpeechRequest(BaseModel):
    fps: int
    frames: List[OpenPoseFrameRequest] = Field(default_factory=list)


class Sign2SpeechResponse(BaseModel):
    text: str
    audioBase64: str
    confidence: float
    processingTimeMs: int
    audioMimeType: str


app = FastAPI(title="sign2speech test client")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/sign2speech", response_model=Sign2SpeechResponse)
async def sign2speech(request: Sign2SpeechRequest) -> Sign2SpeechResponse:
    start_frames = len(request.frames)

    # 테스트용 지연: Spring client의 blocking/timeout 동작을 확인하기 쉽게 2초 대기한다.
    await asyncio.sleep(2)

    return Sign2SpeechResponse(
        text=f"테스트 응답입니다. frames={start_frames}, fps={request.fps}",
        audioBase64="UklGRlQAAABXQVZFZm10IBAAAAABAAEA",
        confidence=0.99,
        processingTimeMs=2000,
        audioMimeType="audio/wav",
    )
