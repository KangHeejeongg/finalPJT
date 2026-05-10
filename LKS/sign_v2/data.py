"""
데이터셋 & Vocabulary.

기존 192-dim 캐시(mal_*.npy)에서 face 슬라이스를 제거해 150-dim으로 변환.
shoulder normalization은 캐시에 이미 적용돼 있으므로 그대로 사용.
하체(MediaPipe 23~32번)만 추가로 제로 처리.
"""
import json
import random
from collections import Counter
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
import torch
from torch.utils.data import Dataset

from sign_v2.config import (
    V2_CACHE_DIR, VOCAB_PATH, DERIVED_DIR,
    FEAT_DIM, MAX_FRAMES,
)


# ── Vocabulary ────────────────────────────────────────────────────────────────

class Vocabulary:
    BLANK = "<blank>"
    UNK   = "<unk>"

    def __init__(self):
        self.tokens = [self.BLANK, self.UNK]
        self.stoi   = {self.BLANK: 0, self.UNK: 1}

    def add(self, gloss: str):
        if gloss not in self.stoi:
            self.stoi[gloss] = len(self.tokens)
            self.tokens.append(gloss)

    def encode(self, glosses: List[str]) -> List[int]:
        return [self.stoi.get(g, 1) for g in glosses]

    def decode(self, indices: List[int]) -> List[str]:
        return [self.tokens[i] for i in indices if i > 1]

    def __len__(self):
        return len(self.tokens)

    def save(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.tokens, f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: Path) -> "Vocabulary":
        with open(path, encoding="utf-8") as f:
            tokens = json.load(f)
        v = cls()
        v.tokens = tokens
        v.stoi   = {t: i for i, t in enumerate(tokens)}
        return v


TOP_K_GLOSSES_PATH = DERIVED_DIR / "vocab_v2_top_glosses.json"


def build_vocab(
    top_k: Optional[int] = None,
    cache_dir: Path = V2_CACHE_DIR,
    use_aihub: bool = True,
) -> Vocabulary:
    """
    캐시 gloss JSON에서 vocab 빌드.
    - v2_*.json  : 말뭉치
    - aihub_*.json: AIHUB (use_aihub=True일 때)
    top_k=None이면 전체, int면 빈도 상위 N개만 사용.
    선택된 글로스 목록을 TOP_K_GLOSSES_PATH에 저장.
    """
    counter: Counter = Counter()
    for gf in cache_dir.glob("v2_*.json"):
        try:
            counter.update(json.loads(gf.read_text(encoding="utf-8")))
        except Exception:
            continue
    mal_unique = len(counter)

    if use_aihub:
        for gf in cache_dir.glob("aihub_*.json"):
            try:
                counter.update(json.loads(gf.read_text(encoding="utf-8")))
            except Exception:
                continue
        print(f"[vocab] 말뭉치 고유: {mal_unique}개  AIHUB 추가 후: {len(counter)}개")
    else:
        print(f"[vocab] 말뭉치 고유: {mal_unique}개")

    vocab = Vocabulary()
    if top_k is None:
        selected = [g for g, _ in counter.most_common()]
        print(f"[vocab] 전체 빌드: {len(counter)}개")
    else:
        selected = [g for g, _ in counter.most_common(top_k)]
        min_freq = counter[counter.most_common(top_k)[-1][0]]
        print(f"[vocab] top-{top_k} 빌드 (min_freq={min_freq}회)")

    for g in sorted(selected):
        vocab.add(g)

    # 선택된 글로스 목록 저장 (blank, unk 제외)
    gloss_list = vocab.tokens[2:]
    TOP_K_GLOSSES_PATH.write_text(
        json.dumps(gloss_list, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[vocab] 완료: {len(vocab)}개 토큰 → {TOP_K_GLOSSES_PATH.name} 저장")
    return vocab


def get_vocab(
    top_k: Optional[int] = None,
    force: bool = False,
    use_aihub: bool = True,
) -> Vocabulary:
    if not force and VOCAB_PATH.exists():
        v = Vocabulary.load(VOCAB_PATH)
        print(f"[vocab] 로드: {len(v)}개 토큰")
        return v
    vocab = build_vocab(top_k, use_aihub=use_aihub)
    vocab.save(VOCAB_PATH)
    return vocab


# ── Feature extraction ────────────────────────────────────────────────────────

def extract_features(arr: np.ndarray) -> np.ndarray:
    """
    192-dim 캐시 → 150-dim (no face) 변환 + 하체 제로.

    입력:  (T, 192) — pose(66) + face(42) + lhand(42) + rhand(42)
    출력:  (T, 150) — pose(66) + lhand(42) + rhand(42)
    """
    pose  = arr[:, SRC_POSE_SLICE]   # (T, 66)
    lhand = arr[:, SRC_LHAND_SLICE]  # (T, 42)
    rhand = arr[:, SRC_RHAND_SLICE]  # (T, 42)
    seq = np.concatenate([pose, lhand, rhand], axis=1).astype(np.float32)

    # 하체 제로 (MediaPipe pose point 23~32 = dim 46~66)
    seq[:, LOWER_BODY_START * 2:] = 0.0
    return seq


# ── Dataset ───────────────────────────────────────────────────────────────────

class SignDataset(Dataset):
    """
    말뭉치(v2_*.npy) + AIHUB(aihub_*.npy) 통합 CTC 학습 Dataset.

    파일명 prefix로 소스 구분:
      v2_*    → 말뭉치 (150-dim, 직접 사용)
      aihub_* → AIHUB  (150-dim, 직접 사용)
    """

    VAL_RATIO = 0.1

    def __init__(
        self,
        vocab: Vocabulary,
        split: str = "train",
        top_k: Optional[int] = None,
        max_frames: int = MAX_FRAMES,
        seed: int = 42,
        use_aihub: bool = True,
        user_only: bool = False,
    ):
        assert split in ("train", "val")
        self.vocab      = vocab
        self.split      = split
        self.max_frames = max_frames
        self.top_k_set  = set(vocab.tokens[2:]) if top_k is not None else None

        self.user_only = user_only
        samples = self._load_all(seed, use_aihub, user_only)
        n_val   = max(1, int(len(samples) * self.VAL_RATIO))
        self.samples = samples[n_val:] if split == "train" else samples[:n_val]

        print(f"[SignDataset/{split}] {len(self.samples)}개 샘플")
        self._preload()

    def _load_one_source(self, pattern: str, label: str):
        samples = []
        skipped_oov = skipped_short = skipped_bad = 0
        for npy_path in sorted(V2_CACHE_DIR.glob(pattern)):
            gloss_path = V2_CACHE_DIR / (npy_path.stem + ".json")
            if not gloss_path.exists():
                continue
            try:
                arr = np.load(npy_path, mmap_mode="r")
                if arr.ndim != 2 or arr.shape[1] != FEAT_DIM:
                    skipped_bad += 1
                    continue
                glosses = json.loads(gloss_path.read_text(encoding="utf-8"))
                if not glosses:
                    skipped_bad += 1
                    continue
                if self.top_k_set is not None and not all(g in self.top_k_set for g in glosses):
                    skipped_oov += 1
                    continue
                if arr.shape[0] < 2 * len(glosses):
                    skipped_short += 1
                    continue
                samples.append((npy_path, glosses))
            except Exception:
                skipped_bad += 1
        print(f"  [{label}] {len(samples)}개  "
              f"(oov={skipped_oov} 짧음={skipped_short} 불량={skipped_bad})")
        return samples

    def _load_all(self, seed: int, use_aihub: bool, user_only: bool = False):
        print(f"[SignDataset] 데이터 로드 중...")
        if user_only:
            all_samples = self._load_one_source("user_*.npy", "사용자(only)")
        else:
            all_samples = self._load_one_source("v2_*.npy", "말뭉치")
            if use_aihub:
                all_samples += self._load_one_source("aihub_*.npy", "AIHUB")
            all_samples += self._load_one_source("user_*.npy", "사용자")
        print(f"[SignDataset] 합계: {len(all_samples)}개")

        rng = random.Random(seed)
        all_samples.sort(key=lambda x: x[0].stem)
        rng.shuffle(all_samples)
        return all_samples

    def _preload(self):
        print(f"[SignDataset/{self.split}] RAM preload 중...", flush=True)
        self._seqs:   List[torch.Tensor] = []
        self._labels: List[torch.Tensor] = []

        for npy_path, glosses in self.samples:
            arr = np.load(npy_path).astype(np.float32)
            seq = arr  # v2 캐시는 이미 150-dim, 정규화 완료
            if len(seq) > self.max_frames:
                seq = seq[:self.max_frames]
            label_ids = self.vocab.encode(glosses)
            self._seqs.append(torch.from_numpy(seq))
            self._labels.append(torch.tensor(label_ids, dtype=torch.long))

        print(f"[SignDataset/{self.split}] preload 완료", flush=True)

    def __len__(self):
        return len(self._seqs)

    def __getitem__(self, idx):
        return self._seqs[idx], self._labels[idx]

    @staticmethod
    def collate_fn(batch):
        seqs, labels = zip(*batch)
        lengths = [s.shape[0] for s in seqs]
        max_t   = max(lengths)
        feat_d  = seqs[0].shape[1]

        padded = torch.zeros(len(seqs), max_t, feat_d)
        for i, (s, t) in enumerate(zip(seqs, lengths)):
            padded[i, :t] = s

        label_cat  = torch.cat(labels)
        label_lens = torch.tensor([len(l) for l in labels], dtype=torch.long)
        input_lens = torch.tensor(lengths, dtype=torch.long)
        return padded, input_lens, label_cat, label_lens
