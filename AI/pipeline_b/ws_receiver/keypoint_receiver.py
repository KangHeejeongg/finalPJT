"""
WebSocket 키포인트 수신기 (Pipeline-B 서버 측).

클라이언트(MediaPipe)로부터 msgpack 바이너리 프레임을 수신하여
발화 단위로 묶어 수어 인식 파이프라인에 전달한다.

발화 경계 감지:
  1. 명시적: MSG_UTTERANCE_START / MSG_UTTERANCE_END 컨트롤 메시지
  2. 자동: 모션 에너지 기반 (컨트롤 메시지 없을 때 fallback)
"""

from __future__ import annotations

import asyncio
import json
import time
from collections import deque
from typing import Callable, Awaitable

from shared.ws_protocol import (
    decode_message,
    encode_result,
    MSG_KEYPOINTS,
    MSG_UTTERANCE_START,
    MSG_UTTERANCE_END,
    MSG_PING,
)
from shared.keypoint_schema import KeypointFrame, dict_to_frame, Point

# 발화 버퍼 최대 프레임 수 (메모리 보호)
_MAX_BUFFER_FRAMES = 300   # 10초 @ 30fps


async def handle_session(
    websocket,
    session_id: str,
    on_utterance: Callable[[str, list[KeypointFrame]], Awaitable[None]],
    redis=None,
) -> None:
    """
    단일 WebSocket 세션을 처리한다.

    Parameters
    ----------
    websocket
        FastAPI WebSocket 객체.
    session_id : str
        세션 식별자.
    on_utterance : async callable
        발화 완성 시 호출될 콜백. (session_id, frames) → None.
        수어 인식 → 글로스→한국어 → TTS → 결과 전송을 담당한다.
    redis
        세션 상태 저장용 Redis 클라이언트 (None이면 스킵).
    """
    frame_buffer: deque[KeypointFrame] = deque(maxlen=_MAX_BUFFER_FRAMES)
    in_utterance = False
    frame_count  = 0
    session_start_ms = int(time.time() * 1000)

    # Redis 세션 등록
    if redis is not None:
        try:
            await redis.hset(f"session:{session_id}", mapping={
                "status":      "active",
                "frame_count": "0",
                "last_seen_ms": str(session_start_ms),
            })
            await redis.expire(f"session:{session_id}", 300)
        except Exception as e:
            print(f"  [ws] Redis 세션 등록 실패: {e}")

    print(f"  [ws] 세션 시작: {session_id}")

    try:
        async for raw in websocket.iter_bytes():
            msg = decode_message(raw)
            msg_type = msg.get("type", 0)

            if msg_type == MSG_PING:
                # Ping에는 응답 없이 무시 (연결 유지 확인만)
                continue

            elif msg_type == MSG_UTTERANCE_START:
                # 새 발화 시작: 버퍼 초기화
                frame_buffer.clear()
                in_utterance = True
                print(f"  [ws] {session_id} 발화 시작")

            elif msg_type == MSG_UTTERANCE_END:
                # 발화 종료: 버퍼 flush → 인식 파이프라인 호출
                if frame_buffer:
                    frames_snapshot = list(frame_buffer)
                    asyncio.create_task(on_utterance(session_id, frames_snapshot))
                frame_buffer.clear()
                in_utterance = False
                print(f"  [ws] {session_id} 발화 종료 ({len(frames_snapshot)} 프레임)")

            elif msg_type == MSG_KEYPOINTS:
                # 키포인트 프레임 파싱 및 버퍼에 추가
                frame = _parse_keypoint_msg(msg)
                if frame is not None:
                    frame_buffer.append(frame)
                    frame_count += 1

                # 자동 발화 감지 (컨트롤 메시지 없을 때)
                if not in_utterance and len(frame_buffer) >= 5:
                    if _detect_motion_start(frame_buffer):
                        in_utterance = True

                # Redis 세션 상태 갱신 (매 100 프레임마다)
                if redis is not None and frame_count % 100 == 0:
                    try:
                        await redis.hset(f"session:{session_id}", mapping={
                            "frame_count":  str(frame_count),
                            "last_seen_ms": str(int(time.time() * 1000)),
                        })
                        await redis.expire(f"session:{session_id}", 300)
                    except Exception:
                        pass

    except Exception as e:
        print(f"  [ws] 세션 {session_id} 오류: {e}")

    finally:
        # Redis 세션 정리
        if redis is not None:
            try:
                await redis.hset(f"session:{session_id}", "status", "closed")
            except Exception:
                pass
        print(f"  [ws] 세션 종료: {session_id} (총 {frame_count} 프레임)")


def _parse_keypoint_msg(msg: dict) -> KeypointFrame | None:
    """MSG_KEYPOINTS 메시지를 KeypointFrame으로 변환한다."""
    try:
        return dict_to_frame({
            "ts":   msg.get("ts", 0),
            "pose": msg.get("pose", []),
            "lh":   msg.get("lh", []),
            "rh":   msg.get("rh", []),
            "face": msg.get("face", []),
        })
    except Exception as e:
        print(f"  [ws] 프레임 파싱 실패: {e}")
        return None


def _detect_motion_start(buffer: deque[KeypointFrame]) -> bool:
    """
    버퍼 내 최근 프레임들의 모션 에너지를 기반으로
    수어 발화 시작 여부를 감지한다 (fallback).

    간단한 heuristic: 손목 좌표 이동량이 임계값 이상이면 발화 시작.
    """
    if len(buffer) < 5:
        return False

    recent = list(buffer)[-5:]
    # 오른손목 (Pose 인덱스 4)의 x 이동량
    x_coords = [f.pose[4].x for f in recent if len(f.pose) > 4]

    if len(x_coords) < 2:
        return False

    movement = sum(abs(x_coords[i] - x_coords[i-1]) for i in range(1, len(x_coords)))
    return movement > 0.05   # 정규화 좌표 기준 임계값
