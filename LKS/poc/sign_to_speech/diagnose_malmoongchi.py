"""
말뭉치 데이터 파이프라인 진단 스크립트.

체크 항목:
  1. 캐시 파일 수 (AIHUB vs 말뭉치)
  2. Keypoint 좌표계 비교 - shoulder 위치로 정규화 여부 확인
  3. Vocab 커버리지 - 말뭉치 gloss가 UNK 처리되는 비율
  4. 시퀀스 길이 / gloss 수 분포
  5. CTC 가능성 (T >= 2*U 비율)
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import CACHE_DIR, VOCAB_PATH, MALMOONGCHI_DIR, MP_LSHOULDER_IDX, MP_RSHOULDER_IDX

SAMPLE_N = 100  # 각 도메인에서 샘플링할 파일 수


# ─────────────────────────────────────────────────────────────
# 1. 캐시 파일 수
# ─────────────────────────────────────────────────────────────
def count_caches():
    aihub = [p for p in CACHE_DIR.glob("*.npy") if not p.stem.startswith("mal_")]
    mal   = list(CACHE_DIR.glob("mal_*.npy"))
    print(f"\n{'='*60}")
    print(f"[1] 캐시 파일 수")
    print(f"  AIHUB  : {len(aihub):,}개")
    print(f"  말뭉치 : {len(mal):,}개")
    return aihub, mal


# ─────────────────────────────────────────────────────────────
# 2. Keypoint 좌표계 비교
# ─────────────────────────────────────────────────────────────
def analyze_keypoint_space(paths: list[Path], label: str, n: int = SAMPLE_N):
    """어깨 좌표로 정규화 여부 진단."""
    import random
    sample = random.sample(paths, min(n, len(paths)))

    all_lshoulder_x, all_rshoulder_x = [], []
    all_lshoulder_y, all_rshoulder_y = [], []
    all_vals = []
    nan_count = 0

    for p in sample:
        try:
            arr = np.load(p)  # (T, 150)
            if arr.ndim != 2 or arr.shape[1] != 150:
                continue
            if np.isnan(arr).any() or np.isinf(arr).any():
                nan_count += 1
                arr = np.nan_to_num(arr)

            T = arr.shape[0]
            pose_xy = arr[:, :66].reshape(T, 33, 2)
            ls = pose_xy[:, MP_LSHOULDER_IDX, :]  # (T, 2)
            rs = pose_xy[:, MP_RSHOULDER_IDX, :]

            # 비영(非零) 프레임만 사용 (손 없음 → 어깨는 대부분 있음)
            valid = (ls[:, 0] != 0) | (ls[:, 1] != 0)
            if valid.sum() == 0:
                continue

            all_lshoulder_x.extend(ls[valid, 0].tolist())
            all_rshoulder_x.extend(rs[valid, 0].tolist())
            all_lshoulder_y.extend(ls[valid, 1].tolist())
            all_rshoulder_y.extend(rs[valid, 1].tolist())
            all_vals.extend(arr[valid].flatten().tolist())
        except Exception:
            continue

    if not all_lshoulder_x:
        print(f"  [{label}] 샘플 없음")
        return

    ls_x = np.array(all_lshoulder_x)
    rs_x = np.array(all_rshoulder_x)
    ls_y = np.array(all_lshoulder_y)
    vals = np.array(all_vals)

    center_x = (ls_x + rs_x) / 2
    shoulder_w = np.abs(rs_x - ls_x)

    print(f"\n  [{label}] 샘플={len(sample)}개")
    print(f"    어깨 중심 x : mean={center_x.mean():.4f}  std={center_x.std():.4f}  "
          f"range=[{center_x.min():.3f}, {center_x.max():.3f}]")
    print(f"    어깨 중심 y : mean={ls_y.mean():.4f}  std={ls_y.std():.4f}  "
          f"range=[{ls_y.min():.3f}, {ls_y.max():.3f}]")
    print(f"    어깨 너비   : mean={shoulder_w.mean():.4f}  std={shoulder_w.std():.4f}")
    print(f"    전체 값 범위: [{vals.min():.3f}, {vals.max():.3f}]  "
          f"mean={vals.mean():.4f}  std={vals.std():.4f}")
    print(f"    NaN/Inf 파일: {nan_count}개")

    # 정규화 여부 판별
    # shoulder-normalized: 어깨 중심 ~0, 어깨 너비 ~1, 값 범위 [-3, 3]
    # MediaPipe native:    어깨 중심 ~0.5, 어깨 너비 ~0.1-0.3, 값 범위 [0, 1]
    if abs(center_x.mean()) < 0.05 and shoulder_w.mean() > 0.5:
        print(f"    => shoulder-normalized 좌표계")
    elif 0.3 < center_x.mean() < 0.7 and shoulder_w.mean() < 0.4:
        print(f"    => MediaPipe native 좌표계 (0~1 범위)")
    else:
        print(f"    => 판별 불명확")


# ─────────────────────────────────────────────────────────────
# 3. Vocab 커버리지
# ─────────────────────────────────────────────────────────────
def analyze_vocab_coverage():
    print(f"\n{'='*60}")
    print(f"[3] Vocab 커버리지")

    if not VOCAB_PATH.exists():
        print("  vocab.json 없음 → 먼저 학습 실행 필요")
        return

    with open(VOCAB_PATH, encoding="utf-8") as f:
        tokens = json.load(f)
    stoi = {t: i for i, t in enumerate(tokens)}
    print(f"  vocab 크기: {len(tokens)}개 (blank+unk 포함)")

    mal_gloss_files = list(CACHE_DIR.glob("mal_*.json"))
    if not mal_gloss_files:
        print("  말뭉치 gloss cache 없음")
        return

    total_glosses = 0
    unk_glosses   = 0
    unk_set       = set()

    for gf in mal_gloss_files:
        try:
            glosses = json.loads(gf.read_text(encoding="utf-8"))
            for g in glosses:
                total_glosses += 1
                if stoi.get(g, 1) == 1:  # 1 = UNK
                    unk_glosses += 1
                    unk_set.add(g)
        except Exception:
            continue

    unk_ratio = unk_glosses / max(total_glosses, 1)
    print(f"  말뭉치 총 gloss 토큰: {total_glosses:,}개")
    print(f"  UNK 처리: {unk_glosses:,}개 ({unk_ratio*100:.1f}%)")
    print(f"  고유 UNK gloss: {len(unk_set)}개")

    if unk_set:
        samples = sorted(unk_set)[:20]
        print(f"  UNK 예시: {samples}")


# ─────────────────────────────────────────────────────────────
# 4. 시퀀스 길이 / gloss 수 분포
# ─────────────────────────────────────────────────────────────
def analyze_lengths():
    print(f"\n{'='*60}")
    print(f"[4] 시퀀스 길이 / Gloss 수 분포")

    mal_npys = sorted(CACHE_DIR.glob("mal_*.npy"))
    if not mal_npys:
        print("  말뭉치 캐시 없음")
        return

    T_list, U_list, ratio_list = [], [], []
    ctc_ok = ctc_fail = 0

    for npy_path in mal_npys:
        gloss_path = npy_path.with_suffix(".json").parent / npy_path.name.replace(".npy", ".json")
        gloss_path = CACHE_DIR / (npy_path.stem + ".json")
        if not gloss_path.exists():
            continue
        try:
            arr = np.load(npy_path, mmap_mode="r")
            T = arr.shape[0]
            glosses = json.loads(gloss_path.read_text(encoding="utf-8"))
            U = len(glosses)
            if U == 0:
                continue
            T_list.append(T)
            U_list.append(U)
            ratio_list.append(T / U)
            if T >= 2 * U:
                ctc_ok += 1
            else:
                ctc_fail += 1
        except Exception:
            continue

    if not T_list:
        print("  데이터 없음")
        return

    T = np.array(T_list)
    U = np.array(U_list)
    R = np.array(ratio_list)

    print(f"  샘플 수: {len(T_list):,}개")
    print(f"  시퀀스 길이(T): mean={T.mean():.0f}  median={np.median(T):.0f}  "
          f"min={T.min()}  max={T.max()}")
    print(f"  gloss 수(U)  : mean={U.mean():.1f}  median={np.median(U):.0f}  "
          f"min={U.min()}  max={U.max()}")
    print(f"  T/U 비율     : mean={R.mean():.1f}  median={np.median(R):.1f}  "
          f"min={R.min():.1f}  max={R.max():.1f}")
    print(f"  CTC 가능(T>=2U): {ctc_ok:,}개 ({ctc_ok/(ctc_ok+ctc_fail)*100:.1f}%)")
    print(f"  CTC 불가(T<2U) : {ctc_fail:,}개")

    # 길이 구간별 분포
    buckets = [(0, 64), (64, 128), (128, 256), (256, 512), (512, 9999)]
    print(f"\n  T(시퀀스 길이) 분포:")
    for lo, hi in buckets:
        cnt = ((T >= lo) & (T < hi)).sum()
        print(f"    [{lo:4d}, {hi if hi < 9999 else '∞':>5}): {cnt:5d}개  {cnt/len(T)*100:.1f}%")


# ─────────────────────────────────────────────────────────────
# main
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import random
    random.seed(42)

    aihub_paths, mal_paths = count_caches()

    print(f"\n{'='*60}")
    print(f"[2] Keypoint 좌표계 비교")
    if aihub_paths:
        analyze_keypoint_space(aihub_paths, "AIHUB")
    if mal_paths:
        analyze_keypoint_space(mal_paths, "말뭉치")

    analyze_vocab_coverage()
    analyze_lengths()

    print(f"\n{'='*60}")
    print("진단 완료.")
