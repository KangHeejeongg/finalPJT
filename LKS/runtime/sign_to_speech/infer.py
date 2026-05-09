"""
Sign-to-Speech 추론

입력: numpy keypoint (T, 134)  ← 영상→keypoint 변환은 별도 모듈 담당
출력: 글로스 시퀀스 → 한국어 텍스트 → 음성 파일

실행:
    # 프레임별 keypoint JSON 파일들이 있는 폴더
    python -m sign_to_speech.infer --json_dir path/to/frame_jsons/

    # 단일 JSON (프레임 배열 또는 단일 프레임)
    python -m sign_to_speech.infer --json path/to/keypoints.json

    # TTS 없이
    python -m sign_to_speech.infer --json_dir path/to/frame_jsons/ --no_tts
"""
import argparse
import tempfile
from pathlib import Path
from typing import Optional

import numpy as np
import torch

from core.config import CHECKPOINTS_DIR
from core.sign_to_speech.dataset import Vocabulary
from core.sign_to_speech.model import build_sign_model, ctc_greedy_decode
from runtime.sign_to_speech.gloss_to_korean import gloss_to_korean
from runtime.sign_to_speech.tts import speak
from core.data_utils.keypoint_loader import parse_frame, normalize_sequence
from core.data_utils.distribution_alignment import align_sequence_to_distribution, sample_cache_distribution_stats
from core.data_utils.sequence_masking import apply_model_input_mask
from core.data_utils.signer_keypoints_loader import load_signer_keypoints_payload

_MODEL_CACHE: dict[tuple[str, str], tuple[torch.nn.Module, Vocabulary]] = {}


def get_runtime_device() -> torch.device:
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def get_runtime_device_info() -> dict:
    device = get_runtime_device()
    info = {
        "device": device.type,
        "use_fp16": device.type == "cuda",
        "gpu_name": None,
    }
    if device.type == "cuda":
        props = torch.cuda.get_device_properties(0)
        info["gpu_name"] = props.name
        info["vram_gb"] = round(props.total_memory / (1024 ** 3), 2)
    else:
        info["vram_gb"] = 0.0
    return info


def load_model(ckpt_path: Optional[Path] = None):
    if ckpt_path is None:
        ckpt_path = CHECKPOINTS_DIR / "best.pt"
    ckpt_path = ckpt_path.resolve()
    device = get_runtime_device()
    cache_key = (str(ckpt_path), device.type)
    cached = _MODEL_CACHE.get(cache_key)
    if cached is not None:
        return cached

    ckpt  = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    vocab = Vocabulary()
    vocab.tokens = ckpt["vocab"]
    vocab.stoi   = {t: i for i, t in enumerate(vocab.tokens)}
    model = build_sign_model(vocab_size=len(vocab))
    model.load_state_dict(ckpt["model"])
    model.to(device).eval()
    _MODEL_CACHE[cache_key] = (model, vocab)
    print(f"[sign_to_speech] CTC model ready on {device}")
    return model, vocab


def ctc_decode(log_probs: torch.Tensor, vocab) -> str:
    """
    Backward-compatible single-item decoder used by older runtime / POC code.
    """
    decoded = ctc_greedy_decode(log_probs, vocab)
    return decoded[0] if decoded else ""


@torch.no_grad()
def run_model(model: torch.nn.Module, x: torch.Tensor, lengths: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    use_amp = x.device.type == "cuda"
    with torch.autocast(device_type=x.device.type, dtype=torch.float16, enabled=use_amp):
        return model(x, lengths=lengths)


@torch.no_grad()
def infer(
    keypoints:    np.ndarray,
    ckpt_path:    Optional[Path] = None,
    do_tts:       bool = True,
    output_audio: Optional[Path] = None,
) -> dict:
    """
    Args:
        keypoints: (T, 134) float32  ← 외부에서 추출해서 넘겨줌

    Returns:
        {"gloss": "버스 곳 내리다", "korean": "...", "audio": Path or None}
    """
    model, vocab = load_model(ckpt_path)
    device = next(model.parameters()).device

    x = torch.from_numpy(keypoints).float().unsqueeze(0).to(device)  # (1, T, 134)
    lengths = torch.tensor([x.shape[1]], dtype=torch.long, device=device)
    log_probs, _ = run_model(model, x, lengths)

    gloss_str = ctc_greedy_decode(log_probs, vocab)[0]
    print(f"[infer] Gloss: {gloss_str}")

    korean = gloss_to_korean(gloss_str)
    print(f"[infer] Korean: {korean}")

    audio_path = None
    if do_tts and korean:
        audio_path = output_audio or Path(tempfile.mktemp(suffix=".mp3"))
        speak(korean, output_path=audio_path)
        print(f"[infer] Audio: {audio_path}")

    return {"gloss": gloss_str, "korean": korean, "audio": audio_path}


def keypoints_from_json_dir(json_dir: Path) -> np.ndarray:
    """
    프레임별 keypoint JSON 파일 폴더 → (T, 134).
    파일명 오름차순으로 프레임 순서 결정.
    """
    import json
    files = sorted(json_dir.glob("*.json"))
    if not files:
        raise FileNotFoundError(f"JSON 파일 없음: {json_dir}")
    frames = [parse_frame(json.loads(f.read_text(encoding="utf-8"))) for f in files]
    seq = np.stack(frames, axis=0)
    seq = normalize_sequence(seq)
    seq, _ = apply_model_input_mask(seq)
    return seq


def keypoints_from_json_file(json_path: Path) -> np.ndarray:
    """
    단일 JSON 파일 → (T, 134).
    파일 구조 자동 감지:
      - 프레임 배열: [{"people": ...}, {"people": ...}, ...]
      - 단일 프레임: {"people": ...}
    """
    import json
    data = json.loads(json_path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and data.get("type") == "signer_keypoints":
        seq, stats = load_signer_keypoints_payload(data)
        if seq is None:
            raise ValueError(f"No usable signer_keypoints frames: {stats}")
        print(
            "[signer_keypoints] "
            f"input={stats['input_frames']} used={stats['used_frames']} "
            f"empty_pose={stats['empty_pose_frames']} "
            f"left_missing={stats['left_hand_missing_ratio']:.2%} "
            f"right_missing={stats['right_hand_missing_ratio']:.2%} "
            f"shape={stats['shape']}"
        )
        return seq
    if isinstance(data, list):
        frames = [parse_frame(d) for d in data]
    else:
        frames = [parse_frame(data)]
    seq = np.stack(frames, axis=0)
    seq = normalize_sequence(seq)
    seq, _ = apply_model_input_mask(seq)
    return seq


def maybe_align_signer_sequence(seq: np.ndarray, enable: bool = True) -> np.ndarray:
    if not enable:
        return seq
    target = sample_cache_distribution_stats()
    aligned = align_sequence_to_distribution(seq, target)
    print(
        "[align_to_train_dist] "
        f"target_center=({target['center_x_mean']:.4f}, {target['center_y_mean']:.4f}) "
        f"target_shoulder_w={target['shoulder_w_mean']:.4f}"
    )
    return aligned


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--json_dir", type=Path,
                       help="프레임별 keypoint JSON 폴더")
    group.add_argument("--json",     type=Path,
                       help="단일 keypoint JSON 파일 (프레임 배열 또는 단일 프레임)")
    parser.add_argument("--ckpt",   type=Path, default=None)
    parser.add_argument("--no_tts", action="store_true")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--no_normalize_to_train_dist", action="store_true")
    args = parser.parse_args()

    if args.json_dir:
        kp = keypoints_from_json_dir(args.json_dir)
    else:
        kp = keypoints_from_json_file(args.json)
        if args.json and args.json.suffix.lower() == ".json":
            import json
            data = json.loads(args.json.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("type") == "signer_keypoints":
                kp = maybe_align_signer_sequence(kp, enable=not args.no_normalize_to_train_dist)

    result = infer(
        keypoints    = kp,
        ckpt_path    = args.ckpt,
        do_tts       = not args.no_tts,
        output_audio = args.output,
    )
    print(result)
