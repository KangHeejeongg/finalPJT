"""
Reference 이미지 정규화: 실제 사람 사진 → 수어 촬영 최적 자세로 재생성

InsightFace로 얼굴 임베딩 추출 → IP-Adapter FaceID로 identity 유지하며 생성.
SD img2img와 달리 face recognition 임베딩 기반이라 얼굴이 훨씬 잘 유지됨.

설치:
    pip install insightface onnxruntime-gpu
    pip install git+https://github.com/tencent-ailab/IP-Adapter.git

Usage:
    python generate_reference.py --input ref.png --output ref_ideal.png
    python generate_reference.py --input ref.png --output ref_ideal.png --variations 4
"""

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image


POSITIVE_PROMPT = (
    "upper body portrait photo, standing upright, "
    "arms relaxed naturally at sides, plain white background, "
    "professional studio lighting, sharp focus, photorealistic, "
    "front facing camera, looking at camera"
)

NEGATIVE_PROMPT = (
    "sitting, crossed arms, busy background, multiple people, "
    "blurry, low quality, deformed, ugly, disfigured, "
    "cartoon, illustration, painting, drawing, anime, 3d render"
)

# 모델 경로
FACEID_MODEL = "ip-adapter-faceid-plusv2_sd15.bin"
FACEID_HF_REPO = "h94/IP-Adapter-FaceID"
CLIP_MODEL = "laion/CLIP-ViT-H-14-laion2B-s32B-b79K"
SD_BASE = "stable-diffusion-v1-5/stable-diffusion-v1-5"


def extract_face_embedding(image_path: str) -> tuple[torch.Tensor, np.ndarray]:
    """InsightFace로 얼굴 임베딩 추출"""
    try:
        from insightface.app import FaceAnalysis
    except ImportError:
        print("ERROR: insightface 미설치 — pip install insightface onnxruntime-gpu")
        sys.exit(1)

    app = FaceAnalysis(
        name="buffalo_l",
        providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
    )
    app.prepare(ctx_id=0, det_size=(640, 640))

    img_bgr = cv2.imread(image_path)
    if img_bgr is None:
        raise FileNotFoundError(f"이미지 로드 실패: {image_path}")

    faces = app.get(img_bgr)
    if not faces:
        raise ValueError("얼굴 검출 실패. 얼굴이 명확한 이미지를 사용하세요.")

    face = faces[0]
    embedding = torch.from_numpy(face.normed_embedding).unsqueeze(0)
    print(f"얼굴 검출 완료 (신뢰도: {face.det_score:.2f})")
    return embedding, img_bgr


def load_pipeline(device: str, model_dir: Path):
    """IP-Adapter FaceID 파이프라인 로드"""
    try:
        from ip_adapter.ip_adapter_faceid import IPAdapterFaceIDPlus
        from diffusers import StableDiffusionPipeline, DDIMScheduler
    except ImportError:
        print("ERROR: IP-Adapter 미설치")
        print("  pip install git+https://github.com/tencent-ailab/IP-Adapter.git")
        sys.exit(1)

    # FaceID 모델 경로 (로컬 우선)
    local_model = model_dir / FACEID_MODEL
    if not local_model.exists():
        print(f"FaceID 모델 다운로드 중: {FACEID_HF_REPO}/{FACEID_MODEL}")
        from huggingface_hub import hf_hub_download
        hf_hub_download(
            repo_id=FACEID_HF_REPO,
            filename=FACEID_MODEL,
            local_dir=str(model_dir),
        )

    print("Loading SD1.5 base pipeline...")
    scheduler = DDIMScheduler(
        num_train_timesteps=1000,
        beta_start=0.00085,
        beta_end=0.012,
        beta_schedule="scaled_linear",
        clip_sample=False,
        set_alpha_to_one=False,
        steps_offset=1,
    )
    pipe = StableDiffusionPipeline.from_pretrained(
        SD_BASE,
        scheduler=scheduler,
        torch_dtype=torch.float16,
        safety_checker=None,
    ).to(device)

    try:
        pipe.enable_xformers_memory_efficient_attention()
    except Exception:
        pass

    print("Loading IP-Adapter FaceID+V2...")
    ip_model = IPAdapterFaceIDPlus(
        pipe,
        image_encoder_path=CLIP_MODEL,
        ip_ckpt=str(local_model),
        device=device,
    )
    return ip_model


def generate(
    ip_model,
    face_embedding: torch.Tensor,
    ref_bgr: np.ndarray,
    size: int,
    steps: int,
    scale: float,
    seed: int,
    num_samples: int,
) -> list[Image.Image]:
    ref_pil = Image.fromarray(cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2RGB)).resize((size, size))

    images = ip_model.generate(
        prompt=POSITIVE_PROMPT,
        negative_prompt=NEGATIVE_PROMPT,
        face_image=ref_pil,
        faceid_embeds=face_embedding,
        shortcut=True,           # FaceID+V2 shortcut 활성화
        s_scale=scale,           # face scale (높을수록 얼굴 더 유지)
        num_samples=num_samples,
        width=size,
        height=size,
        num_inference_steps=steps,
        seed=seed,
    )
    return images


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="원본 reference 이미지")
    parser.add_argument("--output", default=None, help="출력 경로 (기본: input_ideal.png)")
    parser.add_argument("--size", type=int, default=512)
    parser.add_argument("--steps", type=int, default=30)
    parser.add_argument("--scale", type=float, default=0.8,
                        help="FaceID scale: 높을수록 얼굴 유지 강화 (0.5~1.0)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--variations", type=int, default=1, help="생성 변형 수")
    args = parser.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Device: {device}")

    model_dir = Path(__file__).parent / "models"
    model_dir.mkdir(exist_ok=True)

    # 얼굴 임베딩 추출
    print(f"Input: {args.input}")
    face_embedding, ref_bgr = extract_face_embedding(args.input)

    # 파이프라인 로드
    ip_model = load_pipeline(device, model_dir)

    # 생성
    out_base = args.output or str(Path(args.input).with_stem(Path(args.input).stem + "_ideal"))
    images = generate(ip_model, face_embedding, ref_bgr,
                      args.size, args.steps, args.scale, args.seed, args.variations)

    # 저장
    for i, img in enumerate(images):
        if args.variations == 1:
            out_path = out_base
        else:
            stem = Path(out_base).stem
            suffix = Path(out_base).suffix or ".png"
            out_path = str(Path(out_base).with_name(f"{stem}_{i+1}{suffix}"))
        img.save(out_path)
        print(f"Saved -> {out_path}")

    print(f"\n다음 단계:")
    print(f"  python run_sign_mimicmotion.py --word 왼쪽 --reference {out_base} --postprocess")


if __name__ == "__main__":
    main()
