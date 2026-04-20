"""
AI Hub 한국수어 키포인트 데이터 스키마.

AI Hub에서 제공하는 키포인트 JSON 포맷을 Python dataclass로 정의하고,
파싱·직렬화·numpy 변환 함수를 제공한다.

AI Hub 키포인트 구성:
  - Pose:      25개 관절 (COCO 포맷, 전신)
  - LeftHand:  21개 관절 (MediaPipe Hand)
  - RightHand: 21개 관절 (MediaPipe Hand)
  - Face:      70개 랜드마크 (MediaPipe Face)

각 관절은 {x, y, confidence} 3개 값으로 구성.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# ──────────────────────────────────────────────
# 기본 데이터 구조
# ──────────────────────────────────────────────

@dataclass
class Point:
    """단일 관절/랜드마크 좌표."""
    x: float
    y: float
    confidence: float


@dataclass
class KeypointFrame:
    """한 프레임의 전체 키포인트 묶음."""
    pose: list[Point]        # 25개
    left_hand: list[Point]   # 21개
    right_hand: list[Point]  # 21개
    face: list[Point]        # 70개
    timestamp_ms: int        # 프레임 타임스탬프 (ms)

    # 예상 관절 수 상수
    N_POSE = 25
    N_HAND = 21
    N_FACE = 70


@dataclass
class KeypointSequence:
    """한 수어 클립의 전체 프레임 시퀀스."""
    clip_id: str
    gloss: str                           # 수어 단어/문장 레이블
    frames: list[KeypointFrame] = field(default_factory=list)
    signer_id: str = ""
    source: str = "aihub"                # 'aihub_word' | 'aihub_sentence'

    @property
    def duration_ms(self) -> int:
        """클립 총 길이 (ms)."""
        if not self.frames:
            return 0
        return self.frames[-1].timestamp_ms - self.frames[0].timestamp_ms

    @property
    def frame_count(self) -> int:
        return len(self.frames)


# ──────────────────────────────────────────────
# AI Hub JSON 파싱
# ──────────────────────────────────────────────

def _parse_point_list(raw: list[dict]) -> list[Point]:
    """AI Hub 키포인트 리스트를 Point 리스트로 변환."""
    return [
        Point(
            x=float(p.get("x", 0.0)),
            y=float(p.get("y", 0.0)),
            confidence=float(p.get("c", p.get("confidence", 0.0))),
        )
        for p in raw
    ]


def parse_aihub_json(keypoint_path: Path, clip_id: str = "", gloss: str = "") -> KeypointSequence:
    """
    AI Hub 키포인트 JSON 파일 1개를 읽어 KeypointSequence로 반환.

    AI Hub JSON 구조 (추정 포맷 — 실제 파일 수령 후 조정 가능):
    {
      "clip_id": "NIA_SL_WORD0001_REAL0001_F",
      "gloss": "안녕하세요",
      "signer_id": "S01",
      "frames": [
        {
          "timestamp_ms": 0,
          "pose": [{"x":0.5,"y":0.3,"c":0.9}, ...],  // 25개
          "left_hand": [...],   // 21개
          "right_hand": [...],  // 21개
          "face": [...]         // 70개
        },
        ...
      ]
    }
    """
    with open(keypoint_path, encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)

    # JSON 최상위 메타 추출 (없으면 인자 값 사용)
    cid = data.get("clip_id", clip_id) or keypoint_path.stem
    gls = data.get("gloss", gloss)
    signer = data.get("signer_id", "")

    frames: list[KeypointFrame] = []
    for i, raw_frame in enumerate(data.get("frames", [])):
        ts = int(raw_frame.get("timestamp_ms", i * 33))  # 기본 30fps ≈ 33ms

        pose = _parse_point_list(raw_frame.get("pose", []))
        lh   = _parse_point_list(raw_frame.get("left_hand", []))
        rh   = _parse_point_list(raw_frame.get("right_hand", []))
        face = _parse_point_list(raw_frame.get("face", []))

        # 관절 수 부족 시 0으로 패딩 (데이터 이상 방어)
        pose = _pad_points(pose, KeypointFrame.N_POSE)
        lh   = _pad_points(lh,   KeypointFrame.N_HAND)
        rh   = _pad_points(rh,   KeypointFrame.N_HAND)
        face = _pad_points(face, KeypointFrame.N_FACE)

        frames.append(KeypointFrame(
            pose=pose, left_hand=lh, right_hand=rh, face=face,
            timestamp_ms=ts,
        ))

    return KeypointSequence(
        clip_id=cid,
        gloss=gls,
        frames=frames,
        signer_id=signer,
    )


def _pad_points(points: list[Point], target: int) -> list[Point]:
    """관절 수가 target보다 부족하면 (0,0,0) 포인트로 채운다."""
    if len(points) >= target:
        return points[:target]
    pad = [Point(0.0, 0.0, 0.0)] * (target - len(points))
    return points + pad


# ──────────────────────────────────────────────
# numpy 변환
# ──────────────────────────────────────────────

def to_numpy(seq: KeypointSequence, include_face: bool = True):
    """
    KeypointSequence → numpy 배열 (T, N_joints, 3).

    반환 shape:
      include_face=True  → (T, 137, 3)  [pose25 + lh21 + rh21 + face70]
      include_face=False → (T,  67, 3)  [pose25 + lh21 + rh21]

    3번째 축: [x, y, confidence]
    """
    import numpy as np

    rows = []
    for frm in seq.frames:
        joints = frm.pose + frm.left_hand + frm.right_hand
        if include_face:
            joints += frm.face
        rows.append([[p.x, p.y, p.confidence] for p in joints])

    return np.array(rows, dtype=np.float32)  # (T, N, 3)


# ──────────────────────────────────────────────
# msgpack 직렬화 (WebSocket 전송용)
# ──────────────────────────────────────────────

def frame_to_dict(frm: KeypointFrame) -> dict:
    """KeypointFrame → msgpack 직렬화 가능한 dict."""
    def pts(lst: list[Point]) -> list:
        return [[p.x, p.y, p.confidence] for p in lst]

    return {
        "ts": frm.timestamp_ms,
        "pose": pts(frm.pose),
        "lh":   pts(frm.left_hand),
        "rh":   pts(frm.right_hand),
        "face": pts(frm.face),
    }


def dict_to_frame(d: dict) -> KeypointFrame:
    """msgpack dict → KeypointFrame."""
    def parse(lst: list) -> list[Point]:
        return [Point(x=v[0], y=v[1], confidence=v[2]) for v in lst]

    return KeypointFrame(
        pose=parse(d.get("pose", [])),
        left_hand=parse(d.get("lh", [])),
        right_hand=parse(d.get("rh", [])),
        face=parse(d.get("face", [])),
        timestamp_ms=int(d.get("ts", 0)),
    )


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("사용법: python keypoint_schema.py <keypoint.json>")
        sys.exit(1)

    path = Path(sys.argv[1])
    seq = parse_aihub_json(path)
    arr = to_numpy(seq)
    print(f"클립 ID : {seq.clip_id}")
    print(f"글로스  : {seq.gloss}")
    print(f"프레임 수: {seq.frame_count}")
    print(f"numpy shape: {arr.shape}")
    print(f"confidence 평균: {arr[:, :, 2].mean():.3f}")
