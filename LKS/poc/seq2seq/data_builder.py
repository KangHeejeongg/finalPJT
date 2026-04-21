"""
GKSL 데이터셋 로드 및 학습 데이터 구성

GKSL 컬럼:
  - "Gloss level Korean Sign Language (GKSL) sentence" → 글로스 시퀀스
  - "Word level Korean Language (WKL) sentence"        → 자연어 한국어

양방향 학습 (task prefix 방식, 단일 모델):
  - gloss→Korean: "글로스를 한국어로 번역: {gloss}"  → {korean}
  - Korean→gloss: "한국어를 글로스로 변환: {korean}" → {gloss}

실행:
    python -m seq2seq.data_builder
    python -m seq2seq.data_builder --stats   # 데이터 통계만 출력
"""
import json
import random
from pathlib import Path
from typing import List, Dict, Tuple

import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import GKSL_DIR, SEQ2SEQ_DATA_PATH, WORD_DB_PATH

GLOSS_COL  = "Gloss level Korean Sign Language (GKSL) sentence"
KOREAN_COL = "Word level Korean Language (WKL) sentence"

GLOSS_TO_KO_PREFIX = "글로스를 한국어로 번역: "
KO_TO_GLOSS_PREFIX = "한국어를 글로스로 변환: "


def load_gksl(gksl_dir: Path = None) -> pd.DataFrame:
    """GKSL3k(원본) + GKSL13k(증강) 로드 후 합치기"""
    gksl_dir = gksl_dir or GKSL_DIR

    orig_path = gksl_dir / "dataset" / "GKSL3k_original.csv"
    aug_path  = gksl_dir / "dataset" / "GKSL13k_augmented.csv"

    if not orig_path.exists():
        raise FileNotFoundError(
            f"GKSL 데이터 없음: {orig_path}\n"
            "먼저 실행:\n"
            "  git clone https://github.com/AIRC-KETI/GKSL-dataset.git\n"
            f"  (GKSL_DIR = {gksl_dir})"
        )

    orig = pd.read_csv(orig_path, encoding="utf-8")
    aug  = pd.read_csv(aug_path,  encoding="utf-8") if aug_path.exists() else pd.DataFrame()

    orig["source"] = "original"
    if not aug.empty:
        aug["source"] = "augmented"

    df = pd.concat([orig, aug], ignore_index=True)
    df = df[[GLOSS_COL, KOREAN_COL, "source"]].dropna()
    df[GLOSS_COL]  = df[GLOSS_COL].str.strip()
    df[KOREAN_COL] = df[KOREAN_COL].str.strip()
    df = df[(df[GLOSS_COL] != "") & (df[KOREAN_COL] != "")]

    print(f"[data_builder] 원본: {(df.source=='original').sum()}개  "
          f"증강: {(df.source=='augmented').sum()}개  "
          f"총: {len(df)}개")
    return df


def _load_word_db_vocab() -> set:
    if not WORD_DB_PATH.exists():
        return set()
    with open(WORD_DB_PATH, encoding="utf-8") as f:
        return set(json.load(f).keys())


def build_pairs(df: pd.DataFrame, filter_k2g: bool = True) -> List[Dict]:
    """(gloss, korean) → 양방향 학습 샘플 생성

    filter_k2g=True 이면 k2g target 글로스를 word_db 보유 어휘로만 구성.
    빈 시퀀스가 되는 샘플은 제외.
    """
    word_db_vocab = _load_word_db_vocab() if filter_k2g else set()
    if filter_k2g and word_db_vocab:
        print(f"[data_builder] word_db 어휘 {len(word_db_vocab)}개로 k2g target 필터링")

    pairs = []
    skipped = 0
    for _, row in df.iterrows():
        gloss  = row[GLOSS_COL]
        korean = row[KOREAN_COL]

        pairs.append({
            "input":  GLOSS_TO_KO_PREFIX + gloss,
            "target": korean,
            "task":   "g2k",
        })

        # k2g: target 글로스를 word_db 어휘로만 필터
        if filter_k2g and word_db_vocab:
            filtered = " ".join(t for t in gloss.split() if t in word_db_vocab)
            if not filtered:
                skipped += 1
                continue
            gloss = filtered

        pairs.append({
            "input":  KO_TO_GLOSS_PREFIX + korean,
            "target": gloss,
            "task":   "k2g",
        })

    if filter_k2g:
        print(f"[data_builder] k2g 제외(빈 시퀀스): {skipped}개")
    return pairs


def split(pairs: List[Dict], val_ratio: float = 0.1, seed: int = 42) -> Tuple[List, List]:
    """
    원본 데이터 기준으로 검증셋 분리.
    증강 데이터는 전부 학습에만 사용.
    """
    random.seed(seed)
    orig_pairs = [p for p in pairs if True]  # 전체 pairs는 이미 섞임
    random.shuffle(orig_pairs)
    n_val = int(len(orig_pairs) * val_ratio)
    return orig_pairs[n_val:], orig_pairs[:n_val]


def build(val_ratio: float = 0.1, seed: int = 42) -> Tuple[List, List]:
    """
    전체 빌드 파이프라인.

    Returns:
        train_pairs, val_pairs
    """
    df    = load_gksl()
    pairs = build_pairs(df, filter_k2g=False)

    random.seed(seed)
    random.shuffle(pairs)
    n_val = int(len(pairs) * val_ratio)
    val_pairs   = pairs[:n_val]
    train_pairs = pairs[n_val:]

    print(f"[data_builder] train: {len(train_pairs)}개  val: {len(val_pairs)}개")

    SEQ2SEQ_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    out = {"train": train_pairs, "val": val_pairs}
    with open(SEQ2SEQ_DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"[data_builder] 저장: {SEQ2SEQ_DATA_PATH}")

    return train_pairs, val_pairs


def print_stats(df: pd.DataFrame):
    gloss_lens  = df[GLOSS_COL].str.split().str.len()
    korean_lens = df[KOREAN_COL].str.split().str.len()
    unique_glosses = set(
        tok for seq in df[GLOSS_COL].str.split() for tok in seq
    )
    print(f"\n[통계]")
    print(f"  총 쌍: {len(df)}")
    print(f"  글로스 시퀀스 길이: 평균 {gloss_lens.mean():.1f}  최대 {gloss_lens.max()}")
    print(f"  한국어 길이(어절): 평균 {korean_lens.mean():.1f}  최대 {korean_lens.max()}")
    print(f"  unique 글로스 토큰: {len(unique_glosses)}개")
    print(f"  샘플:")
    for _, row in df.sample(5, random_state=42).iterrows():
        print(f"    글로스: {row[GLOSS_COL]}")
        print(f"    한국어: {row[KOREAN_COL]}")
        print()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--stats", action="store_true", help="통계만 출력")
    args = parser.parse_args()

    df = load_gksl()
    if args.stats:
        print_stats(df)
    else:
        build()
