"""
AI Hub 데이터셋 통계 리포트 생성기.

PoC-A1 (keypoint 품질 검증) 수행 도구:
  - confidence 분포 확인 (통과 기준: 0.5↑ 비율 85% 이상)
  - 클래스별 클립 수 분포
  - 시퀀스 길이 분포

사용법:
    python -m data.dataset_stats --root data/raw --sample 30
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np


def confidence_stats(root: Path, sample_n: int = 30) -> dict:
    """
    키포인트 JSON 샘플에서 confidence 분포를 계산한다.

    Parameters
    ----------
    root : Path
        AI Hub 원본 루트 (keypoint_json/ 포함).
    sample_n : int
        분석할 클립 수.

    Returns
    -------
    dict
        {mean, std, above_0_5_ratio, min, max}
    """
    from shared.keypoint_schema import parse_aihub_json, to_numpy

    kp_dir = root / "keypoint_json"
    paths = sorted(kp_dir.glob("**/*.json"))[:sample_n]

    if not paths:
        raise FileNotFoundError(f"키포인트 JSON 없음: {kp_dir}")

    all_conf: list[float] = []

    for path in paths:
        try:
            seq = parse_aihub_json(path)
            arr = to_numpy(seq)          # (T, N, 3)
            conf = arr[:, :, 2].flatten()
            all_conf.extend(conf.tolist())
        except Exception as e:
            print(f"  [stats] 파싱 실패 {path.name}: {e}")

    conf_arr = np.array(all_conf)
    stats = {
        "n_clips":          len(paths),
        "n_samples":        len(conf_arr),
        "mean":             float(conf_arr.mean()),
        "std":              float(conf_arr.std()),
        "min":              float(conf_arr.min()),
        "max":              float(conf_arr.max()),
        "above_0_5_ratio":  float((conf_arr >= 0.5).mean()),
    }

    return stats


def class_distribution(root: Path) -> dict[str, int]:
    """글로스별 클립 수 딕셔너리를 반환."""
    from shared.keypoint_schema import parse_aihub_json

    kp_dir = root / "keypoint_json"
    dist: dict[str, int] = {}

    for path in kp_dir.glob("**/*.json"):
        try:
            seq = parse_aihub_json(path)
            dist[seq.gloss] = dist.get(seq.gloss, 0) + 1
        except Exception:
            pass

    return dist


def sequence_length_stats(root: Path, sample_n: int = 200) -> dict:
    """시퀀스 길이 분포 통계를 반환."""
    from shared.keypoint_schema import parse_aihub_json

    kp_dir = root / "keypoint_json"
    paths = sorted(kp_dir.glob("**/*.json"))[:sample_n]
    lengths = []

    for path in paths:
        try:
            seq = parse_aihub_json(path)
            lengths.append(seq.frame_count)
        except Exception:
            pass

    arr = np.array(lengths)
    return {
        "mean":   float(arr.mean()),
        "median": float(np.median(arr)),
        "min":    int(arr.min()),
        "max":    int(arr.max()),
        "p25":    float(np.percentile(arr, 25)),
        "p75":    float(np.percentile(arr, 75)),
    }


def print_report(root: Path, sample_n: int = 30) -> None:
    """전체 통계 리포트를 콘솔에 출력한다."""
    print("\n" + "="*60)
    print("  AI Hub 데이터셋 통계 리포트")
    print("="*60)

    print("\n[1] Confidence 분포 (PoC-A1 통과 기준: above_0.5 ≥ 85%)")
    stats = confidence_stats(root, sample_n)
    for k, v in stats.items():
        val = f"{v:.4f}" if isinstance(v, float) else v
        mark = " ✓" if k == "above_0_5_ratio" and v >= 0.85 else (
               " ✗ (기준 미달)" if k == "above_0_5_ratio" else "")
        print(f"  {k:<22}: {val}{mark}")

    print("\n[2] 시퀀스 길이 분포")
    len_stats = sequence_length_stats(root, sample_n * 5)
    for k, v in len_stats.items():
        print(f"  {k:<8}: {v:.1f}")

    print("\n[3] 클래스 분포 (상위 20개)")
    dist = class_distribution(root)
    top20 = sorted(dist.items(), key=lambda x: -x[1])[:20]
    for gloss, cnt in top20:
        print(f"  {gloss:<20} : {cnt}개")

    total_classes = len(dist)
    total_clips   = sum(dist.values())
    print(f"\n  총 글로스 수: {total_classes}, 총 클립 수: {total_clips}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI Hub 데이터셋 통계")
    parser.add_argument("--root",   type=Path, default=Path("data/raw"))
    parser.add_argument("--sample", type=int,  default=30,
                        help="confidence 분석에 사용할 클립 수")
    args = parser.parse_args()
    print_report(args.root, args.sample)
