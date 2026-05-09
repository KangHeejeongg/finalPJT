"""
Converter 연동 추론 라우터.

- POST /inference: 단일 프레임 ack
- POST /inference/record: 전체 프레임 시퀀스를 받아 CTC 추론 수행
"""
from typing import List

from fastapi import APIRouter, HTTPException

from core.data_utils.keypoint_loader import normalize_sequence
from core.data_utils.mediapipe_converter import converter_frames_to_sequence
from core.data_utils.sequence_masking import apply_model_input_mask
from runtime.api.app.state import state
from runtime.api.app.timer import PipelineTimer

router = APIRouter()


@router.post("")
def inference_single(openpose_frame: dict) -> dict:
    return {"status": "ok", "message": "frame received"}


@router.post("/record")
def inference_record(frames: List[dict]) -> dict:
    if not frames:
        raise HTTPException(status_code=400, detail="프레임이 비어 있습니다.")

    timer = PipelineTimer("inference/record")

    with timer.step("keypoint 변환"):
        seq = converter_frames_to_sequence(frames)
        seq = normalize_sequence(seq)
        seq, _ = apply_model_input_mask(seq)

    with timer.step("CTC 추론"):
        model = state.ctc_model
        vocab = state.ctc_vocab
        if model is None or vocab is None:
            raise HTTPException(
                status_code=503,
                detail="CTC 모델이 로드되지 않았습니다. checkpoints/best.pt를 확인해 주세요.",
            )

        import torch
        from runtime.sign_to_speech.infer import ctc_decode, run_model

        with torch.no_grad():
            device = next(model.parameters()).device
            x = torch.from_numpy(seq).float().unsqueeze(0).to(device)
            lengths = torch.tensor([x.shape[1]], dtype=torch.long, device=device)
            log_probs, _ = run_model(model, x, lengths)

        gloss_str = ctc_decode(log_probs, vocab)

    with timer.step("gloss_to_korean"):
        from runtime.sign_to_speech.gloss_to_korean import gloss_to_korean

        korean = gloss_to_korean(gloss_str) if gloss_str else ""

    timings = timer.finish()
    return {
        "gloss": gloss_str,
        "korean": korean,
        "frame_count": len(frames),
        "timings": timings,
    }
