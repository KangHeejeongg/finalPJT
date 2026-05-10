# sign_v2 — Sign-to-Gloss CTC Pipeline

수어 영상 → 글로스 시퀀스 인식 파이프라인 (v2).

기존 파이프라인(poc/sign_to_speech)의 캐시 불량 문제를 해결하고 처음부터 새로 작성.

---

## 구조

```
sign_v2/
├── config.py       상수 (경로, 특징 차원, 모델 하이퍼파라미터)
├── extract.py      데이터 추출 및 변환
├── data.py         Vocabulary, SignDataset
├── model.py        SignConformer / SignBiLSTM
├── train.py        학습 스크립트
├── evaluate.py     검증 스크립트
└── visualize.py    스켈레톤 영상 시각화
```

---

## 특징 포맷 (150-dim)

```
[0:66]    pose 33pt × 2   (MediaPipe, 하체 23~32번 제로)
[66:108]  left hand 21pt × 2
[108:150] right hand 21pt × 2
```

- face 제외 (수어 인식에 불필요한 노이즈)
- shoulder 중심 기준 정규화 (어깨 너비 = 1 스케일)

---

## 데이터 소스

| prefix | 소스 | 변환 방식 |
|--------|------|---------|
| `v2_*` | 말뭉치 (NIKL) | mp4 → MediaPipe 직접 추출 |
| `aihub_*` | AIHUB | 기존 134-dim 캐시 → 150-dim 변환 (OpenPose→MediaPipe 매핑) |
| `user_*` | 사용자/시연 데이터 | signer_keypoints JSON → npy |

캐시 저장 위치: `data/derived/cache_v2/`

---

## 1. 데이터 추출

```bash
cd LKS

# 말뭉치 추출 (mp4 → npy)
python -m sign_v2.extract --source malmoongchi \
    --workers 8 --complexity 0 --stride 1

# AIHUB 변환 (134-dim 캐시 → 150-dim, 빠름)
python -m sign_v2.extract --source aihub

# 사용자/시연 데이터 변환 (signer_keypoints JSON)
python -m sign_v2.extract --source user \
    --user-json-dir "경로/to/json폴더"
```

---

## 2. 학습

### Baseline 학습

```bash
python -m sign_v2.train \
    --arch conformer \
    --name v2-conformer-aihub-top2000 \
    --top-k 2000 \
    --lr 3e-5 \
    --warmup-epochs 10 \
    --epochs 200 \
    --patience 15 \
    --batch-size 32 \
    --rebuild-vocab
```

### 시연용 Fine-tuning

```bash
python -m sign_v2.train \
    --arch conformer \
    --name v2-conformer-demo \
    --finetune-from v2-conformer-aihub-top2000 \
    --user-only \
    --top-k 2000 \
    --lr 1e-4 \
    --warmup-epochs 0 \
    --epochs 100 \
    --patience 10 \
    --batch-size 8
```

**주요 옵션:**

| 옵션 | 설명 |
|------|------|
| `--arch conformer\|bilstm` | 모델 구조 (기본: conformer) |
| `--top-k N` | 빈도 상위 N개 글로스만 학습 (None=전체) |
| `--finetune-from <run>` | 가중치만 로드, optimizer 새로 시작 |
| `--user-only` | user_*.npy 데이터만 학습 (시연 fine-tuning용) |
| `--no-aihub` | AIHUB 제외 |
| `--resume` | 마지막 체크포인트에서 이어서 학습 |

체크포인트 저장 위치: `data/derived/checkpoints_v2/<name>/`  
각 run에 `train.log`, `train_config.json` 자동 저장.

---

## 3. 검증

```bash
# mp4 폴더 평가 (README.md에서 GT 읽기)
python -m sign_v2.evaluate \
    --run v2-conformer-demo \
    --mp4-dir "경로/to/mp4폴더"

# 서비스 입력 JSON 평가 (파일명에서 GT 읽기)
python -m sign_v2.evaluate \
    --run v2-conformer-demo \
    --json-dir "경로/to/json폴더" \
    --save "data/derived/eval_result.json"
```

> **주의:** `--mp4-dir`에 학습 데이터와 겹치는 파일이 있으면 공정한 평가가 아님.  
> 서비스 시연 검증은 `--json-dir`의 사용자 JSON 사용 권장.

---

## 4. 시각화

```bash
# 말뭉치 v2 캐시 시각화
python -m sign_v2.visualize --n 5

# AIHUB 변환 캐시 시각화
python -m sign_v2.visualize --aihub-v2 --n 5

# 사용자 JSON 폴더 시각화 (서비스 입력 형식)
python -m sign_v2.visualize \
    --signer-json "경로/to/json폴더" \
    --out-dir "출력폴더"

# mp4 폴더 직접 추출 후 시각화
python -m sign_v2.visualize \
    --folder "경로/to/mp4폴더" \
    --out-dir "출력폴더"
```

---

## 5. 모델 체계

```
v2-conformer-aihub-top2000   ← Baseline
    말뭉치(20k) + AIHUB(26k) = 39k 샘플
    top-2000 vocab (min 6회 이상)
    val WER ≈ 0.36 (말뭉치 기준)
         ↓ --user-only fine-tuning
v2-conformer-demo            ← 시연용
    사용자 데이터만 (수십 개)
    특정 서명자 스타일에 특화
    시연 데이터 WER ≈ 0.01
```

시연 시나리오가 변경되거나 서명자가 추가되면 baseline에서 다시 fine-tuning.

---

## vocab

- `data/derived/vocab_v2.json` — 학습에 사용된 전체 토큰 목록
- `data/derived/vocab_v2_top_glosses.json` — top-k 필터 적용 후 선택된 글로스 목록
