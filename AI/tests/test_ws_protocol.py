"""
shared/ws_protocol.py 단위 테스트.

msgpack 설치 여부와 무관하게 동작해야 한다.
"""

import pytest

from shared.ws_protocol import (
    encode_keypoint_frame,
    encode_control,
    encode_result,
    encode_ping,
    decode_message,
    MSG_KEYPOINTS,
    MSG_UTTERANCE_START,
    MSG_UTTERANCE_END,
    MSG_RESULT,
    MSG_PING,
)


# ──────────────────────────────────────────────
# 더미 키포인트 데이터
# ──────────────────────────────────────────────

def _make_joints(n: int) -> list[list[float]]:
    return [[float(i), float(i) * 0.5, 0.9] for i in range(n)]


# ──────────────────────────────────────────────
# 인코딩 / 디코딩 테스트
# ──────────────────────────────────────────────

def test_keypoint_frame_round_trip():
    """키포인트 프레임 인코딩 → 디코딩 왕복 테스트."""
    raw = encode_keypoint_frame(
        session_id="sess01",
        frame_index=42,
        timestamp_ms=1000,
        pose=_make_joints(25),
        left_hand=_make_joints(21),
        right_hand=_make_joints(21),
        face=_make_joints(70),
    )
    assert isinstance(raw, bytes)

    msg = decode_message(raw)
    assert msg["type"] == MSG_KEYPOINTS
    assert msg["sid"]  == "sess01"
    assert msg["fi"]   == 42
    assert msg["ts"]   == 1000
    assert len(msg["pose"]) == 25
    assert len(msg["lh"])   == 21


def test_utterance_start_round_trip():
    """발화 시작 컨트롤 메시지 테스트."""
    raw = encode_control(MSG_UTTERANCE_START, "sess02")
    msg = decode_message(raw)
    assert msg["type"] == MSG_UTTERANCE_START
    assert msg["sid"]  == "sess02"


def test_utterance_end_round_trip():
    """발화 종료 컨트롤 메시지 테스트."""
    raw = encode_control(MSG_UTTERANCE_END, "sess03")
    msg = decode_message(raw)
    assert msg["type"] == MSG_UTTERANCE_END


def test_ping():
    """Ping 메시지 타입 확인."""
    raw = encode_ping()
    msg = decode_message(raw)
    assert msg["type"] == MSG_PING


def test_result_round_trip():
    """인식 결과 메시지 테스트."""
    raw = encode_result(
        session_id="sess04",
        gloss="안녕하세요",
        confidence=0.94,
        korean_text="안녕하세요",
        latency_ms=87.5,
    )
    msg = decode_message(raw)
    assert msg["type"]       == MSG_RESULT
    assert msg["gloss"]      == "안녕하세요"
    assert abs(msg["confidence"] - 0.94) < 0.001
    assert msg["korean_text"] == "안녕하세요"


def test_result_with_tts_url():
    """TTS URL 포함 결과 메시지 테스트."""
    raw = encode_result(
        session_id="sess05",
        gloss="감사합니다",
        confidence=0.88,
        korean_text="감사합니다",
        latency_ms=120.0,
        tts_url="https://example.com/audio.mp3",
    )
    msg = decode_message(raw)
    assert msg.get("tts_url") == "https://example.com/audio.mp3"


def test_payload_size():
    """30fps에서 60KB/s 목표 충족 여부 확인 (단일 프레임 ≤ 2KB)."""
    raw = encode_keypoint_frame(
        session_id="s",
        frame_index=0,
        timestamp_ms=0,
        pose=_make_joints(25),
        left_hand=_make_joints(21),
        right_hand=_make_joints(21),
        face=_make_joints(70),
    )
    # 30fps × frame_size ≤ 60KB → frame_size ≤ 2000 bytes
    assert len(raw) <= 2000, f"프레임 크기 초과: {len(raw)} bytes"
