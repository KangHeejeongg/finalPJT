"""
shared/keypoint_schema.py 단위 테스트.

실제 AI Hub JSON 없이 합성 데이터로 테스트한다.
"""

import json
import tempfile
from pathlib import Path

import numpy as np
import pytest

from shared.keypoint_schema import (
    Point,
    KeypointFrame,
    KeypointSequence,
    parse_aihub_json,
    to_numpy,
    frame_to_dict,
    dict_to_frame,
)


# ──────────────────────────────────────────────
# 테스트 픽스처
# ──────────────────────────────────────────────

def make_dummy_frame(ts_ms: int = 0) -> dict:
    """AI Hub 포맷을 모방한 더미 프레임 dict를 생성한다."""
    def pts(n):
        return [{"x": float(i) * 0.01, "y": float(i) * 0.01, "c": 0.9} for i in range(n)]

    return {
        "timestamp_ms": ts_ms,
        "pose":       pts(25),
        "left_hand":  pts(21),
        "right_hand": pts(21),
        "face":       pts(70),
    }


def make_dummy_json(n_frames: int = 30) -> dict:
    """n_frames 프레임짜리 더미 클립 JSON을 반환한다."""
    return {
        "clip_id":   "TEST_CLIP_001",
        "gloss":     "안녕하세요",
        "signer_id": "S01",
        "frames":    [make_dummy_frame(ts_ms=i * 33) for i in range(n_frames)],
    }


@pytest.fixture
def dummy_json_path(tmp_path: Path) -> Path:
    """임시 JSON 파일을 생성하고 경로를 반환한다."""
    data = make_dummy_json(n_frames=30)
    path = tmp_path / "TEST_CLIP_001.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


# ──────────────────────────────────────────────
# 파싱 테스트
# ──────────────────────────────────────────────

def test_parse_aihub_json_basic(dummy_json_path):
    """기본 JSON 파싱 테스트."""
    seq = parse_aihub_json(dummy_json_path)

    assert seq.clip_id == "TEST_CLIP_001"
    assert seq.gloss   == "안녕하세요"
    assert seq.frame_count == 30
    assert seq.signer_id   == "S01"


def test_parse_frame_joint_counts(dummy_json_path):
    """파싱된 프레임의 관절 수가 올바른지 확인한다."""
    seq = parse_aihub_json(dummy_json_path)
    frm = seq.frames[0]

    assert len(frm.pose)       == 25
    assert len(frm.left_hand)  == 21
    assert len(frm.right_hand) == 21
    assert len(frm.face)       == 70


def test_parse_duration_ms(dummy_json_path):
    """duration_ms 계산이 올바른지 확인한다."""
    seq = parse_aihub_json(dummy_json_path)
    # 30프레임 × 33ms 간격 → 마지막 ts=29×33=957
    assert seq.duration_ms == 29 * 33


def test_parse_missing_joints_padded(tmp_path):
    """관절 수가 부족한 JSON은 0으로 패딩되어야 한다."""
    data = make_dummy_json(n_frames=1)
    data["frames"][0]["pose"] = [{"x": 0.1, "y": 0.2, "c": 0.9}]   # 25개 → 1개만
    path = tmp_path / "clip.json"
    path.write_text(json.dumps(data), encoding="utf-8")

    seq = parse_aihub_json(path)
    assert len(seq.frames[0].pose) == 25   # 패딩 후 25개


# ──────────────────────────────────────────────
# numpy 변환 테스트
# ──────────────────────────────────────────────

def test_to_numpy_shape_with_face(dummy_json_path):
    """include_face=True 일 때 shape이 (T, 137, 3)인지 확인한다."""
    seq = parse_aihub_json(dummy_json_path)
    arr = to_numpy(seq, include_face=True)
    assert arr.shape == (30, 137, 3)


def test_to_numpy_shape_without_face(dummy_json_path):
    """include_face=False 일 때 shape이 (T, 67, 3)인지 확인한다."""
    seq = parse_aihub_json(dummy_json_path)
    arr = to_numpy(seq, include_face=False)
    assert arr.shape == (30, 67, 3)


def test_to_numpy_dtype(dummy_json_path):
    """numpy 배열 dtype이 float32인지 확인한다."""
    seq = parse_aihub_json(dummy_json_path)
    arr = to_numpy(seq)
    assert arr.dtype == np.float32


# ──────────────────────────────────────────────
# 직렬화 / 역직렬화 테스트
# ──────────────────────────────────────────────

def test_frame_to_dict_round_trip():
    """frame_to_dict → dict_to_frame 왕복 변환이 손실 없는지 확인한다."""
    pts = [Point(x=float(i), y=float(i)*2, confidence=0.9) for i in range(25)]
    frm = KeypointFrame(
        pose=pts,
        left_hand=[Point(0,0,0)] * 21,
        right_hand=[Point(0,0,0)] * 21,
        face=[Point(0,0,0)] * 70,
        timestamp_ms=100,
    )

    d = frame_to_dict(frm)
    frm2 = dict_to_frame(d)

    assert frm2.timestamp_ms == 100
    assert len(frm2.pose) == 25
    assert abs(frm2.pose[5].x - 5.0) < 1e-5
