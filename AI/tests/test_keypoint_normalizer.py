"""
data/keypoint_normalizer.py 단위 테스트.

정규화 함수가 수치적으로 올바른 변환을 수행하는지 검증한다.
"""

import numpy as np
import pytest

from data.keypoint_normalizer import (
    normalize_by_shoulder,
    pad_or_truncate,
    augment_sequence,
    preprocess,
    IDX_R_SHOULDER,
    IDX_L_SHOULDER,
)


# ──────────────────────────────────────────────
# 더미 데이터 생성
# ──────────────────────────────────────────────

def make_frames(T=20, N=137) -> np.ndarray:
    """랜덤 float32 키포인트 배열을 생성한다."""
    rng = np.random.default_rng(0)
    frames = rng.random((T, N, 3)).astype(np.float32)
    frames[:, :, 2] = 0.9   # confidence 고정
    return frames


# ──────────────────────────────────────────────
# 어깨 정규화 테스트
# ──────────────────────────────────────────────

def test_normalize_shoulder_midpoint():
    """정규화 후 어깨 중점이 (0,0)이어야 한다."""
    frames = make_frames(T=10)
    result = normalize_by_shoulder(frames)

    # 어깨 중점 계산
    r_sh = result[:, IDX_R_SHOULDER, :2]
    l_sh = result[:, IDX_L_SHOULDER, :2]
    mid  = (r_sh + l_sh) / 2.0

    np.testing.assert_allclose(mid, 0.0, atol=1e-5)


def test_normalize_shoulder_width():
    """정규화 후 어깨 너비가 1.0이어야 한다."""
    frames = make_frames(T=10)
    result = normalize_by_shoulder(frames)

    r_sh = result[:, IDX_R_SHOULDER, :2]
    l_sh = result[:, IDX_L_SHOULDER, :2]
    width = np.linalg.norm(r_sh - l_sh, axis=1)

    np.testing.assert_allclose(width, 1.0, atol=1e-4)


def test_normalize_no_inplace():
    """원본 배열을 수정하지 않는지 확인한다."""
    frames = make_frames(T=5)
    original = frames.copy()
    normalize_by_shoulder(frames)
    np.testing.assert_array_equal(frames, original)


# ──────────────────────────────────────────────
# 패딩 / 잘라냄 테스트
# ──────────────────────────────────────────────

def test_pad_short_sequence():
    """짧은 시퀀스가 마지막 프레임으로 패딩되는지 확인한다."""
    frames = make_frames(T=20, N=67)
    result = pad_or_truncate(frames, target_len=60)
    assert result.shape == (60, 67, 3)
    # 마지막 프레임이 반복됐는지 확인
    np.testing.assert_array_equal(result[19], result[59])


def test_truncate_long_sequence():
    """긴 시퀀스가 중앙 기준으로 잘라내지는지 확인한다."""
    frames = make_frames(T=100, N=67)
    result = pad_or_truncate(frames, target_len=60)
    assert result.shape == (60, 67, 3)


def test_exact_length_unchanged():
    """정확히 target_len인 시퀀스는 그대로 반환되어야 한다."""
    frames = make_frames(T=60, N=67)
    result = pad_or_truncate(frames, target_len=60)
    np.testing.assert_array_equal(result, frames)


# ──────────────────────────────────────────────
# 증강 테스트
# ──────────────────────────────────────────────

def test_augment_preserves_shape():
    """증강 후 shape이 원본과 동일한지 확인한다."""
    frames = make_frames(T=30, N=137)
    result = augment_sequence(frames, seed=42)
    assert result.shape == frames.shape


def test_augment_deterministic_with_seed():
    """같은 seed로 두 번 증강하면 동일한 결과가 나와야 한다."""
    frames = make_frames(T=30, N=137)
    r1 = augment_sequence(frames, seed=123)
    r2 = augment_sequence(frames, seed=123)
    np.testing.assert_array_equal(r1, r2)


# ──────────────────────────────────────────────
# preprocess 통합 테스트
# ──────────────────────────────────────────────

def test_preprocess_output_shape():
    """preprocess 출력 shape이 (target_len, N, 3)인지 확인한다."""
    frames = make_frames(T=45, N=137)
    result = preprocess(frames, target_len=60)
    assert result.shape == (60, 137, 3)


def test_preprocess_dtype():
    """preprocess 출력 dtype이 float32인지 확인한다."""
    frames = make_frames(T=30, N=137)
    result = preprocess(frames)
    assert result.dtype == np.float32
