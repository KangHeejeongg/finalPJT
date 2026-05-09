"""
말뭉치 캐시(.npy)에 어깨 기준 정규화 적용.

어깨 중심을 (0,0), 어깨 폭을 1로 정규화해서 덮어씀.
학습과 추론 모두 동일한 정규화를 적용해야 함.

Usage:
    python -m sign_to_speech.normalize_mal_cache
    python -m sign_to_speech.normalize_mal_cache --dry_run   # 실제 저장 안 함
"""
from __future__ import annotations

import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from core.config import CACHE_DIR

MP_LSHOULDER = 11
MP_RSHOULDER = 12


def shoulder_normalize(seq: np.ndarray) -> np.ndarray:
    """
    어깨 중심 = (0,0), 어깨 폭 = 1 기준으로 정규화.
    1) raw 좌표를 [0,1] 클리핑 (프레임 밖 MediaPipe 추정값 제거)
    2) 어깨 기준 정규화
    """
    # 프레임 밖 좌표 제거 → AIHub와 동일한 [0,1] 입력 가정
    out = np.clip(seq, 0.0, 1.0).astype(np.float32)

    lshoulder_x = out[:, MP_LSHOULDER * 2]
    lshoulder_y = out[:, MP_LSHOULDER * 2 + 1]
    rshoulder_x = out[:, MP_RSHOULDER * 2]
    rshoulder_y = out[:, MP_RSHOULDER * 2 + 1]

    center_x = (lshoulder_x + rshoulder_x) / 2.0
    center_y = (lshoulder_y + rshoulder_y) / 2.0
    shoulder_w = np.sqrt((rshoulder_x - lshoulder_x) ** 2 + (rshoulder_y - lshoulder_y) ** 2)
    shoulder_w = np.maximum(shoulder_w, 0.05)  # 미검출 프레임 방어

    out[:, 0::2] = (out[:, 0::2] - center_x[:, None]) / shoulder_w[:, None]
    out[:, 1::2] = (out[:, 1::2] - center_y[:, None]) / shoulder_w[:, None]

    return out.astype(np.float32)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry_run", action="store_true", help="저장하지 않고 통계만 출력")
    parser.add_argument("--cache_dir", type=Path, default=CACHE_DIR)
    args = parser.parse_args()

    npy_files = sorted(args.cache_dir.glob("mal_*.npy"))
    print(f"대상 파일: {len(npy_files)}개")
    if not npy_files:
        print("말뭉치 캐시 없음")
        return

    # 샘플 통계 출력 (before/after)
    sample = np.load(npy_files[0])
    normed = shoulder_normalize(sample)
    print(f"\n[샘플 통계 before] mean={sample.mean():.3f}  std={sample.std():.3f}  "
          f"range=[{sample.min():.3f}, {sample.max():.3f}]")
    print(f"[샘플 통계 after]  mean={normed.mean():.3f}  std={normed.std():.3f}  "
          f"range=[{normed.min():.3f}, {normed.max():.3f}]")

    if args.dry_run:
        print("\n[dry_run] 저장 안 함")
        return

    print(f"\n정규화 적용 중...")
    errors = 0
    for i, f in enumerate(npy_files, 1):
        try:
            arr = np.load(f)
            arr = shoulder_normalize(arr)
            np.save(f, arr)
        except Exception as e:
            print(f"  [ERR] {f.name}: {e}")
            errors += 1
        if i % 1000 == 0:
            print(f"  {i}/{len(npy_files)}", flush=True)

    print(f"\n완료: {len(npy_files) - errors}개 정규화  (오류: {errors}개)")


if __name__ == "__main__":
    main()
