"""
수어 영상 생성 파이프라인: word keypoint JSON + reference image -> 실사 영상

단계:
  1. MimicMotion 추론  : keypoint + reference → 생성 영상
  2. Real-ESRGAN (선택): 저해상도 업스케일 + 디테일 복원

DWPose 검출 단계를 우회하고 기존 keypoint 데이터를 직접 DWPose 포맷으로 변환.
- 드라이빙 포즈: word JSON keypoints → draw_pose() 직접 호출
- reference 이미지: DWPose 검출 (상반신 rescaling용)
- confidence: AIHub binary → 관절별 현실적 값으로 조정

Usage:
    # 기본 (생성만)
    python run_sign_mimicmotion.py --word 왼쪽 --reference ref_1.png

    # 후처리까지 한 번에
    python run_sign_mimicmotion.py --word 왼쪽 --reference ref_1.png --postprocess

    # 전체 옵션
    python run_sign_mimicmotion.py \\
        --word 왼쪽 \\
        --reference ref_1.png \\
        --steps 25 \\
        --noise-aug 0.02 \\
        --postprocess --esrgan-scale 2 \\
        --output output/왼쪽_final.mp4
"""

import sys
import types
import argparse
import json
import logging
import math
from pathlib import Path

import cv2
import numpy as np
import torch

# torchvision 신버전 호환 패치 (basicsr/realesrgan이 functional_tensor 참조)
try:
    import torchvision.transforms.functional_tensor  # noqa
except ModuleNotFoundError:
    import torchvision.transforms.functional as _F
    _mod = types.ModuleType("torchvision.transforms.functional_tensor")
    _mod.__dict__.update({k: getattr(_F, k) for k in dir(_F) if not k.startswith("__")})
    sys.modules["torchvision.transforms.functional_tensor"] = _mod
from omegaconf import OmegaConf
from torchvision.datasets.folder import pil_loader
from torchvision.transforms.functional import pil_to_tensor, resize, center_crop, to_pil_image
from PIL import Image

# MimicMotion 모듈 경로 추가 (이 스크립트는 poc/ 에서 실행, MimicMotion/ 이 하위 폴더)
MIMIC_DIR = Path(__file__).parent / "MimicMotion"
sys.path.insert(0, str(MIMIC_DIR))

from mimicmotion.utils.geglu_patch import patch_geglu_inplace
patch_geglu_inplace()

from constants import ASPECT_RATIO
from mimicmotion.pipelines.pipeline_mimicmotion import MimicMotionPipeline
from mimicmotion.utils.loader import create_pipeline
import cv2

def save_to_mp4(frames, save_path, fps=7):
    """torchvision.io.write_video 대체 (OpenCV 사용)"""
    frames_np = frames.permute(0, 2, 3, 1).numpy()  # (F, H, W, C) RGB
    H, W = frames_np.shape[1:3]
    Path(save_path).parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(save_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    for f in frames_np:
        writer.write(cv2.cvtColor(f, cv2.COLOR_RGB2BGR))
    writer.release()
from mimicmotion.dwpose.util import draw_pose

logging.basicConfig(level=logging.INFO, format="%(asctime)s: [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ── Body-25 → COCO-18 인덱스 매핑 ──────────────────────────────────────────
BODY25_TO_COCO18 = [0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]
# COCO-18: nose, neck, r_sho, r_elbow, r_wrist, l_sho, l_elbow, l_wrist,
#          r_hip, r_knee, r_ankle, l_hip, l_knee, l_ankle,
#          r_eye, l_eye, r_ear, l_ear


def compute_person_crop(all_frames: list[dict], src_w: int, src_h: int, aspect_w: int, aspect_h: int):
    """수어용 상반신 crop: 손 포함 전체 운동 범위 기준, target aspect ratio 유지"""
    all_x, all_y = [], []
    for f in all_frames:
        # body: 상체 + 손목 (idx 0~7, 15~18)
        pts = np.array(f["pose"], dtype=np.float32)
        for idx in [0, 1, 2, 3, 4, 5, 6, 7, 15, 16, 17, 18]:
            if pts[idx, 2] > 0.1:
                all_x.append(pts[idx, 0]); all_y.append(pts[idx, 1])
        # 양손 keypoints 전부 포함 (수어 동작 범위 커버)
        for hand_key in ("left_hand", "right_hand"):
            hpts = np.array(f[hand_key], dtype=np.float32)
            vis = hpts[hpts[:, 2] > 0.1]
            all_x.extend(vis[:, 0].tolist()); all_y.extend(vis[:, 1].tolist())

    if not all_x:
        return 0, 0, src_w, src_h

    # 수평 중심 = body 중심, 수직 상단 = 눈/코 위 여백
    cx = (min(all_x) + max(all_x)) / 2
    y_top = min(all_y)
    y_bot = max(all_y)
    motion_h = y_bot - y_top
    motion_w = max(all_x) - min(all_x)

    # crop 크기: 움직임 범위 + 여백 30%
    crop_h = motion_h * 1.5
    crop_w = crop_h * aspect_w / aspect_h

    # 가로가 모자라면 가로 기준으로 재계산
    if motion_w * 1.4 > crop_w:
        crop_w = motion_w * 1.4
        crop_h = crop_w * aspect_h / aspect_w

    x1 = int(cx - crop_w / 2)
    y1 = int(y_top - motion_h * 0.2)   # 머리 위 여백
    x2 = int(x1 + crop_w)
    y2 = int(y1 + crop_h)

    x1 = max(0, x1); y1 = max(0, y1)
    x2 = min(src_w, x2); y2 = min(src_h, y2)
    return x1, y1, x2, y2


# COCO-18 관절별 현실적 confidence (AIHub는 binary 1/0 → DWPose 분포에 맞게 조정)
# MimicMotion은 confidence × color 로 밝기 결정 → 학습 분포와 일치시켜야 함
COCO18_CONF = np.array([
    0.95,  # 0: nose
    0.95,  # 1: neck
    0.90,  # 2: r_shoulder
    0.75,  # 3: r_elbow
    0.60,  # 4: r_wrist
    0.90,  # 5: l_shoulder
    0.75,  # 6: l_elbow
    0.60,  # 7: l_wrist
    0.80,  # 8: r_hip
    0.70,  # 9: r_knee
    0.55,  # 10: r_ankle
    0.80,  # 11: l_hip
    0.70,  # 12: l_knee
    0.55,  # 13: l_ankle
    0.95,  # 14: r_eye
    0.95,  # 15: l_eye
    0.90,  # 16: r_ear
    0.90,  # 17: l_ear
], dtype=np.float32)

# 손가락 관절별 confidence (wrist 0.75, palm 0.70, mid 0.60, tip 0.50)
HAND_CONF = np.array([
    0.75,  # 0: wrist
    0.65, 0.60, 0.55, 0.50,  # 1-4: thumb
    0.70, 0.65, 0.60, 0.50,  # 5-8: index
    0.70, 0.65, 0.60, 0.50,  # 9-12: middle
    0.70, 0.65, 0.60, 0.50,  # 13-16: ring
    0.70, 0.65, 0.60, 0.50,  # 17-20: pinky
], dtype=np.float32)

FACE_CONF_BASE = 0.85  # 얼굴 landmark 기본 confidence


def keypoints_to_dwpose(frame_data: dict, crop: tuple, out_h: int, out_w: int) -> dict:
    """Body-25 + hand + face keypoints → DWPose draw_pose 포맷 (crop 기준 정규화)
    AIHub binary confidence를 관절별 현실적 값으로 대체해 MimicMotion 학습 분포에 맞춤."""
    x1, y1, x2, y2 = crop
    crop_w = x2 - x1
    crop_h = y2 - y1

    def norm(pts_xy):
        n = pts_xy.copy()
        n[:, 0] = (n[:, 0] - x1) / crop_w
        n[:, 1] = (n[:, 1] - y1) / crop_h
        return np.clip(n, 0.0, 1.0)

    # ── Body ──────────────────────────────────────────────────────────────
    pose25 = np.array(frame_data["pose"], dtype=np.float32)
    coco18_pts = norm(pose25[BODY25_TO_COCO18, :2])
    # binary conf(0/1) → 관절별 현실적 값으로 대체 (미검출이면 0 유지)
    raw_conf = pose25[BODY25_TO_COCO18, 2]
    coco18_conf = np.where(raw_conf > 0.1, COCO18_CONF, 0.0)

    bodies = {
        "candidate": coco18_pts,
        "subset": np.arange(18, dtype=np.float32).reshape(1, 18),
        "score": coco18_conf.reshape(1, 18),
    }

    # ── Hands ─────────────────────────────────────────────────────────────
    def _hand(kp_list):
        kp = np.array(kp_list, dtype=np.float32)
        raw = kp[:, 2]
        conf = np.where(raw > 0.1, HAND_CONF, 0.0)
        return norm(kp[:, :2]), conf

    lh_pts, lh_conf = _hand(frame_data["left_hand"])
    rh_pts, rh_conf = _hand(frame_data["right_hand"])

    # ── Face ──────────────────────────────────────────────────────────────
    face70 = np.array(frame_data["face"], dtype=np.float32)
    face68_pts = norm(face70[:68, :2])
    raw_face = face70[:68, 2]
    face68_conf = np.where(raw_face > 0.1, FACE_CONF_BASE, 0.0)

    return {
        "bodies": bodies,
        "faces": np.expand_dims(face68_pts, 0),
        "hands": [lh_pts, rh_pts],
        "faces_score": np.expand_dims(face68_conf, 0),
        "hands_score": [lh_conf, rh_conf],
    }


def load_word_frames(word_json_path: Path) -> tuple[list[dict], int, int, int]:
    with open(word_json_path, encoding="utf-8") as f:
        d = json.load(f)
    sample = d["sample"]
    kps = sample["keypoints"]["image_2d"]
    n = sample["segment"]["frame_count"]
    fps = sample["segment"]["fps"]
    src_w = sample["spaces"]["image_2d"]["width"]
    src_h = sample["spaces"]["image_2d"]["height"]

    frames = [
        {
            "pose": kps["pose"]["values"][i],
            "face": kps["face"]["values"][i],
            "left_hand": kps["left_hand"]["values"][i],
            "right_hand": kps["right_hand"]["values"][i],
        }
        for i in range(n)
    ]
    return frames, fps, src_w, src_h



# 상반신 전용 rescaling (하체 없는 reference 이미지 대응)
# nose, neck, r_shoulder, l_shoulder, r_eye, l_eye, r_ear, l_ear
RESCALE_KP_IDS = [0, 1, 2, 5, 14, 15, 16, 17]


def get_ref_dwpose(image_pixels_np: np.ndarray, mimic_dir: Path, h: int, w: int):
    """reference 이미지 DWPose 검출. (pose_dict, pose_img) 반환"""
    det_path = mimic_dir / "models/DWPose/yolox_l.onnx"
    pose_path = mimic_dir / "models/DWPose/dw-ll_ucoco_384.onnx"
    if not det_path.exists() or not pose_path.exists():
        logger.warning("DWPose 모델 없음 — pose rescaling 스킵")
        return None, np.zeros((3, h, w), dtype=np.uint8)
    from mimicmotion.dwpose.dwpose_detector import DWposeDetector
    detector = DWposeDetector(str(det_path), str(pose_path))
    ref_pose = detector(image_pixels_np)
    img = draw_pose(ref_pose, h, w)
    return ref_pose, img


def compute_rescale(driving_coco18_list: list[np.ndarray], ref_body_kps: np.ndarray):
    """driving poses → reference body 선형 변환 파라미터"""
    detected = np.stack([pts[RESCALE_KP_IDS] for pts in driving_coco18_list])
    ref_pts = ref_body_kps[RESCALE_KP_IDS]

    ay, by = np.polyfit(
        detected[:, :, 1].flatten(),
        np.tile(ref_pts[:, 1], len(detected)),
        1,
    )
    ax = ay
    bx = float(np.mean(np.tile(ref_pts[:, 0], len(detected)) - detected[:, :, 0].flatten() * ax))
    return np.array([ax, ay], dtype=np.float32), np.array([bx, by], dtype=np.float32)


def rescale_pose(pose_dict: dict, a: np.ndarray, b: np.ndarray) -> dict:
    """pose dict 전체(body/face/hands)에 동일한 선형 변환 적용"""
    def _t(pts):
        r = pts.copy()
        r[:, 0] = r[:, 0] * a[0] + b[0]
        r[:, 1] = r[:, 1] * a[1] + b[1]
        return np.clip(r, 0.0, 1.0)

    return {
        "bodies": {
            "candidate": _t(pose_dict["bodies"]["candidate"]),
            "subset": pose_dict["bodies"]["subset"],
            "score": pose_dict["bodies"]["score"],
        },
        "faces": np.stack([_t(f) for f in pose_dict["faces"]]),
        "hands": [_t(h) for h in pose_dict["hands"]],
        "faces_score": pose_dict["faces_score"],
        "hands_score": pose_dict["hands_score"],
    }


def preprocess_from_keypoints(
    word_frames: list[dict],
    src_w: int,
    src_h: int,
    image_path: str,
    resolution: int,
    mimic_dir: Path,
) -> tuple[torch.Tensor, torch.Tensor]:
    """pose_pixels, image_pixels 텐서 생성 (pose rescaling 포함)"""

    # ── reference 이미지 처리 ─────────────────────────────────────────────
    image_pixels = pil_loader(image_path)
    image_pixels = pil_to_tensor(image_pixels)
    h, w = image_pixels.shape[-2:]

    if h > w:
        w_target, h_target = resolution, int(resolution / ASPECT_RATIO // 64) * 64
    else:
        w_target, h_target = int(resolution / ASPECT_RATIO // 64) * 64, resolution

    h_w_ratio = float(h) / float(w)
    if h_w_ratio < h_target / w_target:
        h_resize, w_resize = h_target, math.ceil(h_target / h_w_ratio)
    else:
        h_resize, w_resize = math.ceil(w_target * h_w_ratio), w_target

    image_pixels = resize(image_pixels, [h_resize, w_resize], antialias=None)
    image_pixels = center_crop(image_pixels, [h_target, w_target])
    image_pixels_np = image_pixels.permute(1, 2, 0).numpy()  # (H, W, 3)

    # ── reference DWPose 검출 ─────────────────────────────────────────────
    ref_pose_dict, ref_pose_img = get_ref_dwpose(image_pixels_np, mimic_dir, h_target, w_target)

    # ── driving pose: crop 정규화 ─────────────────────────────────────────
    crop = compute_person_crop(word_frames, src_w, src_h, w_target, h_target)
    logger.info(f"person crop: {crop}")

    driving_poses = [
        keypoints_to_dwpose(f, crop, h_target, w_target) for f in word_frames
    ]

    # ── pose rescaling (reference 상반신 체형에 정렬) ────────────────────
    if ref_pose_dict is not None and len(ref_pose_dict["bodies"]["subset"]) > 0:
        ref_body_kps = ref_pose_dict["bodies"]["candidate"]
        driving_coco18 = [p["bodies"]["candidate"] for p in driving_poses]
        a, b = compute_rescale(driving_coco18, ref_body_kps)
        logger.info(f"rescale a={a}, b={b}")
        driving_poses = [rescale_pose(p, a, b) for p in driving_poses]
    else:
        logger.warning("reference body 검출 실패 — rescaling 스킵")

    # ── draw_pose → 이미지 배열 ───────────────────────────────────────────
    driving_pose_imgs = np.stack([
        draw_pose(p, h_target, w_target) for p in driving_poses
    ])  # (N, 3, H, W)

    pose_pixels = np.concatenate(
        [np.expand_dims(ref_pose_img, 0), driving_pose_imgs], axis=0
    )  # (N+1, 3, H, W)

    return (
        torch.from_numpy(pose_pixels.copy()) / 127.5 - 1,
        image_pixels.unsqueeze(0) / 127.5 - 1,
    )


def run_pipeline(pipeline, image_pixels, pose_pixels, device, task_config):
    image_pixels = [to_pil_image(img.to(torch.uint8)) for img in (image_pixels + 1.0) * 127.5]
    generator = torch.Generator(device=device)
    generator.manual_seed(task_config.seed)
    frames = pipeline(
        image_pixels,
        image_pose=pose_pixels,
        num_frames=pose_pixels.size(0),
        tile_size=task_config.num_frames,
        tile_overlap=task_config.frames_overlap,
        height=pose_pixels.shape[-2],
        width=pose_pixels.shape[-1],
        fps=7,
        noise_aug_strength=task_config.noise_aug_strength,
        num_inference_steps=task_config.num_inference_steps,
        generator=generator,
        min_guidance_scale=task_config.guidance_scale,
        max_guidance_scale=task_config.guidance_scale,
        decode_chunk_size=8,
        output_type="pt",
        device=device,
    ).frames.cpu()
    video_frames = (frames * 255.0).to(torch.uint8)
    return video_frames[0, 1:]  # 첫 reference 프레임 제거


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--word", required=True)
    parser.add_argument("--reference", required=True)
    parser.add_argument("--words-dir", default=str(Path(__file__).parent / "MimicMotion" / ".." / ".." / "data/words"))
    parser.add_argument("--output", default=None)
    parser.add_argument("--config", default=str(MIMIC_DIR / "configs/test.yaml"))
    parser.add_argument("--resolution", type=int, default=576)
    parser.add_argument("--steps", type=int, default=25)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--fps", type=int, default=15)
    parser.add_argument("--max-frames", type=int, default=None, help="테스트용 최대 프레임 수")
    parser.add_argument("--noise-aug", type=float, default=0.02, help="temporal smoothness (0~0.1)")
    parser.add_argument("--postprocess", action="store_true", help="생성 후 Real-ESRGAN 후처리 실행")
    parser.add_argument("--esrgan-scale", type=int, default=2, choices=[2, 4], help="ESRGAN 업스케일 배수")
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    torch.set_default_dtype(torch.float16)
    logger.info(f"Device: {device}")

    # ── 단어 JSON 로드 ────────────────────────────────────────────────────
    word_path = Path(args.words_dir) / f"{args.word}.json"
    word_frames, src_fps, src_w, src_h = load_word_frames(word_path)
    if args.max_frames:
        word_frames = word_frames[:args.max_frames]
    logger.info(f"{args.word}: {len(word_frames)} frames @ {src_fps}fps")

    # ── config 오버라이드 ─────────────────────────────────────────────────
    infer_config = OmegaConf.load(args.config)
    infer_config.ckpt_path = str(MIMIC_DIR / "models/MimicMotion_1-1.pth")
    infer_config.base_model_path = "stabilityai/stable-video-diffusion-img2vid-xt-1-1"
    task_cfg = infer_config.test_case[0]
    task_cfg.num_inference_steps = args.steps
    task_cfg.seed = args.seed
    task_cfg.fps = args.fps
    task_cfg.num_frames = min(16, len(word_frames) + 1)
    task_cfg.noise_aug_strength = args.noise_aug

    # ── 파이프라인 로드 ───────────────────────────────────────────────────
    logger.info("Loading MimicMotion pipeline...")
    pipeline = create_pipeline(infer_config, device)

    # ── 포즈 + 이미지 전처리 ─────────────────────────────────────────────
    logger.info("Preprocessing keypoints -> DWPose format...")
    pose_pixels, image_pixels = preprocess_from_keypoints(
        word_frames, src_w, src_h,
        args.reference, args.resolution, MIMIC_DIR,
    )
    logger.info(f"pose_pixels: {pose_pixels.shape}, image_pixels: {image_pixels.shape}")

    # ── 추론 ──────────────────────────────────────────────────────────────
    logger.info("Running MimicMotion inference...")
    with torch.no_grad():
        video_frames = run_pipeline(pipeline, image_pixels, pose_pixels, device, task_cfg)

    # ── 저장 ──────────────────────────────────────────────────────────────
    out_path = args.output or str(Path(__file__).parent / "output" / f"mimic_{args.word}.mp4")
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    save_to_mp4(video_frames, out_path, fps=args.fps)
    logger.info(f"Saved -> {out_path}")

    # ── 후처리: Real-ESRGAN ───────────────────────────────────────────────
    if args.postprocess:
        post_path = str(Path(out_path).with_stem(Path(out_path).stem + "_post"))
        logger.info(f"Post-processing: Real-ESRGAN x{args.esrgan_scale}...")
        _apply_esrgan(out_path, post_path, scale=args.esrgan_scale, fps=args.fps)
        logger.info(f"Post-processed -> {post_path}")


def _apply_esrgan(input_path: str, output_path: str, scale: int, fps: float):
    """Real-ESRGAN 업스케일링"""
    try:
        from realesrgan import RealESRGANer
        from basicsr.archs.rrdbnet_arch import RRDBNet
    except Exception as e:
        logger.error(f"realesrgan 로드 실패: {e}")
        return

    local = Path(__file__).parent / f"models/RealESRGAN_x{scale}plus.pth"
    model_path = str(local) if local.exists() else \
        f"https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x{scale}plus.pth"

    model = RRDBNet(num_in_ch=3, num_out_ch=3, num_feat=64,
                    num_block=23, num_grow_ch=32, scale=scale)
    upsampler = RealESRGANer(
        scale=scale, model_path=model_path, model=model,
        tile=256, tile_pad=10, pre_pad=0,
        half=torch.cuda.is_available(),
    )

    cap = cv2.VideoCapture(input_path)
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    cap.release()

    results = []
    for i, frame in enumerate(frames):
        print(f"  ESRGAN {i+1}/{len(frames)}", end="\r", flush=True)
        out, _ = upsampler.enhance(frame, outscale=scale)
        results.append(out)
    print()

    h, w = results[0].shape[:2]
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(output_path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for f in results:
        writer.write(f)
    writer.release()


if __name__ == "__main__":
    main()
