"""
TTS(Text-to-Speech) 선택기.

Google Cloud TTS(우선) → Web Speech API 안내(fallback) 순으로 처리.
Web Speech API는 클라이언트 측에서 실행되므로,
서버는 사용 여부를 응답 메타데이터로 알려준다.

통과 기준: 레이턴시 500ms↓
"""

from __future__ import annotations

import base64
import os
import time
import traceback

# Google Cloud TTS 지원 한국어 음성 목록
_KO_VOICE_WAVENET = "ko-KR-Wavenet-A"
_KO_VOICE_STANDARD = "ko-KR-Standard-A"


async def synthesize(
    text: str,
    voice: str = _KO_VOICE_WAVENET,
    speed: float = 1.0,
) -> dict:
    """
    텍스트를 음성으로 합성한다.

    Parameters
    ----------
    text : str
        합성할 한국어 텍스트.
    voice : str
        Google Cloud TTS 음성 ID.
    speed : float
        말하기 속도 (0.5–2.0).

    Returns
    -------
    dict
        {
          "method":       "google_tts" | "web_speech_api",
          "audio_b64":    str | None,    # Google TTS: base64 MP3
          "audio_url":    str | None,    # Cloud Storage URL (업로드 시)
          "text":         str,           # 클라이언트 Web Speech API용 원문
          "latency_ms":   float,
        }
    """
    t0 = time.perf_counter()

    # ── 1순위: Google Cloud TTS ──
    try:
        from google.cloud import texttospeech

        client = texttospeech.TextToSpeechAsyncClient()

        synthesis_input = texttospeech.SynthesisInput(text=text)
        voice_params = texttospeech.VoiceSelectionParams(
            language_code="ko-KR",
            name=voice,
        )
        audio_config = texttospeech.AudioConfig(
            audio_encoding=texttospeech.AudioEncoding.MP3,
            speaking_rate=speed,
        )

        response = await client.synthesize_speech(
            input=synthesis_input,
            voice=voice_params,
            audio_config=audio_config,
        )

        audio_b64 = base64.b64encode(response.audio_content).decode("utf-8")
        latency_ms = (time.perf_counter() - t0) * 1000
        print(f"  [tts] Google Cloud TTS 완료 ({latency_ms:.0f}ms)")

        return {
            "method":     "google_tts",
            "audio_b64":  audio_b64,
            "audio_url":  None,
            "text":       text,
            "latency_ms": round(latency_ms, 1),
        }

    except Exception as e:
        print(f"  [tts] Google Cloud TTS 실패 ({e}), Web Speech API fallback")
        traceback.print_exc()

    # ── 2순위: Web Speech API (클라이언트 측 처리) ──
    latency_ms = (time.perf_counter() - t0) * 1000
    return {
        "method":     "web_speech_api",
        "audio_b64":  None,
        "audio_url":  None,
        "text":       text,      # 클라이언트가 Web Speech API로 재생
        "latency_ms": round(latency_ms, 1),
    }
