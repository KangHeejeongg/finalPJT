"""
동영상 파일 → (T, 134) keypoint 시퀀스

MediaPipe Holistic으로 각 프레임의 랜드마크를 추출한 뒤
(134,) 벡터로 변환.

사용:
    from data_utils.video_to_keypoints import video_to_keypoints
    seq = video_to_keypoints("path/to/video.mp4")   # (T, 134) or None
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np

# MediaPipe 33pt → OpenPose 25pt 직접 인덱스 (dict 변환 없이 numpy 직접 접근)
# _POSE_MAP의 is_calc=False 항목을 (dst_idx, src_idx) 쌍으로 분리해 벡터 인덱싱에 사용
_DIRECT_DST = np.array([0, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24], dtype=np.intp)
_DIRECT_SRC = np.array([0, 12, 14, 16, 11, 13, 15, 24, 26, 28, 23, 25, 27, 5, 2, 8, 7, 31, 17, 29, 32, 18, 30], dtype=np.intp)
# is_calc=True: (dst, src_a, src_b)  Neck=(11+12)/2, MidHip=(23+24)/2
_CALC = ((1, 11, 12), (8, 23, 24))


def _landmarks_to_xy(landmark_list) -> np.ndarray:
    """MediaPipe LandmarkList → (N, 2) float32 (dict 변환 없이 직접 추출)"""
    return np.array([[lm.x, lm.y] for lm in landmark_list], dtype=np.float32)


def _frame_from_results(results) -> np.ndarray:
    """MediaPipe Holistic results → (134,) float32 (mirror_x=False 고정)"""
    pose_xy = np.zeros((25, 2), dtype=np.float32)
    if results.pose_landmarks:
        src = _landmarks_to_xy(results.pose_landmarks.landmark)  # (33, 2)
        pose_xy[_DIRECT_DST] = src[_DIRECT_SRC]
        for dst, a, b in _CALC:
            pose_xy[dst] = (src[a] + src[b]) * 0.5

    lhand_xy = (
        _landmarks_to_xy(results.left_hand_landmarks.landmark)
        if results.left_hand_landmarks else np.zeros((21, 2), dtype=np.float32)
    )
    rhand_xy = (
        _landmarks_to_xy(results.right_hand_landmarks.landmark)
        if results.right_hand_landmarks else np.zeros((21, 2), dtype=np.float32)
    )

    return np.concatenate([pose_xy, lhand_xy, rhand_xy], axis=0).flatten()  # (134,)


def video_to_keypoints(
    video_path: str | Path,
    *,
    model_complexity: int = 0,
    min_detection_confidence: float = 0.5,
    min_tracking_confidence:  float = 0.5,
    skip_empty: bool = True,
) -> Optional[np.ndarray]:
    """
    동영상 파일 → 어깨 기준 정규화된 (T, 134) float32.

    Args:
        video_path:                동영상 파일 경로 (.mp4 등)
        model_complexity:          MediaPipe 모델 복잡도 (0=빠름/1=기본/2=정확, 기본 0)
        min_detection_confidence:  초기 검출 임계값
        min_tracking_confidence:   추적 임계값
        skip_empty:                pose 미검출 프레임 건너뜀 (기본 True)

    Returns:
        (T, 134) float32  — normalize_sequence 적용 완료
        None              — 유효 프레임이 없을 경우
    """
    try:
        import cv2
    except ImportError as e:
        raise ImportError(f"pip install opencv-python  ({e})")

    # MediaPipe 버전별 import 분기
    # - 0.9.x / 0.10.x 초반: mp.solutions.holistic.Holistic
    # - 0.10.x 후반: solutions 패키지 자체 제거됨 → 하위 호환 버전 필요
    try:
        import mediapipe as mp
        Holistic = mp.solutions.holistic.Holistic
    except AttributeError:
        try:
            import mediapipe.solutions.holistic as _h
            Holistic = _h.Holistic
        except ImportError:
            raise ImportError(
                "설치된 mediapipe 버전이 Holistic을 지원하지 않습니다.\n"
                "  pip install 'mediapipe==0.10.9'\n"
                "Holistic은 mediapipe 0.10.x 중반 이후 제거됐습니다."
            )

    from core.data_utils.keypoint_loader import normalize_sequence

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise FileNotFoundError(f"영상 열기 실패: {video_path}")

    frames: list[np.ndarray] = []

    with Holistic(
        static_image_mode=False,
        model_complexity=model_complexity,
        min_detection_confidence=min_detection_confidence,
        min_tracking_confidence=min_tracking_confidence,
    ) as holistic:
        while True:
            ret, bgr = cap.read()
            if not ret:
                break

            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            results = holistic.process(rgb)

            if skip_empty and results.pose_landmarks is None:
                continue

            frames.append(_frame_from_results(results))

    cap.release()

    if not frames:
        return None

    seq = np.stack(frames, axis=0)          # (T, 134)
    return normalize_sequence(seq)          # 어깨 기준 정규화
