from __future__ import annotations

import asyncio
from typing import Any

from fastapi import FastAPI

from app.ai_runtime.state import get_ai_runtime_state


async def run_sign_to_speech(app: FastAPI, frames: list[dict[str, Any]]) -> dict[str, Any]:
    runtime_state = get_ai_runtime_state(app)
    raw_result = await asyncio.to_thread(runtime_state.sign_to_speech.frames_to_speech, frames)

    gloss = raw_result.get("gloss", "").strip()
    if not gloss:
        raise ValueError("sign_to_speech result is missing gloss text")

    return {
        "gloss": gloss,
        "glosses": gloss.split(),
        "korean": raw_result.get("korean"),
        "audio_url": raw_result.get("audio_url"),
        "audio_path": raw_result.get("audio_path"),
        "frame_count": raw_result.get("frame_count"),
        "timings": raw_result.get("timings", {}),
    }
