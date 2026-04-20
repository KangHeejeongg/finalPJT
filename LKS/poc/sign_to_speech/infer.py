"""
Sign-to-Speech 추론

입력: 수어 영상 파일 경로 또는 numpy keypoint (T, 134)
출력: 글로스 시퀀스 → 한국어 텍스트 → 음성 파일

실행:
    python -m sign_to_speech.infer --video path/to/sign.mp4
    python -m sign_to_speech.infer --video path/to/sign.mp4 --no_tts
"""
import argparse
import tempfile
from pathlib import Path
from typing import Optional

import numpy as np
import torch

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import CHECKPOINTS_DIR, TRAIN_KEYPOINT_ZIP, KEYPOINT_DIM
from sign_to_speech.dataset import Vocabulary
from sign_to_speech.model import SignLSTM
from sign_to_speech.gloss_to_korean import gloss_to_korean
from sign_to_speech.tts import speak


def load_model(ckpt_path: Optional[Path] = None):
    if ckpt_path is None:
        ckpt_path = CHECKPOINTS_DIR / "best.pt"
    ckpt  = torch.load(ckpt_path, map_location="cpu")
    vocab = Vocabulary()
    vocab.tokens = ckpt["vocab"]
    vocab.stoi   = {t: i for i, t in enumerate(vocab.tokens)}
    model = SignLSTM(vocab_size=len(vocab))
    model.load_state_dict(ckpt["model"])
    model.eval()
    return model, vocab


def keypoints_from_video(video_path: Path) -> np.ndarray:
    """
    영상 → MediaPipe로 실시간 keypoint 추출 (T, 134).
    실제 서비스에서 웹캠 스트림을 받는 것과 동일한 경로.
    """
    import cv2
    import mediapipe as mp

    mp_hands = mp.solutions.hands
    mp_pose  = mp.solutions.pose

    cap = cv2.VideoCapture(str(video_path))
    frames = []

    with mp_hands.Hands(static_image_mode=False, max_num_hands=2) as hands, \
         mp_pose.Pose(static_image_mode=False) as pose:

        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            h_res = hands.process(rgb)
            p_res = pose.process(rgb)

            feat = np.zeros(KEYPOINT_DIM, dtype=np.float32)
            ih, iw = frame.shape[:2]

            # pose (25pt → 50)
            if p_res.pose_landmarks:
                for j, lm in enumerate(p_res.pose_landmarks.landmark[:25]):
                    feat[j*2]   = lm.x
                    feat[j*2+1] = lm.y

            # hand_left (21pt → 42), hand_right (21pt → 42)
            if h_res.multi_hand_landmarks and h_res.multi_handedness:
                for hand_lm, handedness in zip(
                    h_res.multi_hand_landmarks, h_res.multi_handedness
                ):
                    label  = handedness.classification[0].label  # 'Left' or 'Right'
                    offset = 50 if label == "Left" else 50 + 42
                    for j, lm in enumerate(hand_lm.landmark):
                        feat[offset + j*2]   = lm.x
                        feat[offset + j*2+1] = lm.y

            frames.append(feat)

    cap.release()
    return np.stack(frames, axis=0) if frames else np.zeros((1, KEYPOINT_DIM), dtype=np.float32)


def ctc_decode(log_probs: torch.Tensor, vocab: Vocabulary) -> str:
    preds = log_probs.argmax(dim=-1).squeeze(1)  # (T,)
    tokens, prev = [], None
    for i in preds.tolist():
        if i != prev and i != 0:
            tokens.append(vocab.tokens[i])
        prev = i
    return " ".join(tokens)


@torch.no_grad()
def infer(
    video_path: Optional[Path] = None,
    keypoints: Optional[np.ndarray] = None,
    ckpt_path: Optional[Path] = None,
    do_tts: bool = True,
    output_audio: Optional[Path] = None,
) -> dict:
    """
    Returns:
        {
          "gloss":   "버스 곳 내리다 맞다",
          "korean":  "여기서 버스 내리는 게 맞나요?",
          "audio":   Path or None,
        }
    """
    assert video_path is not None or keypoints is not None

    model, vocab = load_model(ckpt_path)
    device = next(model.parameters()).device

    if keypoints is None:
        print(f"Extracting keypoints from {video_path}...")
        keypoints = keypoints_from_video(video_path)

    x = torch.from_numpy(keypoints).float().unsqueeze(0)  # (1, T, 134)
    log_probs, _ = model(x)

    gloss_str = ctc_decode(log_probs, vocab)
    print(f"Gloss: {gloss_str}")

    korean = gloss_to_korean(gloss_str)
    print(f"Korean: {korean}")

    audio_path = None
    if do_tts and korean:
        audio_path = output_audio or Path(tempfile.mktemp(suffix=".mp3"))
        speak(korean, output_path=audio_path)
        print(f"Audio: {audio_path}")

    return {"gloss": gloss_str, "korean": korean, "audio": audio_path}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--video",   type=Path, required=True)
    parser.add_argument("--ckpt",    type=Path, default=None)
    parser.add_argument("--no_tts",  action="store_true")
    parser.add_argument("--output",  type=Path, default=None)
    args = parser.parse_args()

    result = infer(
        video_path=args.video,
        ckpt_path=args.ckpt,
        do_tts=not args.no_tts,
        output_audio=args.output,
    )
    print(result)
