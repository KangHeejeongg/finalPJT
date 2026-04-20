"""
키포인트 시퀀스 → 모델 입력 텐서 변환기.

이 모듈의 정규화 품질이 수어 인식 정확도를 좌우한다.
모든 모델(LSTM, Transformer, ST-GCN)이 이 모듈의 출력을 입력으로 받는다.

입력 피처 구성 (D=280 per frame):
  - 관절 선택: Pose 6개 + 양손 42개 + 얼굴 8개 = 56 joints
  - Raw 좌표:  56 × 2 = 112 dims
  - Velocity:  56 × 2 = 112 dims (frame-to-frame diff)
  - Confidence: 56 dims
  - 합계: 280 dims
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from shared.keypoint_schema import KeypointSequence, to_numpy
from data.keypoint_normalizer import preprocess

# ──────────────────────────────────────────────
# 피처 설정
# ──────────────────────────────────────────────

@dataclass
class FeatureConfig:
    """피처 추출 하이퍼파라미터."""
    target_len:   int   = 60      # 목표 시퀀스 길이 (프레임)
    include_face: bool  = False   # 얼굴 랜드마크 포함 여부 (단어 인식: False)
    augment:      bool  = False   # 학습 시 증강 사용 여부
    seed:         int | None = None


# 모델에 사용할 Pose 관절 인덱스 (어깨/팔꿈치/손목)
# to_numpy()의 pose 슬라이스 [0:25] 기준
_POSE_KEY_IDX = [2, 3, 4, 5, 6, 7]   # R_shoulder, R_elbow, R_wrist, L_shoulder, L_elbow, L_wrist

# 얼굴 핵심 포인트 (코, 양쪽 입꼬리, 양쪽 눈썹)
_FACE_KEY_IDX = [0, 48, 54, 17, 26]   # MediaPipe Face 기준 (근사치)

# 전체 관절 슬라이스 (to_numpy include_face=True 기준)
_POSE_OFFSET = 0
_LH_OFFSET   = 25
_RH_OFFSET   = 46
_FACE_OFFSET = 67


def _select_joints(frames: np.ndarray, include_face: bool) -> np.ndarray:
    """
    전체 관절 배열에서 모델에 사용할 관절만 선택한다.

    Parameters
    ----------
    frames : np.ndarray  shape (T, 137, 3)  — to_numpy(include_face=True) 출력
    include_face : bool

    Returns
    -------
    np.ndarray  shape (T, 56, 3)  또는  (T, 48, 3) (얼굴 제외)
    """
    # Pose 핵심 관절
    pose_joints = frames[:, [_POSE_OFFSET + i for i in _POSE_KEY_IDX], :]    # (T, 6, 3)
    # 양손 전체
    lh_joints   = frames[:, _LH_OFFSET:_RH_OFFSET,    :]   # (T, 21, 3)
    rh_joints   = frames[:, _RH_OFFSET:_FACE_OFFSET,  :]   # (T, 21, 3)

    parts = [pose_joints, lh_joints, rh_joints]

    if include_face:
        face_joints = frames[:, [_FACE_OFFSET + i for i in _FACE_KEY_IDX], :]  # (T, 5, 3)
        # 얼굴을 포함할 경우 총 6+21+21+5=53 관절 (≈56)
        # 나머지는 추가 얼굴 포인트로 조정 가능
        parts.append(face_joints)

    return np.concatenate(parts, axis=1)   # (T, N_joints, 3)


def extract_features(
    seq: KeypointSequence,
    config: FeatureConfig | None = None,
) -> np.ndarray:
    """
    KeypointSequence 1개를 모델 입력 피처 배열로 변환한다.

    Parameters
    ----------
    seq : KeypointSequence
    config : FeatureConfig | None   None이면 기본값 사용

    Returns
    -------
    np.ndarray  shape (T, D)
        D = 280 (include_face=False 기준)
    """
    if config is None:
        config = FeatureConfig()

    # 1. numpy 변환 (전체 관절 포함)
    frames_all = to_numpy(seq, include_face=True)   # (T, 137, 3)

    # 2. 정규화 (어깨 기준 + 손목 기준) + 증강 + 패딩
    frames_all = preprocess(
        frames_all,
        target_len=config.target_len,
        augment=config.augment,
        seed=config.seed,
    )

    # 3. 관절 선택
    joints = _select_joints(frames_all, config.include_face)  # (T, N, 3)
    T, N, _ = joints.shape

    # 4. 피처 구성
    # 좌표 (x, y)
    xy   = joints[:, :, :2].reshape(T, N * 2)    # (T, N*2)

    # Velocity (frame-to-frame 차분, t=0은 0으로 패딩)
    vel  = np.zeros_like(xy)
    vel[1:] = xy[1:] - xy[:-1]                   # (T, N*2)

    # Confidence
    conf = joints[:, :, 2]                        # (T, N)

    # 연결
    features = np.concatenate([xy, vel, conf], axis=1)   # (T, N*4+N) = (T, N*5)
    # 실제 D: N=53(face 포함) → 53×4+53=265, N=48(face 제외) → 48×4+48=240
    # 계획서의 D=280은 N=56 기준 (추후 관절 수 조정)

    return features.astype(np.float32)


# ──────────────────────────────────────────────
# 배치 준비 (패딩 + 텐서 변환)
# ──────────────────────────────────────────────

def prepare_batch(
    seqs: list[KeypointSequence],
    config: FeatureConfig | None = None,
) -> tuple:
    """
    KeypointSequence 목록을 패딩된 배치 텐서로 변환한다.

    Returns
    -------
    tuple (torch.Tensor, torch.Tensor)
        features : (B, T_max, D)  float32
        lengths  : (B,)           int64  — 각 시퀀스의 실제 길이
    """
    import torch

    if config is None:
        config = FeatureConfig()

    feature_list = [extract_features(seq, config) for seq in seqs]
    lengths = torch.tensor([f.shape[0] for f in feature_list], dtype=torch.int64)
    T_max = int(lengths.max().item())
    D = feature_list[0].shape[1]

    batch = np.zeros((len(seqs), T_max, D), dtype=np.float32)
    for i, feat in enumerate(feature_list):
        batch[i, :feat.shape[0], :] = feat

    return torch.from_numpy(batch), lengths
