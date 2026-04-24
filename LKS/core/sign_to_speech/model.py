"""
Lightweight Conformer-style CTC model for sign-to-gloss recognition.

Design goals:
- stronger temporal modeling than the previous BiLSTM baseline
- small enough to coexist with seq2seq / TTS / API runtime on Jetson Orin Nano
- support sentence-level CTC and token-level auxiliary supervision
"""
from typing import Optional, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F

from core.config import (
    DROPOUT,
    KEYPOINT_DIM,
    SIGN_CONV_KERNEL,
    SIGN_MODEL_DIM,
    SIGN_MODEL_FF_MULT,
    SIGN_MODEL_HEADS,
    SIGN_MODEL_LAYERS,
)


class FeedForwardModule(nn.Module):
    def __init__(self, dim: int, ff_mult: int, dropout: float):
        super().__init__()
        hidden = dim * ff_mult
        self.net = nn.Sequential(
            nn.LayerNorm(dim),
            nn.Linear(dim, hidden),
            nn.SiLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden, dim),
            nn.Dropout(dropout),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


class ConvModule(nn.Module):
    def __init__(self, dim: int, kernel_size: int, dropout: float):
        super().__init__()
        padding = kernel_size // 2
        self.layer_norm = nn.LayerNorm(dim)
        self.pointwise_in = nn.Conv1d(dim, dim * 2, kernel_size=1)
        self.depthwise = nn.Conv1d(
            dim,
            dim,
            kernel_size=kernel_size,
            padding=padding,
            groups=dim,
        )
        self.batch_norm = nn.BatchNorm1d(dim)
        self.pointwise_out = nn.Conv1d(dim, dim, kernel_size=1)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (B, T, C)
        x = self.layer_norm(x)
        x = x.transpose(1, 2)
        x = F.glu(self.pointwise_in(x), dim=1)
        x = self.depthwise(x)
        x = self.batch_norm(x)
        x = F.silu(x)
        x = self.pointwise_out(x)
        x = self.dropout(x)
        return x.transpose(1, 2)


class ConformerBlock(nn.Module):
    def __init__(self, dim: int, heads: int, ff_mult: int, kernel_size: int, dropout: float):
        super().__init__()
        self.ff1 = FeedForwardModule(dim, ff_mult, dropout)
        self.attn_norm = nn.LayerNorm(dim)
        self.attn = nn.MultiheadAttention(
            embed_dim=dim,
            num_heads=heads,
            dropout=dropout,
            batch_first=True,
        )
        self.attn_dropout = nn.Dropout(dropout)
        self.conv = ConvModule(dim, kernel_size, dropout)
        self.ff2 = FeedForwardModule(dim, ff_mult, dropout)
        self.final_norm = nn.LayerNorm(dim)

    def forward(self, x: torch.Tensor, key_padding_mask: Optional[torch.Tensor] = None) -> torch.Tensor:
        x = x + 0.5 * self.ff1(x)

        residual = x
        x_norm = self.attn_norm(x)
        attn_out, _ = self.attn(
            x_norm,
            x_norm,
            x_norm,
            key_padding_mask=key_padding_mask,
            need_weights=False,
        )
        x = residual + self.attn_dropout(attn_out)

        x = x + self.conv(x)
        x = x + 0.5 * self.ff2(x)
        return self.final_norm(x)


class SignConformerCTC(nn.Module):
    def __init__(self, vocab_size: int):
        super().__init__()
        dim = SIGN_MODEL_DIM
        self.input_proj = nn.Sequential(
            nn.Linear(KEYPOINT_DIM, dim),
            nn.LayerNorm(dim),
            nn.SiLU(),
            nn.Dropout(DROPOUT),
        )
        self.encoder = nn.ModuleList(
            [
                ConformerBlock(
                    dim=dim,
                    heads=SIGN_MODEL_HEADS,
                    ff_mult=SIGN_MODEL_FF_MULT,
                    kernel_size=SIGN_CONV_KERNEL,
                    dropout=DROPOUT,
                )
                for _ in range(SIGN_MODEL_LAYERS)
            ]
        )
        self.ctc_head = nn.Linear(dim, vocab_size)
        self.token_head = nn.Linear(dim, vocab_size)

    def encode(
        self,
        x: torch.Tensor,
        lengths: Optional[torch.Tensor] = None,
    ) -> torch.Tensor:
        x = self.input_proj(x)

        key_padding_mask = None
        if lengths is not None:
            max_t = x.size(1)
            key_padding_mask = torch.arange(max_t, device=x.device).unsqueeze(0) >= lengths.unsqueeze(1)

        for block in self.encoder:
            x = block(x, key_padding_mask=key_padding_mask)
        return x

    def forward(
        self,
        x: torch.Tensor,
        hidden: Optional[Tuple] = None,
        lengths: Optional[torch.Tensor] = None,
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        del hidden
        encoded = self.encode(x, lengths=lengths)
        logits = self.ctc_head(encoded)
        log_probs = F.log_softmax(logits, dim=-1)
        return log_probs.permute(1, 0, 2), encoded

    def classify_segments(self, encoded: torch.Tensor, segments: list[dict]) -> torch.Tensor:
        pooled = []
        for seg in segments:
            batch_idx = seg["batch_idx"]
            start = seg["start"]
            end = seg["end"]
            pooled.append(encoded[batch_idx, start:end].mean(dim=0))
        if not pooled:
            return encoded.new_zeros((0, self.token_head.out_features))
        pooled_tensor = torch.stack(pooled, dim=0)
        return self.token_head(pooled_tensor)


def build_sign_model(vocab_size: int) -> SignConformerCTC:
    return SignConformerCTC(vocab_size=vocab_size)


# Backward-compatible import name used across the repo.
SignLSTM = SignConformerCTC


class StreamingDecoder:
    """
    Stateless sliding-window decoder for webcam / chunked inference.
    """

    def __init__(
        self,
        model: SignConformerCTC,
        vocab,
        device: torch.device,
        window: int = 90,
        stride: int = 30,
    ):
        self.model = model.eval()
        self.vocab = vocab
        self.device = device
        self.window = window
        self.stride = stride
        self.buffer: list = []

    @torch.no_grad()
    def push(self, frame: "np.ndarray") -> Optional[str]:
        import numpy as np

        self.buffer.append(frame)
        if len(self.buffer) < self.window:
            return None

        chunk = np.stack(self.buffer[-self.window :], axis=0)
        x = torch.from_numpy(chunk).float().unsqueeze(0).to(self.device)
        lengths = torch.tensor([x.shape[1]], device=self.device)
        log_probs, _ = self.model(x, lengths=lengths)
        pred = log_probs.argmax(dim=-1).squeeze(1).tolist()
        glosses = self._ctc_decode(pred)
        self.buffer = self.buffer[self.stride :]
        return " ".join(glosses) if glosses else None

    def _ctc_decode(self, indices: list[int]) -> list[str]:
        result, prev = [], None
        for idx in indices:
            if idx != prev and idx != 0:
                result.append(self.vocab.tokens[idx])
            prev = idx
        return result

    def reset(self):
        self.buffer = []
