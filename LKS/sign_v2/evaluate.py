"""
sign_v2 모델 평가 스크립트.

두 가지 입력 형식 지원:
  1. mp4 파일  → extract.py 파이프라인으로 추출 (SXPAKOKS, WIN_*)
  2. signer_keypoints JSON → 실제 서비스 입력 형식 (이미 추출된 MediaPipe 랜드마크)

GT 소스:
  - README.md 테이블 (SXPAKOKS 파일용)
  - 파일명 ("문의 가능.json" → ["문의", "가능"])

실행 예시:
    cd LKS

    # mp4 폴더 평가 (README.md에서 GT 읽기)
    python -m sign_v2.evaluate --run v2-bilstm-full \\
        --mp4-dir "C:/Users/SSAFY/Desktop/test_samples"

    # 서비스 입력 JSON 폴더 평가 (파일명에서 GT 읽기)
    python -m sign_v2.evaluate --run v2-bilstm-full \\
        --json-dir "C:/Users/SSAFY/Downloads/mal-chaeyoung-json"

    # 둘 다 동시에
    python -m sign_v2.evaluate --run v2-bilstm-full \\
        --mp4-dir "C:/Users/SSAFY/Desktop/test_samples" \\
        --json-dir "C:/Users/SSAFY/Downloads/mal-chaeyoung-json"
"""
import argparse
import json
import re
import sys
from pathlib import Path
from typing import Optional

import numpy as np
import torch

from sign_v2.config import CKPT_DIR, MP_LSHOULDER, MP_RSHOULDER, LOWER_BODY_START
from sign_v2.data import Vocabulary
from sign_v2.extract import video_to_keypoints_150, _normalize_gloss
from sign_v2.model import build_model, ctc_greedy_decode, wer


# ── 모델 로드 ──────────────────────────────────────────────────────────────────

def load_model_and_vocab(run: str, ckpt_name: str, device: torch.device):
    ckpt_path = CKPT_DIR / run / ckpt_name
    if not ckpt_path.exists():
        sys.exit(f"체크포인트 없음: {ckpt_path}")

    ckpt  = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    vocab = Vocabulary()
    vocab.tokens = ckpt["vocab"]
    vocab.stoi   = {t: i for i, t in enumerate(vocab.tokens)}

    model = build_model(vocab_size=len(vocab)).to(device)
    model.load_state_dict(ckpt["model"])
    model.eval()

    print(f"[model] {run}/{ckpt_name}")
    print(f"  epoch={ckpt['epoch']}  "
          f"best_val_loss={ckpt['val_loss']:.4f}  best_val_WER={ckpt['val_wer']:.3f}")
    print(f"  vocab={len(vocab)}개 토큰")
    return model, vocab


# ── 추론 공통 ──────────────────────────────────────────────────────────────────

def infer(model: torch.nn.Module, vocab: Vocabulary,
          seq: np.ndarray, device: torch.device) -> str:
    """(T, 150) numpy → 글로스 문자열."""
    x      = torch.from_numpy(seq).unsqueeze(0).to(device)
    lens   = torch.tensor([seq.shape[0]], dtype=torch.long).to(device)
    with torch.no_grad():
        log_probs = model(x, lens)
    return ctc_greedy_decode(log_probs, vocab)[0]


# ── 입력 형식 1: mp4 ───────────────────────────────────────────────────────────

def parse_readme_gt(mp4_dir: Path) -> dict[str, list[str]]:
    """README.md 테이블에서 파일명→글로스 매핑 추출."""
    readme = mp4_dir / "README.md"
    if not readme.exists():
        return {}
    gt_map = {}
    for line in readme.read_text(encoding="utf-8").splitlines():
        # | SXPAKOKS220350170 | 2 | 안녕 환영 |
        m = re.match(r"\|\s*(\w+)\s*\|\s*\d+\s*\|\s*(.+?)\s*\|", line)
        if m:
            stem, glosses = m.group(1).strip(), m.group(2).strip()
            gt_map[stem] = glosses.split()
    return gt_map


def eval_mp4_dir(model, vocab, mp4_dir: Path, device: torch.device) -> list[dict]:
    gt_map  = parse_readme_gt(mp4_dir)
    mp4s    = sorted(mp4_dir.glob("*.mp4"))
    results = []

    for mp4_path in mp4s:
        stem      = mp4_path.stem
        gt_glosses = gt_map.get(stem, [])

        print(f"  추출: {mp4_path.name} ...", end=" ", flush=True)
        seq = video_to_keypoints_150(mp4_path.read_bytes())
        if seq is None:
            print("SKIP (keypoint 없음)")
            results.append({"file": mp4_path.name, "error": "keypoint 없음"})
            continue
        print(f"{seq.shape[0]}프레임")

        pred_str = infer(model, vocab, seq, device)
        gt_str   = " ".join(gt_glosses)
        results.append(_build_result(mp4_path.name, gt_glosses, pred_str, gt_str, vocab))

    return results


# ── 입력 형식 2: signer_keypoints JSON ────────────────────────────────────────

def parse_signer_json(json_path: Path, stride: int = 1) -> Optional[np.ndarray]:
    """
    서비스 입력 JSON (signer_keypoints) → (T, 150) shoulder-normalized.

    Args:
        stride: 프레임 샘플링 간격. 학습 시 --stride 2로 추출했다면 2로 맞춰야 함.
    """
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"JSON 파싱 오류: {e}")
        return None

    if data.get("type") != "signer_keypoints":
        print(f"  [WARN] type={data.get('type')} — signer_keypoints 아님")

    frames = data.get("frames") or []
    if stride > 1:
        frames = frames[::stride]
    if not frames:
        return None

    def lm_to_xy(lm_list, n: int) -> np.ndarray:
        arr = np.zeros((n, 2), dtype=np.float32)
        if lm_list:
            for i, lm in enumerate(lm_list[:n]):
                arr[i] = [lm["x"], lm["y"]]
        return arr

    rows = []
    for f in frames:
        pose  = lm_to_xy(f.get("poseLandmarks"),      33)
        lhand = lm_to_xy(f.get("leftHandLandmarks"),  21)
        rhand = lm_to_xy(f.get("rightHandLandmarks"), 21)
        row   = np.concatenate([pose, lhand, rhand]).flatten()  # (150,)
        rows.append(row)

    if len(rows) < 2:
        return None

    seq = np.stack(rows).astype(np.float32)   # (T, 150)

    # shoulder normalization (extract.py와 동일)
    T        = len(seq)
    pose_xy  = seq[:, :66].reshape(T, 33, 2)
    ls       = pose_xy[:, MP_LSHOULDER]
    rs       = pose_xy[:, MP_RSHOULDER]
    center   = (ls + rs) / 2
    width    = np.linalg.norm(rs - ls, axis=1, keepdims=True).clip(min=1e-6)
    all_pts  = seq.reshape(T, 75, 2)
    all_pts[:, :, 0] = (all_pts[:, :, 0] - center[:, 0:1]) / width
    all_pts[:, :, 1] = (all_pts[:, :, 1] - center[:, 1:2]) / width
    seq = all_pts.reshape(T, 150)

    # 하체 제로
    seq[:, LOWER_BODY_START * 2:66] = 0.0
    return seq


def gt_from_filename(stem: str) -> list[str]:
    """
    파일명에서 GT 글로스 추출.
    "문의 가능 2" → ["문의", "가능"]  (숫자 suffix 제거)
    """
    # 끝의 " 숫자" 패턴 제거
    clean = re.sub(r"\s+\d+$", "", stem).strip()
    return clean.split()


def eval_json_dir(model, vocab, json_dir: Path, device: torch.device,
                  stride: int = 1) -> list[dict]:
    jsons   = sorted(json_dir.glob("*.json"))
    results = []

    for json_path in jsons:
        stem       = json_path.stem
        gt_glosses = gt_from_filename(stem)

        print(f"  파싱: {json_path.name} ...", end=" ", flush=True)
        seq = parse_signer_json(json_path, stride=stride)
        if seq is None:
            print("SKIP (데이터 없음)")
            results.append({"file": json_path.name, "error": "데이터 없음"})
            continue
        print(f"{seq.shape[0]}프레임")

        pred_str = infer(model, vocab, seq, device)
        gt_str   = " ".join(gt_glosses)
        results.append(_build_result(json_path.name, gt_glosses, pred_str, gt_str, vocab))

    return results


# ── 결과 빌더 ─────────────────────────────────────────────────────────────────

def _build_result(filename: str, gt_glosses: list[str], pred_str: str,
                  gt_str: str, vocab: Vocabulary) -> dict:
    pred_glosses = pred_str.split() if pred_str else []
    oov = [g for g in gt_glosses if g not in vocab.stoi or vocab.stoi[g] <= 1]
    sample_wer   = wer([pred_str], [gt_str]) if gt_glosses and pred_str else None

    return {
        "file":        filename,
        "gt":          gt_glosses,
        "pred":        pred_glosses,
        "oov_in_gt":   oov,
        "wer":         sample_wer,
    }


# ── 리포트 출력 ───────────────────────────────────────────────────────────────

def print_results(results: list[dict], section_name: str):
    print(f"\n{'='*65}")
    print(f"  {section_name}  ({len(results)}개)")
    print(f"{'='*65}")

    valid   = [r for r in results if "error" not in r and r["wer"] is not None]
    no_gt   = [r for r in results if "error" not in r and r["wer"] is None]
    errors  = [r for r in results if "error" in r]

    for r in results:
        if "error" in r:
            print(f"\n[{r['file']}]  ERROR: {r['error']}")
            continue

        wer_str = f"WER={r['wer']:.3f}" if r["wer"] is not None else "GT없음"
        oov_str = f"  OOV={r['oov_in_gt']}" if r["oov_in_gt"] else ""
        print(f"\n[{r['file']}]  {wer_str}{oov_str}")
        print(f"  GT  : {' '.join(r['gt']) if r['gt'] else '(없음)'}")
        print(f"  PRED: {' '.join(r['pred']) if r['pred'] else '(출력없음)'}")

    # 요약
    if valid:
        total_wer = wer(
            [" ".join(r["pred"]) for r in valid],
            [" ".join(r["gt"])   for r in valid],
        )
        all_oov = [g for r in valid for g in r["oov_in_gt"]]
        print(f"\n{'─'*65}")
        print(f"  전체 WER : {total_wer:.3f}  ({len(valid)}개 기준)")
        print(f"  GT 있음  : {len(valid)}개  |  GT 없음: {len(no_gt)}개  |  오류: {len(errors)}개")
        if all_oov:
            unique_oov = sorted(set(all_oov))
            print(f"  OOV 글로스: {len(unique_oov)}종 → {unique_oov}")
        return total_wer
    return None


def save_results(results: list[dict], out_path: Path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n  결과 저장: {out_path}")


# ── main ──────────────────────────────────────────────────────────────────────

def main(args):
    device  = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, vocab = load_model_and_vocab(args.run, args.ckpt, device)

    all_results = {}

    if args.mp4_dir:
        print(f"\n[mp4 폴더] {args.mp4_dir}")
        r = eval_mp4_dir(model, vocab, Path(args.mp4_dir), device)
        all_results["mp4"] = r
        print_results(r, f"mp4 — {Path(args.mp4_dir).name}")

    if args.json_dir:
        print(f"\n[JSON 폴더] {args.json_dir}  (stride={args.stride})")
        r = eval_json_dir(model, vocab, Path(args.json_dir), device, stride=args.stride)
        all_results["json"] = r
        print_results(r, f"signer_keypoints JSON — {Path(args.json_dir).name}")

    if not all_results:
        print("--mp4-dir 또는 --json-dir 중 하나는 지정해야 합니다.")
        return

    if args.save:
        save_results(all_results, Path(args.save))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run",      required=True,
                        help="체크포인트 폴더명 (예: v2-bilstm-full)")
    parser.add_argument("--ckpt",     default="best.pt")
    parser.add_argument("--mp4-dir",  default=None, dest="mp4_dir",
                        help="mp4 파일 폴더 (README.md GT 사용)")
    parser.add_argument("--json-dir", default=None, dest="json_dir",
                        help="signer_keypoints JSON 폴더 (파일명 GT 사용)")
    parser.add_argument("--stride",   type=int, default=1,
                        help="JSON 입력 프레임 샘플링 간격 (기본: 1)")
    parser.add_argument("--save",     default=None,
                        help="결과 JSON 저장 경로 (선택)")
    args = parser.parse_args()
    main(args)
