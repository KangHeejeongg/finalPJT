"""
BiLSTM-CTC alternative for sign-to-gloss recognition.

This keeps the same training interface as the Conformer model:
- forward(x, lengths) -> (T, B, vocab), encoded
- classify_segments(encoded, segments) for optional token auxiliary loss
"""
from __future__ import annotations

from typing import Optional, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.nn.utils.rnn import pack_padded_sequence, pad_packed_sequence

from core.config import DROPOUT, KEYPOINT_DIM
from core.sign_to_speech.model import ctc_beam_decode, ctc_greedy_decode


class TemporalConvFrontEnd(nn.Module):
    def __init__(self, in_dim: int, hidden_dim: int, kernel_size: int, dropout: float):
        super().__init__()
        padding = kernel_size // 2
        self.net = nn.Sequential(
            nn.Conv1d(in_dim, hidden_dim, kernel_size=kernel_size, padding=padding),
            nn.GELU(),
            nn.Conv1d(hidden_dim, hidden_dim, kernel_size=kernel_size, padding=padding, groups=hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = x.transpose(1, 2)
        x = self.net(x)
        return x.transpose(1, 2)


class SignBiLSTMCTC(nn.Module):
    def __init__(
        self,
        vocab_size: int,
        proj_dim: int = 160,
        hidden_dim: int = 320,
        lstm_layers: int = 3,
        conv_kernel: int = 5,
        dropout: float = DROPOUT,
    ):
        super().__init__()
        self.input_proj = nn.Sequential(
            nn.Linear(KEYPOINT_DIM, proj_dim),
            nn.LayerNorm(proj_dim),
            nn.GELU(),
            nn.Dropout(dropout),
        )
        self.frontend = TemporalConvFrontEnd(proj_dim, proj_dim, kernel_size=conv_kernel, dropout=dropout)
        self.encoder = nn.LSTM(
            input_size=proj_dim,
            hidden_size=hidden_dim,
            num_layers=lstm_layers,
            dropout=(dropout if lstm_layers > 1 else 0.0),
            bidirectional=True,
            batch_first=True,
        )
        enc_dim = hidden_dim * 2
        self.output_norm = nn.LayerNorm(enc_dim)
        self.ctc_head = nn.Linear(enc_dim, vocab_size)
        self.token_head = nn.Linear(enc_dim, vocab_size)

    def encode(
        self,
        x: torch.Tensor,
        lengths: Optional[torch.Tensor] = None,
    ) -> torch.Tensor:
        x = self.input_proj(x)
        x = self.frontend(x)

        if lengths is not None:
            packed = pack_padded_sequence(
                x,
                lengths.detach().cpu(),
                batch_first=True,
                enforce_sorted=False,
            )
            packed_out, _ = self.encoder(packed)
            x, _ = pad_packed_sequence(packed_out, batch_first=True, total_length=x.size(1))
        else:
            x, _ = self.encoder(x)
        return self.output_norm(x)

    def forward(
        self,
        x: torch.Tensor,
        hidden: Optional[Tuple] = None,
        lengths: Optional[torch.Tensor] = None,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        del hidden
        encoded = self.encode(x, lengths=lengths)
        logits = self.ctc_head(encoded)
        log_probs = F.log_softmax(logits.float(), dim=-1)
        return log_probs.permute(1, 0, 2), encoded

    def classify_segments(self, encoded: torch.Tensor, segments: list[dict]) -> torch.Tensor:
        pooled = []
        for seg in segments:
            pooled.append(encoded[seg["batch_idx"], seg["start"] : seg["end"]].mean(dim=0))
        if not pooled:
            return encoded.new_zeros((0, self.token_head.out_features))
        return self.token_head(torch.stack(pooled, dim=0))


def build_sign_bilstm_model(
    vocab_size: int,
    proj_dim: int = 160,
    hidden_dim: int = 320,
    lstm_layers: int = 3,
    conv_kernel: int = 5,
    dropout: float = DROPOUT,
) -> SignBiLSTMCTC:
    return SignBiLSTMCTC(
        vocab_size=vocab_size,
        proj_dim=proj_dim,
        hidden_dim=hidden_dim,
        lstm_layers=lstm_layers,
        conv_kernel=conv_kernel,
        dropout=dropout,
    )


__all__ = [
    "SignBiLSTMCTC",
    "build_sign_bilstm_model",
    "ctc_greedy_decode",
    "ctc_beam_decode",
]
