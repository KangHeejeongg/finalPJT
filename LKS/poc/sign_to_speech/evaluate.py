"""
Sign-to-Speech (CTC) 모델 평가

지표:
  WER  (Word Error Rate)   - 글로스 단위 오류율 (낮을수록 좋음)
  글로스 Precision / Recall / F1 (집합 기준)

실행:
    python -m sign_to_speech.evaluate                     # best.pt, val 전체
    python -m sign_to_speech.evaluate --ckpt checkpoints/epoch_050.pt
    python -m sign_to_speech.evaluate --n_sample 20       # 랜덤 샘플 20개 출력
    python -m sign_to_speech.evaluate --split train       # train set 평가
    python -m sign_to_speech.evaluate --n_sample 10 --pipeline  # 글로스→한국어까지
"""
import argparse
import csv
import random
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

import torch
from torch.utils.data import DataLoader

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    CHECKPOINTS_DIR, CACHE_DIR,
    TRAIN_CSV, VAL_CSV,
)
from sign_to_speech.dataset import Vocabulary
from sign_to_speech.model import SignLSTM
from sign_to_speech.train import CachedSignDataset, ctc_greedy_decode, wer


# ── 모델 로드 ─────────────────────────────────────────────────────────────────

def load_model(ckpt_path: Optional[Path] = None):
    if ckpt_path is None:
        ckpt_path = CHECKPOINTS_DIR / "best.pt"
    if not ckpt_path.exists():
        raise FileNotFoundError(f"체크포인트 없음: {ckpt_path}")

    ckpt  = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    vocab = Vocabulary()
    vocab.tokens = ckpt["vocab"]
    vocab.stoi   = {t: i for i, t in enumerate(vocab.tokens)}
    model = SignLSTM(vocab_size=len(vocab))
    model.load_state_dict(ckpt["model"])
    model.eval()

    saved_epoch    = ckpt.get("epoch", "?")
    saved_val_loss = ckpt.get("val_loss", float("nan"))
    saved_val_wer  = ckpt.get("val_wer",  float("nan"))
    print(f"[evaluate] 체크포인트: {ckpt_path.name}")
    print(f"  epoch={saved_epoch}  val_loss={saved_val_loss:.4f}  val_WER={saved_val_wer:.3f}")

    return model, vocab


# ── 지표 ─────────────────────────────────────────────────────────────────────

def gloss_f1(pred_seqs: List[str], tgt_seqs: List[str]) -> Tuple[float, float, float]:
    """집합 기준 Token-level Precision / Recall / F1"""
    p_sum = r_sum = f_sum = 0
    for pred, tgt in zip(pred_seqs, tgt_seqs):
        p_toks = set(pred.split())
        t_toks = set(tgt.split())
        if not p_toks and not t_toks:
            p_sum += 1; r_sum += 1; f_sum += 1
            continue
        tp = len(p_toks & t_toks)
        p  = tp / len(p_toks) if p_toks else 0.0
        r  = tp / len(t_toks) if t_toks else 0.0
        f  = 2 * p * r / (p + r) if (p + r) else 0.0
        p_sum += p; r_sum += r; f_sum += f
    n = max(len(pred_seqs), 1)
    return p_sum / n * 100, r_sum / n * 100, f_sum / n * 100


# ── 전체 평가 ─────────────────────────────────────────────────────────────────

@torch.no_grad()
def run_full_eval(
    model: SignLSTM,
    vocab: Vocabulary,
    split: str = "val",
    batch_size: int = 32,
    device: torch.device = torch.device("cpu"),
) -> Tuple[float, float, float, float, List[Tuple[str, str]]]:
    """
    Returns:
        wer_score, precision, recall, f1, [(pred_str, tgt_str), ...]
    """
    ds = CachedSignDataset(split, vocab)
    loader = DataLoader(
        ds, batch_size=batch_size, shuffle=False,
        collate_fn=CachedSignDataset.collate_fn, num_workers=0,
    )

    model.to(device)
    pred_strs: List[str] = []
    tgt_strs:  List[str] = []
    n = len(loader)

    t0 = time.time()
    for i, (kp, kp_lens, labels, label_lens) in enumerate(loader):
        kp = kp.to(device)

        log_probs, _ = model(kp)
        preds = ctc_greedy_decode(log_probs, vocab)
        pred_strs.extend(preds)

        offset = 0
        for ll in label_lens.tolist():
            tgt = " ".join(
                vocab.tokens[j]
                for j in labels[offset : offset + ll].tolist()
            )
            tgt_strs.append(tgt)
            offset += ll

        print(f"  [{i+1:3d}/{n}]", end="\r", flush=True)

    elapsed = time.time() - t0
    print(f"\n  평가 완료: {len(pred_strs)}개  ({elapsed:.1f}s)")

    wer_score           = wer(pred_strs, tgt_strs)
    prec, rec, f1       = gloss_f1(pred_strs, tgt_strs)
    pairs               = list(zip(pred_strs, tgt_strs))
    return wer_score, prec, rec, f1, pairs


# ── 랜덤 샘플 출력 ────────────────────────────────────────────────────────────

def print_samples(
    pairs: List[Tuple[str, str]],
    n: int = 10,
    pipeline: bool = False,
    seed: int = 42,
):
    """pred / tgt 비교 + 선택적으로 글로스→한국어 파이프라인 실행"""
    rng = random.Random(seed)
    samples = rng.sample(pairs, min(n, len(pairs)))

    if pipeline:
        from sign_to_speech.gloss_to_korean import gloss_to_korean

    print(f"\n{'─'*60}")
    print(f"랜덤 샘플 {len(samples)}개 (seed={seed})")
    print(f"{'─'*60}")

    correct = 0
    for idx, (pred, tgt) in enumerate(samples, 1):
        match = "O" if pred.strip() == tgt.strip() else "X"
        if pred.strip() == tgt.strip():
            correct += 1

        print(f"\n[{idx:02d}] {match}")
        print(f"  정답:   {tgt  or '(빈 시퀀스)'}")
        print(f"  예측:   {pred or '(빈 시퀀스)'}")

        # 겹치는 토큰 표시
        pred_set = set(pred.split())
        tgt_set  = set(tgt.split())
        hit  = pred_set & tgt_set
        miss = tgt_set  - pred_set
        extra = pred_set - tgt_set
        if hit   : print(f"  맞춤:   {' '.join(sorted(hit))}")
        if miss  : print(f"  놓침:   {' '.join(sorted(miss))}")
        if extra : print(f"  잉여:   {' '.join(sorted(extra))}")

        if pipeline and pred.strip():
            korean = gloss_to_korean(pred)
            print(f"  → 한국어: {korean}")

    print(f"\n{'─'*60}")
    print(f"완전 일치: {correct}/{len(samples)}")


# ── 메인 ─────────────────────────────────────────────────────────────────────

def evaluate(
    ckpt_path:  Optional[Path] = None,
    split:      str  = "val",
    batch_size: int  = 32,
    n_sample:   int  = 0,
    pipeline:   bool = False,
    seed:       int  = 42,
):
    if not CACHE_DIR.exists() or not any(CACHE_DIR.glob("*.npy")):
        print("[evaluate] 캐시 없음 → 먼저 실행하세요: python -m sign_to_speech.precache")
        return

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device}")

    model, vocab = load_model(ckpt_path)

    print(f"\n[전체 {split.upper()} 평가]")
    wer_score, prec, rec, f1, pairs = run_full_eval(
        model, vocab, split=split, batch_size=batch_size, device=device
    )

    print(f"\n{'='*40}")
    print(f"  WER        : {wer_score:.4f}  ({wer_score*100:.2f}%)")
    print(f"  Precision  : {prec:.2f}%")
    print(f"  Recall     : {rec:.2f}%")
    print(f"  F1         : {f1:.2f}%")
    print(f"  샘플 수    : {len(pairs)}")
    print(f"{'='*40}")

    if n_sample > 0:
        print_samples(pairs, n=n_sample, pipeline=pipeline, seed=seed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sign-to-Speech CTC 모델 평가")
    parser.add_argument("--ckpt",       type=Path, default=None,
                        help="체크포인트 경로 (기본: checkpoints/best.pt)")
    parser.add_argument("--split",      choices=["train", "val"], default="val")
    parser.add_argument("--batch_size", type=int, default=32)
    parser.add_argument("--n_sample",   type=int, default=10,
                        help="랜덤 샘플 출력 수 (0이면 생략)")
    parser.add_argument("--pipeline",   action="store_true",
                        help="예측 글로스 → 한국어까지 파이프라인 실행")
    parser.add_argument("--seed",       type=int, default=42)
    args = parser.parse_args()

    evaluate(
        ckpt_path  = args.ckpt,
        split      = args.split,
        batch_size = args.batch_size,
        n_sample   = args.n_sample,
        pipeline   = args.pipeline,
        seed       = args.seed,
    )
