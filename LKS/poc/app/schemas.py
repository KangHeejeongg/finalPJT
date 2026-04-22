from pydantic import BaseModel
from typing import List, Optional


# ── Speech-to-Sign ────────────────────────────────────────────────────────

class TextRequest(BaseModel):
    text: str


class SpeechToSignResponse(BaseModel):
    korean:     str
    glosses:    List[str]
    gloss_str:  str
    video_path: Optional[str]
    timings:    dict


# ── Sign-to-Speech ────────────────────────────────────────────────────────

class GlossRequest(BaseModel):
    gloss: str


class SignToSpeechResponse(BaseModel):
    gloss:      str
    korean:     str
    audio_path: Optional[str]
    timings:    dict


# ── 공통 ─────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status:     str
    retriever:  bool
    translator: bool
    word_db:    int
    stt:        bool
