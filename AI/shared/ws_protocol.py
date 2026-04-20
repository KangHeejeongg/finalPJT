"""
WebSocket 바이너리 프로토콜 (msgpack 기반).

클라이언트(MediaPipe) ↔ 서버(Pipeline-B) 간 키포인트 전송 포맷을 정의한다.
30fps × ~1.65KB ≈ 50KB/s 로 60KB/s 목표를 충족한다.

메시지 타입:
  0x01  MSG_KEYPOINTS        클라이언트 → 서버: 키포인트 프레임 1개
  0x02  MSG_UTTERANCE_START  클라이언트 → 서버: 발화 시작
  0x03  MSG_UTTERANCE_END    클라이언트 → 서버: 발화 종료
  0x0A  MSG_RESULT           서버 → 클라이언트: 인식 결과
  0xFF  MSG_PING             양방향: 연결 유지
"""

from __future__ import annotations

from typing import Any

# msgpack이 없으면 json으로 fallback (개발/테스트 환경 대비)
try:
    import msgpack
    _USE_MSGPACK = True
except ImportError:
    import json as _json
    _USE_MSGPACK = False
    print("  [ws_protocol] msgpack 미설치 → JSON fallback 사용")


# ──────────────────────────────────────────────
# 메시지 타입 상수
# ──────────────────────────────────────────────

MSG_KEYPOINTS:       int = 0x01
MSG_UTTERANCE_START: int = 0x02
MSG_UTTERANCE_END:   int = 0x03
MSG_RESULT:          int = 0x0A
MSG_PING:            int = 0xFF


# ──────────────────────────────────────────────
# 직렬화 / 역직렬화 내부 유틸
# ──────────────────────────────────────────────

def _pack(data: dict) -> bytes:
    if _USE_MSGPACK:
        return msgpack.packb(data, use_bin_type=True)
    return _json.dumps(data).encode("utf-8")


def _unpack(data: bytes) -> dict:
    if _USE_MSGPACK:
        return msgpack.unpackb(data, raw=False)
    return _json.loads(data.decode("utf-8"))


# ──────────────────────────────────────────────
# 클라이언트 → 서버 인코더
# ──────────────────────────────────────────────

def encode_keypoint_frame(
    session_id: str,
    frame_index: int,
    timestamp_ms: int,
    pose: list[list[float]],       # 25 × [x, y, c]
    left_hand: list[list[float]],  # 21 × [x, y, c]
    right_hand: list[list[float]], # 21 × [x, y, c]
    face: list[list[float]],       # 70 × [x, y, c]
) -> bytes:
    """
    키포인트 프레임 1개를 msgpack으로 직렬화한다.

    Parameters
    ----------
    session_id : str
        클라이언트 세션 ID (서버에서 발급).
    frame_index : int
        이 세션에서 몇 번째 프레임인지 (단조 증가).
    timestamp_ms : int
        클라이언트 측 타임스탬프 (unix ms).
    pose, left_hand, right_hand, face : list[list[float]]
        각 관절의 [x, y, confidence] 리스트.
    """
    return _pack({
        "t":    MSG_KEYPOINTS,
        "sid":  session_id,
        "fi":   frame_index,
        "ts":   timestamp_ms,
        "pose": pose,
        "lh":   left_hand,
        "rh":   right_hand,
        "face": face,
    })


def encode_control(msg_type: int, session_id: str) -> bytes:
    """
    발화 시작/종료 등 컨트롤 메시지를 직렬화한다.

    Parameters
    ----------
    msg_type : int
        MSG_UTTERANCE_START(0x02) 또는 MSG_UTTERANCE_END(0x03).
    """
    return _pack({"t": msg_type, "sid": session_id})


def encode_ping() -> bytes:
    """Ping 메시지 직렬화."""
    return _pack({"t": MSG_PING})


# ──────────────────────────────────────────────
# 서버 측 디코더
# ──────────────────────────────────────────────

def decode_message(data: bytes) -> dict[str, Any]:
    """
    클라이언트에서 수신한 바이너리를 dict로 역직렬화한다.

    반환 dict의 'type' 키로 메시지 종류를 구분한다:
      {"type": MSG_KEYPOINTS, "sid": ..., "fi": ..., "pose": ..., ...}
      {"type": MSG_UTTERANCE_START, "sid": ...}
      {"type": MSG_UTTERANCE_END,   "sid": ...}
      {"type": MSG_PING}
    """
    msg = _unpack(data)
    msg["type"] = msg.pop("t", 0)   # "t" → "type" 으로 키 정규화
    return msg


# ──────────────────────────────────────────────
# 서버 → 클라이언트 인코더
# ──────────────────────────────────────────────

def encode_result(
    session_id: str,
    gloss: str,
    confidence: float,
    korean_text: str,
    latency_ms: float,
    tts_url: str | None = None,
) -> bytes:
    """
    수어 인식 결과를 클라이언트에 전송하기 위해 직렬화한다.

    Parameters
    ----------
    gloss : str
        인식된 수어 글로스 (예: "안녕하세요").
    confidence : float
        인식 신뢰도 0.0–1.0.
    korean_text : str
        글로스→한국어 변환 결과.
    latency_ms : float
        발화 종료부터 결과 생성까지 소요 시간 (ms).
    tts_url : str | None
        Cloud TTS URL (있을 경우). 없으면 클라이언트 Web Speech API 사용.
    """
    payload: dict[str, Any] = {
        "t":           MSG_RESULT,
        "sid":         session_id,
        "gloss":       gloss,
        "confidence":  round(confidence, 4),
        "korean_text": korean_text,
        "latency_ms":  round(latency_ms, 1),
    }
    if tts_url:
        payload["tts_url"] = tts_url
    return _pack(payload)
