"""
수어 인식 모델 학습을 위한 키포인트 정규화 / 패딩 / 증강 유틸.

정규화는 모델 일반화의 핵심이다:
  1. 어깨 중점 빼기  → 위치(카메라 앵글) 불변
  2. 어깨 너비로 나누기 → 체형 불변
  3. 손목 기준 손 정규화 → 손 크기 불변
"""

from __future__ import annotations

import numpy as np

# ──────────────────────────────────────────────
# AI Hub Pose 관절 인덱스 (COCO 25 포맷)
# ──────────────────────────────────────────────
# 0:코, 1:목, 2:오른어깨, 3:오른팔꿈치, 4:오른손목,
# 5:왼어깨, 6:왼팔꿈치, 7:왼손목, ...
IDX_R_SHOULDER = 2
IDX_L_SHOULDER = 5
IDX_R_WRIST    = 4
IDX_L_WRIST    = 7

# 모델에 사용할 조인트 슬라이스 (keypoint_schema.py 와 일치해야 함)
# to_numpy(include_face=True) 의 전체 배열 구조:
#   [:, 0:25,  :] = pose
#   [:, 25:46, :] = left_hand
#   [:, 46:67, :] = right_hand
#   [:, 67:137,:] = face
POSE_SLICE  = slice(0, 25)
LH_SLICE    = slice(25, 46)
RH_SLICE    = slice(46, 67)
FACE_SLICE  = slice(67, 137)


def normalize_by_shoulder(frames: np.ndarray) -> np.ndarray:
    """
    어깨 중점을 원점으로 이동하고, 어깨 너비를 1로 스케일링한다.

    Parameters
    ----------
    frames : np.ndarray  shape (T, N, 3)
        x/y/confidence 배열. in-place 수정하지 않고 복사본 반환.

    Returns
    -------
    np.ndarray  shape (T, N, 3)
    """
    result = frames.copy()

    # 어깨 좌표 (T, 2)
    r_shoulder = result[:, IDX_R_SHOULDER, :2]  # (T, 2)
    l_shoulder = result[:, IDX_L_SHOULDER, :2]  # (T, 2)

    # 어깨 중점
    mid_shoulder = (r_shoulder + l_shoulder) / 2.0  # (T, 2)

    # 어깨 너비 (0이 되는 경우 1로 클리핑)
    shoulder_width = np.linalg.norm(r_shoulder - l_shoulder, axis=1, keepdims=True)  # (T, 1)
    shoulder_width = np.where(shoulder_width < 1e-6, 1.0, shoulder_width)

    # 모든 관절에 적용: (x, y) 축만
    result[:, :, :2] -= mid_shoulder[:, np.newaxis, :]   # 중점 빼기
    result[:, :, :2] /= shoulder_width[:, :, np.newaxis]  # 어깨 너비로 나누기

    return result


def normalize_by_wrist(frames: np.ndarray) -> np.ndarray:
    """
    왼손/오른손 관절을 각자의 손목 기준으로 추가 정규화한다.
    어깨 정규화 이후에 적용한다.

    Parameters
    ----------
    frames : np.ndarray  shape (T, N, 3)
    """
    result = frames.copy()

    # 오른손: pose 손목 기준
    r_wrist = result[:, IDX_R_WRIST, :2][:, np.newaxis, :]  # (T, 1, 2)
    result[:, RH_SLICE, :2] -= r_wrist

    # 왼손: pose 손목 기준
    l_wrist = result[:, IDX_L_WRIST, :2][:, np.newaxis, :]
    result[:, LH_SLICE, :2] -= l_wrist

    return result


def pad_or_truncate(frames: np.ndarray, target_len: int = 60) -> np.ndarray:
    """
    시퀀스 길이를 target_len으로 고정한다.
    - 짧으면 마지막 프레임을 반복 패딩 (수어의 정지 동작 반영)
    - 길면 중앙 기준 잘라냄 (시작/끝의 정지 구간 제거)

    Parameters
    ----------
    frames : np.ndarray  shape (T, N, 3)
    target_len : int     목표 프레임 수 (기본 60프레임 = 2초 @ 30fps)
    """
    T = frames.shape[0]

    if T == target_len:
        return frames

    if T < target_len:
        # 마지막 프레임 반복 패딩
        pad_len = target_len - T
        padding = np.repeat(frames[-1:], pad_len, axis=0)
        return np.concatenate([frames, padding], axis=0)

    # 중앙 잘라냄
    start = (T - target_len) // 2
    return frames[start:start + target_len]


def augment_sequence(frames: np.ndarray, seed: int | None = None) -> np.ndarray:
    """
    학습 시 데이터 증강을 적용한다.
    - 시간 스트레칭: 0.8–1.2× 속도 변화 (선형 보간)
    - 소량 회전: ±5° 이내 2D 회전
    - 가우시안 노이즈: σ=0.01
    - 좌우 반전: 50% 확률 (왼손잡이 사용자 대응)

    Parameters
    ----------
    frames : np.ndarray  shape (T, N, 3)
    seed : int | None    재현성을 위한 난수 시드

    Returns
    -------
    np.ndarray  shape (T, N, 3)  — 원본과 같은 shape
    """
    rng = np.random.default_rng(seed)
    T_orig, N, C = frames.shape
    result = frames.copy()

    # ── 시간 스트레칭 ──
    stretch = rng.uniform(0.8, 1.2)
    T_new = max(1, int(T_orig * stretch))
    old_idx = np.linspace(0, T_orig - 1, T_new)

    stretched = np.zeros((T_new, N, C), dtype=np.float32)
    for j in range(N):
        for k in range(C):
            stretched[:, j, k] = np.interp(old_idx, np.arange(T_orig), result[:, j, k])
    result = stretched

    # ── 2D 회전 (x, y 축만) ──
    angle = rng.uniform(-5, 5) * np.pi / 180.0
    cos_a, sin_a = np.cos(angle), np.sin(angle)
    xy = result[:, :, :2]
    result[:, :, 0] = cos_a * xy[:, :, 0] - sin_a * xy[:, :, 1]
    result[:, :, 1] = sin_a * xy[:, :, 0] + cos_a * xy[:, :, 1]

    # ── 가우시안 노이즈 ──
    noise = rng.normal(0, 0.01, result[:, :, :2].shape).astype(np.float32)
    result[:, :, :2] += noise

    # ── 좌우 반전 (50%) ──
    if rng.random() < 0.5:
        result[:, :, 0] *= -1  # x 좌표 부호 반전
        # 왼손/오른손 슬라이스 교환
        result[:, [LH_SLICE, RH_SLICE], :] = result[:, [RH_SLICE, LH_SLICE], :]

    # 최종 길이를 원본과 맞춤
    result = pad_or_truncate(result, target_len=T_orig)
    return result


def preprocess(
    frames: np.ndarray,
    target_len: int = 60,
    augment: bool = False,
    seed: int | None = None,
) -> np.ndarray:
    """
    학습/추론 공통 전처리 파이프라인.

    1. 어깨 기준 정규화
    2. 손목 기준 정규화
    3. 패딩/잘라냄
    4. (학습 시) 증강

    Parameters
    ----------
    frames : np.ndarray  shape (T, N, 3)
    target_len : int     목표 프레임 수
    augment : bool       True이면 데이터 증강 적용 (학습 시만 사용)
    """
    frames = normalize_by_shoulder(frames)
    frames = normalize_by_wrist(frames)
    if augment:
        frames = augment_sequence(frames, seed=seed)
    frames = pad_or_truncate(frames, target_len=target_len)
    return frames
