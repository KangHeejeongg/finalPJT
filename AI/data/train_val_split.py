"""
학습/검증/테스트 분할 및 클래스 균형 샘플링.

AI Hub 데이터는 글로스별 클립 수가 불균형하므로
클래스 균형 샘플링을 통해 학습 안정성을 높인다.

사용법:
    python -m data.train_val_split --glosses 50 --output data/splits_50.json
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from collections import defaultdict


def build_splits(
    root: Path,
    n_glosses: int = 200,
    train_ratio: float = 0.8,
    val_ratio: float = 0.1,
    min_clips_per_gloss: int = 5,
    seed: int = 42,
) -> dict[str, list[str]]:
    """
    AI Hub 키포인트 디렉토리에서 글로스별로 클립을 모아
    train/val/test 분할 딕셔너리를 생성한다.

    Parameters
    ----------
    root : Path
        AI Hub 원본 루트.
    n_glosses : int
        사용할 글로스 수 (빈도 상위 N개 선택).
    train_ratio, val_ratio : float
        분할 비율. test = 1 - train - val.
    min_clips_per_gloss : int
        이보다 적은 클립을 가진 글로스는 제외.
    seed : int
        재현 가능한 분할을 위한 난수 시드.

    Returns
    -------
    dict
        {
          "glosses": [글로스 목록],
          "gloss_to_id": {글로스: 정수 레이블},
          "train": [clip_id, ...],
          "val":   [clip_id, ...],
          "test":  [clip_id, ...],
        }
    """
    from shared.keypoint_schema import parse_aihub_json

    rng = random.Random(seed)
    kp_dir = root / "keypoint_json"

    # 글로스별 클립 목록 수집
    gloss_to_clips: dict[str, list[str]] = defaultdict(list)
    for path in kp_dir.glob("**/*.json"):
        try:
            seq = parse_aihub_json(path)
            gloss_to_clips[seq.gloss].append(seq.clip_id)
        except Exception:
            pass

    # min_clips 필터 + 빈도 상위 N개 선택
    filtered = {
        g: clips
        for g, clips in gloss_to_clips.items()
        if len(clips) >= min_clips_per_gloss
    }
    top_glosses = sorted(filtered.keys(), key=lambda g: -len(filtered[g]))[:n_glosses]

    train_ids, val_ids, test_ids = [], [], []
    gloss_to_id = {g: i for i, g in enumerate(top_glosses)}

    for gloss in top_glosses:
        clips = filtered[gloss][:]
        rng.shuffle(clips)

        n = len(clips)
        n_train = max(1, int(n * train_ratio))
        n_val   = max(1, int(n * val_ratio))

        train_ids.extend(clips[:n_train])
        val_ids.extend(clips[n_train:n_train + n_val])
        test_ids.extend(clips[n_train + n_val:])

    print(f"  [split] 글로스={len(top_glosses)} | "
          f"train={len(train_ids)}, val={len(val_ids)}, test={len(test_ids)}")

    return {
        "glosses":     top_glosses,
        "gloss_to_id": gloss_to_id,
        "train":       train_ids,
        "val":         val_ids,
        "test":        test_ids,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="학습/검증/테스트 분할 생성")
    parser.add_argument("--root",    type=Path, default=Path("data/raw"))
    parser.add_argument("--glosses", type=int,  default=200, help="사용할 글로스 수")
    parser.add_argument("--output",  type=Path, default=Path("data/splits.json"))
    parser.add_argument("--seed",    type=int,  default=42)
    args = parser.parse_args()

    splits = build_splits(
        root=args.root,
        n_glosses=args.glosses,
        seed=args.seed,
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(splits, f, ensure_ascii=False, indent=2)

    print(f"  [split] 분할 파일 저장: {args.output}")
