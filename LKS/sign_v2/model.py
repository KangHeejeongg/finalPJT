"""
BiLSTM CTC 모델.

Input:  (B, T, FEAT_DIM)
Output: log-probs (T, B, vocab_size) for CTC
"""
from typing import List

import torch
import torch.nn as nn

from sign_v2.config import FEAT_DIM, HIDDEN_DIM, NUM_LAYERS, DROPOUT


class SignBiLSTM(nn.Module):
    def __init__(self, vocab_size: int):
        super().__init__()
        self.input_proj = nn.Linear(FEAT_DIM, HIDDEN_DIM)
        self.lstm = nn.LSTM(
            input_size=HIDDEN_DIM,
            hidden_size=HIDDEN_DIM,
            num_layers=NUM_LAYERS,
            batch_first=True,
            bidirectional=True,
            dropout=DROPOUT if NUM_LAYERS > 1 else 0.0,
        )
        self.norm    = nn.LayerNorm(HIDDEN_DIM * 2)
        self.dropout = nn.Dropout(DROPOUT)
        self.ctc_head = nn.Linear(HIDDEN_DIM * 2, vocab_size)

    def forward(self, x: torch.Tensor, lengths: torch.Tensor):
        # x: (B, T, FEAT_DIM)
        x = self.input_proj(x)                    # (B, T, H)
        packed = nn.utils.rnn.pack_padded_sequence(
            x, lengths.cpu(), batch_first=True, enforce_sorted=False
        )
        out, _ = self.lstm(packed)
        out, _ = nn.utils.rnn.pad_packed_sequence(out, batch_first=True)  # (B, T, 2H)
        out = self.dropout(self.norm(out))
        logits = self.ctc_head(out)               # (B, T, vocab_size)
        log_probs = logits.log_softmax(dim=-1)
        return log_probs.permute(1, 0, 2)         # (T, B, vocab_size) for CTCLoss


def build_model(vocab_size: int) -> SignBiLSTM:
    return SignBiLSTM(vocab_size)


# ── Greedy CTC decode ─────────────────────────────────────────────────────────

def ctc_greedy_decode(log_probs: torch.Tensor, vocab) -> List[str]:
    """log_probs: (T, B, V) → 배치별 글로스 문자열 리스트."""
    pred = log_probs.argmax(dim=-1).permute(1, 0)  # (B, T)
    results = []
    for seq in pred:
        tokens = []
        prev = -1
        for idx in seq.tolist():
            if idx != prev and idx > 1:   # 0=blank, 1=unk
                tokens.append(vocab.tokens[idx])
            prev = idx
        results.append(" ".join(tokens))
    return results


def wer(preds: list, targets: list) -> float:
    total_err = total_words = 0
    for p, t in zip(preds, targets):
        p_tok, t_tok = p.split(), t.split()
        dp = list(range(len(t_tok) + 1))
        for pi in p_tok:
            new = [dp[0] + 1]
            for j, tj in enumerate(t_tok):
                new.append(min(dp[j] + (pi != tj), dp[j+1] + 1, new[-1] + 1))
            dp = new
        total_err   += dp[-1]
        total_words += len(t_tok)
    return total_err / max(total_words, 1)


