from pathlib import Path

# ── 경로 ──────────────────────────────────────────────────────
LKS_DIR        = Path(__file__).parent.parent
DERIVED_DIR    = LKS_DIR / "data" / "derived"
CACHE_DIR      = DERIVED_DIR / "cache"           # 기존 mal_*.npy (참조용)
V2_CACHE_DIR   = DERIVED_DIR / "cache_v2"        # sign_v2 전용 깨끗한 캐시
CKPT_DIR       = DERIVED_DIR / "checkpoints_v2"
VOCAB_PATH     = DERIVED_DIR / "vocab_v2.json"

# ── 특징 ──────────────────────────────────────────────────────
# 기존 192-dim 캐시에서 face 슬라이스 제거: pose(66) + lhand(42) + rhand(42) = 150
FEAT_DIM       = 150
POSE_DIM       = 66   # MediaPipe pose 33pt × 2
LHAND_DIM      = 42   # 21pt × 2
RHAND_DIM      = 42   # 21pt × 2

# 기존 192-dim 캐시에서의 슬라이스 위치
SRC_POSE_SLICE  = slice(0,   66)   # pose
SRC_LHAND_SLICE = slice(108, 150)  # lhand (face 건너뜀)
SRC_RHAND_SLICE = slice(150, 192)  # rhand

# MediaPipe pose 인덱스
MP_LSHOULDER = 11
MP_RSHOULDER = 12
LOWER_BODY_START = 23   # 23~32번 포인트 = 하체 → 학습 시 제로

# ── BiLSTM ────────────────────────────────────────────────────
HIDDEN_DIM  = 256
NUM_LAYERS  = 3

# ── Conformer ──────────────────────────────────────────────────
CONF_DIM        = 256   # model dimension
CONF_LAYERS     = 4     # conformer blocks
CONF_HEADS      = 4     # attention heads
CONF_FF_MULT    = 4     # feed-forward expansion
CONF_CONV_KERNEL = 15   # depthwise conv kernel size

DROPOUT     = 0.1

# ── 학습 ──────────────────────────────────────────────────────
BATCH_SIZE     = 32
LR             = 1e-4
EPOCHS         = 100
GRAD_CLIP      = 5.0
WARMUP_EPOCHS  = 5
PATIENCE       = 10
MAX_FRAMES     = 300
