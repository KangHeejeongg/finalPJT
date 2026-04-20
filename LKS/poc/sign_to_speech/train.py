"""
Sign-to-Speech 학습 스크립트

실행:
    python -m sign_to_speech.train
    python -m sign_to_speech.train --epochs 30 --batch_size 16
"""
import argparse
import time
from pathlib import Path

import torch
import torch.nn as nn
from torch.utils.data import DataLoader

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    CHECKPOINTS_DIR, EPOCHS, BATCH_SIZE, LR, GRAD_CLIP,
)
from sign_to_speech.dataset import SignDataset, get_or_build_vocab
from sign_to_speech.model import SignLSTM


def wer(pred_seqs, target_seqs):
    """Word Error Rate (글로스 시퀀스 기준)"""
    total_errors, total_words = 0, 0
    for pred, target in zip(pred_seqs, target_seqs):
        # 간단한 edit distance
        p, t = pred.split(), target.split()
        dp = list(range(len(t) + 1))
        for pi in p:
            new_dp = [dp[0] + 1]
            for ti, tj in enumerate(t):
                new_dp.append(min(dp[ti] + (pi != tj), dp[ti+1] + 1, new_dp[-1] + 1))
            dp = new_dp
        total_errors += dp[-1]
        total_words  += len(t)
    return total_errors / max(total_words, 1)


def ctc_greedy_decode(log_probs: torch.Tensor, vocab) -> list:
    """log_probs: (T, B, C) → list of gloss strings"""
    preds = log_probs.argmax(dim=-1).permute(1, 0)  # (B, T)
    results = []
    for seq in preds:
        tokens, prev = [], None
        for i in seq.tolist():
            if i != prev and i != 0:
                tokens.append(vocab.tokens[i])
            prev = i
        results.append(" ".join(tokens))
    return results


def train(args):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device}")

    vocab = get_or_build_vocab()
    train_ds = SignDataset("train", vocab=vocab)
    val_ds   = SignDataset("val",   vocab=vocab)

    train_loader = DataLoader(
        train_ds, batch_size=args.batch_size, shuffle=True,
        collate_fn=SignDataset.collate_fn, num_workers=0,
    )
    val_loader = DataLoader(
        val_ds, batch_size=args.batch_size, shuffle=False,
        collate_fn=SignDataset.collate_fn, num_workers=0,
    )

    model     = SignLSTM(vocab_size=len(vocab)).to(device)
    criterion = nn.CTCLoss(blank=0, zero_infinity=True)
    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, patience=5, factor=0.5, verbose=True,
    )

    CHECKPOINTS_DIR.mkdir(parents=True, exist_ok=True)
    best_val_loss = float("inf")

    for epoch in range(1, args.epochs + 1):
        # ── Train ──────────────────────────────────────────────
        model.train()
        train_loss = 0.0
        t0 = time.time()

        for kp, kp_lens, labels, label_lens in train_loader:
            kp         = kp.to(device)
            kp_lens    = kp_lens.to(device)
            labels     = labels.to(device)
            label_lens = label_lens.to(device)

            log_probs, _ = model(kp)   # (T, B, C)
            loss = criterion(log_probs, labels, kp_lens, label_lens)

            optimizer.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)
            optimizer.step()

            train_loss += loss.item()

        train_loss /= len(train_loader)

        # ── Validation ─────────────────────────────────────────
        model.eval()
        val_loss = 0.0
        pred_strs, tgt_strs = [], []

        with torch.no_grad():
            for kp, kp_lens, labels, label_lens in val_loader:
                kp         = kp.to(device)
                kp_lens    = kp_lens.to(device)
                labels     = labels.to(device)
                label_lens = label_lens.to(device)

                log_probs, _ = model(kp)
                loss = criterion(log_probs, labels, kp_lens, label_lens)
                val_loss += loss.item()

                preds = ctc_greedy_decode(log_probs, vocab)
                pred_strs.extend(preds)

                # target 복원
                offset = 0
                for ll in label_lens.tolist():
                    tgt = " ".join(vocab.tokens[i] for i in labels[offset:offset+ll].tolist())
                    tgt_strs.append(tgt)
                    offset += ll

        val_loss /= len(val_loader)
        val_wer   = wer(pred_strs, tgt_strs)
        scheduler.step(val_loss)

        elapsed = time.time() - t0
        print(
            f"Epoch {epoch:03d}/{args.epochs} | "
            f"train_loss={train_loss:.4f} | "
            f"val_loss={val_loss:.4f} | "
            f"WER={val_wer:.3f} | "
            f"{elapsed:.0f}s"
        )

        # Best 모델 저장
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            ckpt = CHECKPOINTS_DIR / "best.pt"
            torch.save({
                "epoch": epoch,
                "model": model.state_dict(),
                "vocab": vocab.tokens,
                "val_loss": val_loss,
                "val_wer": val_wer,
            }, ckpt)
            print(f"  ✓ Saved best checkpoint (val_loss={val_loss:.4f})")

        # 주기적 저장
        if epoch % 10 == 0:
            torch.save({
                "epoch": epoch,
                "model": model.state_dict(),
                "vocab": vocab.tokens,
            }, CHECKPOINTS_DIR / f"epoch_{epoch:03d}.pt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs",     type=int,   default=EPOCHS)
    parser.add_argument("--batch_size", type=int,   default=BATCH_SIZE)
    parser.add_argument("--lr",         type=float, default=LR)
    parser.add_argument("--grad_clip",  type=float, default=GRAD_CLIP)
    args = parser.parse_args()
    train(args)
