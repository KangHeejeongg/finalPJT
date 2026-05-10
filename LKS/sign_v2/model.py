"""
sign_v2 모델 모음.

  SignBiLSTM    — BiLSTM CTC (경량, 빠름)
  SignConformer — Conformer CTC (수어 인식 SOTA 구조)

공통 인터페이스:
  log_probs = model(x, lengths)   # (T, B, V), for CTCLoss
"""
from typing import List

import torch
import torch.nn as nn

from sign_v2.config import (
    FEAT_DIM, DROPOUT,
    HIDDEN_DIM, NUM_LAYERS,
    CONF_DIM, CONF_LAYERS, CONF_HEADS, CONF_FF_MULT, CONF_CONV_KERNEL,
)


# ─────────────────────────────────────────────────────────────────────────────
# BiLSTM CTC
# ─────────────────────────────────────────────────────────────────────────────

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
        self.norm     = nn.LayerNorm(HIDDEN_DIM * 2)
        self.drop     = nn.Dropout(DROPOUT)
        self.ctc_head = nn.Linear(HIDDEN_DIM * 2, vocab_size)

    def forward(self, x: torch.Tensor, lengths: torch.Tensor):
        x = self.input_proj(x)
        packed = nn.utils.rnn.pack_padded_sequence(
            x, lengths.cpu(), batch_first=True, enforce_sorted=False
        )
        out, _ = self.lstm(packed)
        out, _ = nn.utils.rnn.pad_packed_sequence(out, batch_first=True)
        out = self.drop(self.norm(out))
        return self.ctc_head(out).log_softmax(-1).permute(1, 0, 2)


# ─────────────────────────────────────────────────────────────────────────────
# Conformer CTC
# ─────────────────────────────────────────────────────────────────────────────

class _FeedForward(nn.Module):
    def __init__(self, dim: int, mult: int, dropout: float):
        super().__init__()
        self.net = nn.Sequential(
            nn.LayerNorm(dim),
            nn.Linear(dim, dim * mult),
            nn.SiLU(),
            nn.Dropout(dropout),
            nn.Linear(dim * mult, dim),
            nn.Dropout(dropout),
        )

    def forward(self, x):
        return self.net(x)


class _MultiHeadSelfAttention(nn.Module):
    def __init__(self, dim: int, heads: int, dropout: float):
        super().__init__()
        self.norm  = nn.LayerNorm(dim)
        self.attn  = nn.MultiheadAttention(dim, heads, dropout=dropout, batch_first=True)
        self.drop  = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor, key_padding_mask=None):
        r = self.norm(x)
        r, _ = self.attn(r, r, r, key_padding_mask=key_padding_mask)
        return self.drop(r)


class _ConvModule(nn.Module):
    def __init__(self, dim: int, kernel: int, dropout: float):
        super().__init__()
        assert kernel % 2 == 1, "kernel must be odd"
        self.norm    = nn.LayerNorm(dim)
        self.pw1     = nn.Conv1d(dim, dim * 2, 1)          # pointwise expand
        self.gate    = nn.GLU(dim=1)                        # dim * 2 → dim
        self.dw      = nn.Conv1d(dim, dim, kernel,
                                 padding=kernel // 2, groups=dim)
        self.bn      = nn.BatchNorm1d(dim)
        self.act     = nn.SiLU()
        self.pw2     = nn.Conv1d(dim, dim, 1)              # pointwise contract
        self.drop    = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor):
        # x: (B, T, D)
        r = self.norm(x).transpose(1, 2)   # (B, D, T)
        r = self.gate(self.pw1(r))          # (B, D, T)
        r = self.act(self.bn(self.dw(r)))
        r = self.drop(self.pw2(r))
        return r.transpose(1, 2)            # (B, T, D)


class _ConformerBlock(nn.Module):
    def __init__(self, dim: int, heads: int, ff_mult: int,
                 conv_kernel: int, dropout: float):
        super().__init__()
        self.ff1  = _FeedForward(dim, ff_mult, dropout)
        self.attn = _MultiHeadSelfAttention(dim, heads, dropout)
        self.conv = _ConvModule(dim, conv_kernel, dropout)
        self.ff2  = _FeedForward(dim, ff_mult, dropout)
        self.norm = nn.LayerNorm(dim)

    def forward(self, x: torch.Tensor, key_padding_mask=None):
        x = x + 0.5 * self.ff1(x)
        x = x + self.attn(x, key_padding_mask=key_padding_mask)
        x = x + self.conv(x)
        x = x + 0.5 * self.ff2(x)
        return self.norm(x)


class SignConformer(nn.Module):
    def __init__(self, vocab_size: int):
        super().__init__()
        self.input_proj = nn.Linear(FEAT_DIM, CONF_DIM)
        self.blocks = nn.ModuleList([
            _ConformerBlock(CONF_DIM, CONF_HEADS, CONF_FF_MULT,
                            CONF_CONV_KERNEL, DROPOUT)
            for _ in range(CONF_LAYERS)
        ])
        self.ctc_head = nn.Linear(CONF_DIM, vocab_size)

    def forward(self, x: torch.Tensor, lengths: torch.Tensor):
        # x: (B, T, FEAT_DIM)
        x = self.input_proj(x)                    # (B, T, D)

        # padding mask: True = 패딩 위치 (attention에서 무시)
        _, T, _ = x.shape
        mask = torch.arange(T, device=x.device).unsqueeze(0) >= lengths.unsqueeze(1)

        for block in self.blocks:
            x = block(x, key_padding_mask=mask)

        return self.ctc_head(x).log_softmax(-1).permute(1, 0, 2)  # (T, B, V)


# ─────────────────────────────────────────────────────────────────────────────
# 팩토리
# ─────────────────────────────────────────────────────────────────────────────

def build_model(vocab_size: int, arch: str = "conformer"):
    if arch == "bilstm":
        return SignBiLSTM(vocab_size)
    elif arch == "conformer":
        return SignConformer(vocab_size)
    else:
        raise ValueError(f"알 수 없는 arch: {arch}")


# ─────────────────────────────────────────────────────────────────────────────
# 디코더 & 메트릭
# ─────────────────────────────────────────────────────────────────────────────

def ctc_greedy_decode(log_probs: torch.Tensor, vocab) -> List[str]:
    """log_probs: (T, B, V) → 배치별 글로스 문자열."""
    pred = log_probs.argmax(dim=-1).permute(1, 0)   # (B, T)
    results = []
    for seq in pred:
        tokens, prev = [], -1
        for idx in seq.tolist():
            if idx != prev and idx > 1:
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
