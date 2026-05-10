"""
Sign-to-Speech 학습용 PyTorch Dataset

Vocabulary 빌드 우선순위:
  1. word_db.json 키 기반 (clip이 실제 있는 글로스만) ← 통합 DB 구축 후
  2. fallback: NIA_SEN_train.csv 글로스 시퀀스 기반
  3. 말뭉치(malmoongchi) 글로스 추가

CSV row 포맷: (idx, video_name, gloss_sequence)
  ex) 0, NIA_SL_SEN1912_REAL01_F.mp4, 버스 곳 내리다 맞다

__getitem__ 반환:
  keypoints: (T, 134) float32 tensor
  labels:    [int, ...] 글로스 인덱스 (CTC target)
"""
import csv
import json
import zipfile
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
import torch
from torch.utils.data import Dataset

from core.config import (
    TRAIN_CSV, VAL_CSV,
    TRAIN_KEYPOINT_ZIP, VAL_KEYPOINT_ZIP,
    VOCAB_PATH, KEYPOINT_DIM, CACHE_DIR,
    KEYPOINT_ZIP_PREFIX, MALMOONGCHI_DIR,
    get_active_word_db_path,
)
from core.data_utils.keypoint_loader import load_video_keypoints
from core.data_utils.sequence_masking import apply_model_input_mask


class Vocabulary:
    BLANK = "<blank>"
    UNK   = "<unk>"

    def __init__(self):
        # blank 반드시 index 0 (PyTorch CTCLoss 기본값)
        self.tokens = [self.BLANK, self.UNK]
        self.stoi   = {self.BLANK: 0, self.UNK: 1}

    def build_from_word_db(self, db_path: Path):
        """word_db.json 키(clip 보유 글로스)로 vocab 구성. 통합 DB 기반."""
        with open(db_path, encoding="utf-8") as f:
            db = json.load(f)
        for g in sorted(db.keys()):
            g = g.strip()
            if g and g not in self.stoi:
                self.stoi[g] = len(self.tokens)
                self.tokens.append(g)

    def build_from_csv(self, csv_path: Path):
        """CSV 글로스 시퀀스 기반 vocab 구성. word_db 없을 때 fallback."""
        glosses: set = set()
        with open(csv_path, encoding="euc-kr") as f:
            for row in csv.reader(f):
                if len(row) >= 3 and row[2].strip():
                    for g in row[2].strip().split():
                        glosses.add(g)
        for g in sorted(glosses):
            if g not in self.stoi:
                self.stoi[g] = len(self.tokens)
                self.tokens.append(g)

    def build_from_malmoongchi(self, mal_dir: Path):
        """말뭉치 zip에서 gloss_id 추출해 vocab 추가. 괄호 disambiguation 제거 후 등록."""
        if not mal_dir.exists():
            return
        from core.data_utils.keypoint_loader import _normalize_malmoongchi_gloss
        glosses: set = set()
        zip_paths = sorted(mal_dir.glob("*.zip"))
        for zi, zip_path in enumerate(zip_paths, 1):
            try:
                with zipfile.ZipFile(zip_path) as zf:
                    members = [m for m in zf.namelist() if m.endswith(".json")]
                    print(f"[vocab] 말뭉치 {zi}/{len(zip_paths)} {zip_path.name} ({len(members)}개)...", flush=True)
                    for member in members:
                        payload = json.loads(zf.read(member).decode("utf-8-sig"))
                        sign_script = payload.get("sign_script") or {}
                        for g in sign_script.get("sign_gestures_strong") or []:
                            raw_id = str(g.get("gloss_id", "") or "").strip()
                            if raw_id:
                                glosses.add(_normalize_malmoongchi_gloss(raw_id))
            except Exception:
                continue
        for g in sorted(glosses):
            if g not in self.stoi:
                self.stoi[g] = len(self.tokens)
                self.tokens.append(g)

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

    def encode(self, glosses: List[str]) -> List[int]:
        return [self.stoi.get(g, self.stoi[self.UNK]) for g in glosses]

    def decode(self, indices: List[int]) -> List[str]:
        return [self.tokens[i] for i in indices if i not in (0, 1)]

    def __len__(self):
        return len(self.tokens)


def get_or_build_vocab(force: bool = False, skip_csv: bool = False) -> Vocabulary:
    """
    vocab.json 로드 또는 빌드.

    빌드 전략: word_db(있으면) + TRAIN_CSV + 말뭉치 합집합
      - word_db: Speech-to-Sign 클립 글로스
      - TRAIN_CSV: CTC 학습 정답 글로스 전체 (30k 기준)
      - malmoongchi: 말뭉치 gloss_id

    Args:
        force:    True면 기존 vocab.json 무시하고 무조건 재빌드
        skip_csv: True면 AIHUB TRAIN_CSV 글로스를 vocab에 포함하지 않음
                  (말뭉치 단독 학습 시 vocab 크기 최소화용)
    """
    word_db_path = get_active_word_db_path()

    # 재빌드 필요 여부 확인
    if not force and VOCAB_PATH.exists():
        if word_db_path.exists():
            if word_db_path.stat().st_mtime <= VOCAB_PATH.stat().st_mtime:
                return Vocabulary.load(VOCAB_PATH)
            print("[vocab] word_db 갱신 감지 → vocab 재빌드")
        else:
            return Vocabulary.load(VOCAB_PATH)

    vocab = Vocabulary()

    # 1) word_db 기반 (있으면, skip_csv와 무관하게 포함)
    if word_db_path.exists():
        vocab.build_from_word_db(word_db_path)
        print(f"[vocab] word_db({word_db_path.name}) 로드: {len(vocab)}개")

    # 2) TRAIN_CSV 글로스 추가 (skip_csv=True면 건너뜀)
    if not skip_csv:
        before = len(vocab)
        vocab.build_from_csv(TRAIN_CSV)
        added = len(vocab) - before
        if added:
            print(f"[vocab] CSV 추가: +{added}개 (word_db 미포함 글로스)")
    else:
        print("[vocab] AIHUB CSV 건너뜀 (--mal-only-vocab)")

    # 3) 말뭉치 글로스 추가
    if MALMOONGCHI_DIR.exists():
        before = len(vocab)
        vocab.build_from_malmoongchi(MALMOONGCHI_DIR)
        added = len(vocab) - before
        print(f"[vocab] 말뭉치 추가: +{added}개 글로스")

    vocab.save(VOCAB_PATH)
    print(f"[vocab] 빌드 완료: {len(vocab)}개 토큰 → {VOCAB_PATH}")
    return vocab


class SignDataset(Dataset):
    """
    문장 keypoint + CSV 글로스 레이블로 CTC 학습 Dataset.
    keypoint zip 경로에 따라 zip_inner_prefix를 자동으로 결정.
    """

    def __init__(
        self,
        split: str = "train",
        vocab: Optional[Vocabulary] = None,
        max_frames: int = 512,
    ):
        assert split in ("train", "val")
        self.split      = split
        self.max_frames = max_frames
        self.vocab      = vocab or get_or_build_vocab()

        csv_path      = TRAIN_CSV          if split == "train" else VAL_CSV
        self.zip_path = TRAIN_KEYPOINT_ZIP if split == "train" else VAL_KEYPOINT_ZIP
        self.zip_prefix = KEYPOINT_ZIP_PREFIX.get(str(self.zip_path), "")

        self.samples = self._load_csv(csv_path)
        print(f"[SignDataset] {split}: {len(self.samples)}개 샘플, vocab={len(self.vocab)}")

    def _load_csv(self, csv_path: Path) -> List[Tuple[str, List[int]]]:
        samples = []
        with open(csv_path, encoding="euc-kr") as f:
            reader = csv.reader(f)
            next(reader)  # header
            for row in reader:
                if len(row) < 3 or not row[2].strip():
                    continue
                video_name = row[1].replace(".mp4", "")
                glosses    = row[2].strip().split()
                label_ids  = self.vocab.encode(glosses)
                samples.append((video_name, label_ids))
        return samples

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, idx):
        video_name, label_ids = self.samples[idx]

        seq = load_video_keypoints(
            self.zip_path, video_name,
            zip_inner_prefix=self.zip_prefix,
            use_cache=True,
        )

        if seq is None:
            seq = np.zeros((1, KEYPOINT_DIM), dtype=np.float32)

        seq, _ = apply_model_input_mask(seq)
        if len(seq) > self.max_frames:
            seq = seq[:self.max_frames]

        return torch.from_numpy(seq), torch.tensor(label_ids, dtype=torch.long)

    @staticmethod
    def collate_fn(batch):
        kps, labels = zip(*batch)

        T_list = [k.shape[0] for k in kps]
        max_T  = max(T_list)
        B, D   = len(kps), kps[0].shape[1]
        kp_pad = torch.zeros(B, max_T, D)
        for i, (k, t) in enumerate(zip(kps, T_list)):
            kp_pad[i, :t] = k

        L_list    = [len(l) for l in labels]
        label_cat = torch.cat(labels)

        return (
            kp_pad,
            torch.tensor(T_list, dtype=torch.long),
            label_cat,
            torch.tensor(L_list, dtype=torch.long),
        )


class MalmoongchiSignDataset(Dataset):
    """
    말뭉치(malmoongchi) zip에서 frame keypoints + gloss 레이블로 CTC 학습 Dataset.

    CachedSignDataset.collate_fn과 호환되는 4-tuple 반환:
      (name, kp_tensor, label_tensor, segments=[])
    """

    VAL_RATIO = 0.1

    def __init__(
        self,
        vocab: Vocabulary,
        split: str = "train",   # "train" | "val" | "all"
        max_frames: int = 512,
        limit_files: Optional[int] = None,
        seed: int = 42,
        augment: bool = False,
    ):
        assert split in ("train", "val", "all")
        self.vocab = vocab
        self.split = split
        self.max_frames = max_frames
        self.samples: List[Tuple[str, Path, Path]] = []

        if augment and split == "train":
            from core.data_utils.augment import KeypointAugmentor
            self.augmentor = KeypointAugmentor(max_frames=max_frames)
        else:
            self.augmentor = None

        self._load_index(MALMOONGCHI_DIR, limit_files, seed)

        print(f"[MalmoongchiSignDataset/{split}] {len(self.samples)}개 샘플")

    def _load_index(self, mal_dir: Path, limit_files: Optional[int], seed: int):
        if not mal_dir.exists():
            return
        all_samples: List[Tuple[str, Path, Path]] = []
        missing_gloss = 0
        invalid = 0
        too_short = 0  # T < 2*U: CTC가 수렴하기 어려운 샘플
        for cache_npy in sorted(CACHE_DIR.glob("mal_*.npy")):
            stem = cache_npy.stem.replace("mal_", "", 1)
            cache_gloss = CACHE_DIR / f"mal_{stem}.json"
            if not cache_gloss.exists():
                missing_gloss += 1
                continue
            try:
                arr = np.load(cache_npy, mmap_mode="r")
                if arr.ndim != 2 or arr.shape[1] != KEYPOINT_DIM:
                    invalid += 1
                    continue
                glosses = json.loads(cache_gloss.read_text(encoding="utf-8"))
                n_labels = len(glosses) if isinstance(glosses, list) else 0
                if n_labels == 0 or arr.shape[0] < 2 * n_labels:
                    too_short += 1
                    continue
            except Exception:
                invalid += 1
                continue
            all_samples.append((stem, cache_npy, cache_gloss))
            if limit_files is not None and len(all_samples) >= limit_files:
                break
        if missing_gloss or invalid or too_short:
            print(
                f"[MalmoongchiSignDataset/{self.split}] filter: "
                f"valid={len(all_samples)} missing_gloss={missing_gloss} "
                f"invalid={invalid} too_short(T<2U)={too_short}"
            )

        # 파일명 기준 결정적 셔플 후 train/val 분리
        all_samples.sort(key=lambda x: x[0])
        import random as _random
        rng = _random.Random(seed)
        rng.shuffle(all_samples)

        n_val = max(1, int(len(all_samples) * self.VAL_RATIO))
        if self.split == "val":
            self.samples = all_samples[:n_val]
        elif self.split == "train":
            self.samples = all_samples[n_val:]
        else:
            self.samples = all_samples

        # 시퀀스 + 글로스 + 레이블 전부 RAM에 preload
        # → __getitem__에서 디스크 I/O, numpy 연산 제로화
        print(f"[MalmoongchiSignDataset/{self.split}] RAM preload 중... ({len(self.samples)}개)", flush=True)
        self._preloaded_names: List[str] = []
        self._preloaded_seqs: List[torch.Tensor] = []
        self._preloaded_labels: List[torch.Tensor] = []

        for stem, cache_npy, cache_gloss in self.samples:
            arr = np.load(cache_npy)
            glosses = json.loads(cache_gloss.read_text(encoding="utf-8"))
            # mask + truncate 미리 적용 (augment 없을 때)
            if self.augmentor is None:
                arr, _ = apply_model_input_mask(arr)
                if len(arr) > self.max_frames:
                    arr = arr[:self.max_frames]
            label_ids = self.vocab.encode(glosses)
            self._preloaded_names.append(stem)
            self._preloaded_seqs.append(torch.from_numpy(arr.copy()).float())
            self._preloaded_labels.append(torch.tensor(label_ids, dtype=torch.long))

        print(f"[MalmoongchiSignDataset/{self.split}] preload 완료", flush=True)

    def __len__(self):
        return len(self._preloaded_names)

    def __getitem__(self, idx):
        name = self._preloaded_names[idx]
        seq = self._preloaded_seqs[idx]
        label_ids = self._preloaded_labels[idx]

        if self.augmentor is not None:
            arr = seq.numpy()
            arr = self.augmentor(arr)
            arr, _ = apply_model_input_mask(arr)
            if len(arr) > self.max_frames:
                arr = arr[:self.max_frames]
            seq = torch.from_numpy(arr.copy()).float()

        return (name, seq, label_ids, [])
