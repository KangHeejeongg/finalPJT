# Sign Language PoC

농인 ↔ 청인 실시간 양방향 번역 시스템의 기능 검증(PoC) 코드입니다.

- **Sign-to-Speech**: 수어 영상 → keypoint → 글로스 → 한국어 텍스트 → 음성
- **Speech-to-Sign**: 음성/텍스트 → 한국어 → 글로스 → 수어 영상

데이터: [AI Hub 한국어 수어 영상](https://www.aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&searchKeyword=%EC%88%98%EC%96%B4%20%EC%98%81%EC%83%81&aihubDataSe=data&dataSetSn=103) + NIA_CSLR 베이스라인

### 상세 문서

| 문서 | 내용 |
|---|---|
| [docs/architecture.md](docs/architecture.md) | 전체 아키텍처 설계 의도 |
| [docs/data_pipeline.md](docs/data_pipeline.md) | 데이터 파이프라인 구조 |
| [docs/decisions.md](docs/decisions.md) | 주요 설계 결정 기록 (Decision Log) |
| [docs/evaluation.md](docs/evaluation.md) | 모델 평가 결과 |
| [docs/env_setup.md](docs/env_setup.md) | 환경 설정 및 버전 고정 이유 |

---

## 디렉토리 구조

```
poc/
├── config.py                          # 경로 · 하이퍼파라미터 (여기서만 수정)
├── requirements.txt
├── data_utils/
│   ├── keypoint_loader.py             # zip → (T, 134) numpy + 어깨 기준 정규화
│   ├── morpheme_parser.py             # 글로스 타임스탬프 파싱
│   ├── unified_db_builder.py          # 모든 소스 → word_db.json 통합 빌드
│   ├── gloss_retriever.py             # RAG용 글로스 임베딩 DB + 유사도 검색 (싱글톤)
│   ├── word_db_builder.py             # word_db 구축 / append 모드 지원
│   ├── hangul_utils.py                # ★ 한글 자모 분해 (지문자 폴백용)
│   ├── jamo_db_builder.py             # 지문자/지숫자 클립 DB 구축 (클립 확보 시 사용)
│   ├── mediapipe_converter.py         # ★ MediaPipe→OpenPose 변환 (converter 연동용)
│   └── video_to_keypoints.py          # ★ 영상 파일 → (T,134) keypoint (MediaPipe Holistic)
├── sign_to_speech/
│   ├── dataset.py                     # Vocabulary (word_db 기반)
│   ├── model.py                       # LSTM + CTC + StreamingDecoder
│   ├── precache.py                    # ★ keypoint zip → cache/*.npy 일회성 추출
│   ├── train.py                       # CTC 학습 (resume 지원, batch 로그)
│   ├── evaluate.py                    # ★ CTC 모델 평가 (WER/F1) + 랜덤 샘플 검증
│   ├── infer.py                       # keypoint(T,134) → 글로스 → 한국어 → 음성
│   ├── gloss_to_korean.py             # 글로스 → 자연어 (T5 / ollama / OpenAI)
│   └── tts.py                         # gTTS / pyttsx3
├── speech_to_sign/
│   ├── stt.py                         # Whisper STT (파일 + 실시간 스트리밍)
│   ├── korean_to_gloss.py             # T5: 직접 생성 / LLM: RAG+프롬프트
│   └── gloss_to_video.py              # ★ 글로스 DB 조회 + 지문자 폴백 + ffmpeg concat
├── seq2seq/
│   ├── data_builder.py                # GKSL → gksl_pairs.json (filter_k2g=False)
│   ├── train.py                       # pko-t5-small fine-tuning (resume 지원)
│   ├── infer.py                       # GlossTranslator (singleton)
│   └── evaluate.py                    # BLEU, ROUGE-L, Gloss-F1 평가
├── app/
│   ├── main.py                        # FastAPI + lifespan (모델 1회 로드)
│   ├── routers/
│   │   ├── speech_to_sign.py          # POST /speech-to-sign/text, /audio
│   │   ├── sign_to_speech.py          # POST /sign-to-speech/gloss, /video
│   │   └── inference.py               # ★ POST /inference, /inference/record (converter 연동)
│   ├── schemas.py                     # Pydantic 요청/응답 모델
│   ├── state.py                       # AppState (싱글톤 모델 보관, ctc_model 포함)
│   └── timer.py                       # PipelineTimer (단계별 시간 측정)
├── demo_sign_to_speech.py
└── demo_speech_to_sign.py
```

---

## 데이터 준비

> **데이터는 git에 포함되지 않습니다.** AIHUB에서 직접 다운로드 후 `config.py` 경로를 맞춰야 합니다.

### config.py 경로 확인

```python
# poc/config.py 상단
BASE  = Path(r"C:\Users\SSAFY\Downloads\수어 영상")  # 본인 경로로 수정
TRAIN = BASE / "1.Training"
VAL   = BASE / "2.Validation"
```

### 데이터셋 구성 및 어휘 현황

AIHUB 한국어 수어 영상 데이터셋(#103)의 파일 구조와 현재 확보된 어휘:

| 데이터 종류 | 파일 패턴 | 글로스 수 | 용도 |
|---|---|---|---|
| 일상어 단어 (WORD) | `*real_word_video*.zip` | ~3,000개 | word_db (Speech-to-Sign 클립) |
| crowd 표현 (FS) | `*crowd_video*.zip` | ~988개 | word_db 추가 (숫자·시간 표현) |
| 문장 keypoint | `*real_sen_keypoint*.zip` | — | CTC 학습 |
| **확보 불가** | 지문자(ㄱ,ㄴ,ㄷ...) 개별 클립 | — | 해당 데이터 미포함 |

> 현재 word_db 기준 총 어휘: **약 4,000개** (WORD 3,012 + crowd FS ~988)  
> 개별 자모 지문자 클립은 이 데이터셋에 포함되지 않음.  
> 지문자 클립이 확보되면 `jamo_db_builder.py`로 즉시 투입 가능한 구조로 구현되어 있음.

---

## 설치

```bash
pip install -r requirements.txt
```

ffmpeg 필요:

```bash
# Windows
winget install ffmpeg
# macOS
brew install ffmpeg
```

### 번역 백엔드 선택 (`config.py`)

```python
TRANSLATION_BACKEND = "t5"  # "t5" | "ollama" | "openai"
```

| 값 | 설명 | RAG 사용 | 권장 환경 |
|---|---|---|---|
| `"t5"` | fine-tuned pko-t5-small (오프라인) | ❌ 스킵 (T5가 직접 생성) | Jetson Nano / 배포 |
| `"ollama"` | 로컬 ollama LLM | ✅ 필수 (hallucination 방지) | 개발 / 비교 |
| `"openai"` | OpenAI API (gpt-4o) | ✅ 필수 | 정확도 우선 |

> T5 백엔드는 RAG를 스킵하여 글로스 변환 시간을 단축합니다 (~0.4s 절감).

---

## 실행 순서

### Step 1. word_db 구축

```bash
# 초기 구축 (config의 기본 zip 사용)
python -m data_utils.word_db_builder

# crowd 데이터 추가 (FS 시리즈 ~988개, 숫자·시간 표현)
python -m data_utils.word_db_builder ^
  --video_zip    "C:\Users\SSAFY\Downloads\수어 영상\1.Training\[원천]01_crowd_video.zip" ^
  --morpheme_zip "C:\Users\SSAFY\Downloads\수어 영상\1.Training\[라벨]01_crowd_morpheme.zip"

# 새 데이터 추가 시 (기존 DB 유지하고 새 어휘만 추가)
python -m data_utils.word_db_builder ^
  --video_zip    "경로/[원천]_word_video.zip" ^
  --morpheme_zip "경로/[라벨]_word_morpheme.zip"

# 전체 재구축
python -m data_utils.word_db_builder --overwrite
```

완료 후 `word_clips/` + `word_db.json` 생성.

### Step 2. vocab / RAG 인덱스 빌드

```bash
# vocab.json (word_db 기반 자동 생성)
python -c "from sign_to_speech.dataset import get_or_build_vocab; get_or_build_vocab()"

# RAG 임베딩 인덱스
python -m data_utils.gloss_retriever
```

`word_db.json`이 갱신될 때마다 재실행.

### Step 3. API 서버 실행

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- Swagger UI: `http://localhost:8000/docs`
- 상태 확인: `http://localhost:8000/health`

| Method | 경로 | 설명 |
|---|---|---|
| `POST` | `/speech-to-sign/text` | 텍스트 → 글로스 → 수어 영상 |
| `POST` | `/speech-to-sign/audio` | 음성 파일 → STT → 글로스 → 수어 영상 |
| `POST` | `/sign-to-speech/video` | 수어 영상 파일 → MediaPipe → CTC → 한국어 → TTS |
| `POST` | `/sign-to-speech/npy` | .npy 파일 업로드 → CTC → 한국어 → TTS (Swagger 테스트) |
| `POST` | `/sign-to-speech/gloss` | 글로스 문자열 → 한국어 → TTS |
| `GET`  | `/sign-to-speech/samples` | 캐시 샘플 목록 조회 (prefix/limit 필터) |
| `POST` | `/sign-to-speech/sample` | 데이터셋 샘플 이름으로 추론 (정답 label 포함) |
| `GET`  | `/sign-to-speech/samples/random` | n개 랜덤 샘플 추론 |
| `POST` | `/inference` | 단일 프레임 수신 ack (converter 연동) |
| `POST` | `/inference/record` | 전체 시퀀스 → CTC → 글로스 → 한국어 (converter 연동) |

각 요청마다 단계별 실행 시간이 터미널에 출력됩니다.

### Step 4. T5 fine-tuning (오프라인 배포용)

#### 4-1. GKSL 데이터셋 다운로드

```bash
cd poc
git clone https://github.com/AIRC-KETI/GKSL-dataset.git
```

#### 4-2. 학습 데이터 생성

```bash
python -m seq2seq.data_builder
# filter_k2g=False: GKSL 원본 글로스 전체로 학습 (word_db 필터링 없음 → 시퀀스 구조 보존)
```

#### 4-3. fine-tuning

```bash
python -m seq2seq.train --epochs 100 --batch_size 128

# 중단 후 이어서
python -m seq2seq.train --epochs 100 --batch_size 128 --resume

# EarlyStopping patience 조절 (기본 5)
python -m seq2seq.train --epochs 100 --patience 8
```

체크포인트는 5 epoch마다 `checkpoints/seq2seq/epoch_NNN.pt`로 저장됩니다.

#### 4-4. 성능 평가

```bash
python -m seq2seq.evaluate
```

#### 4-5. 백엔드 전환

```python
# config.py
TRANSLATION_BACKEND = "t5"
```

### Step 5. CTC 모델 학습 (Sign-to-Speech)

#### 5-1. keypoint 캐싱 (최초 1회)

학습 전 zip에서 `.npy`로 일괄 추출합니다. 이후 학습은 `.npy`만 읽어 빠릅니다.

```bash
python -m sign_to_speech.precache

# train / val 분리 실행 가능
python -m sign_to_speech.precache --split train
python -m sign_to_speech.precache --split val
```

`Training/` 폴더의 `*real_sen_keypoint*.zip`을 자동 탐색합니다.  
새 배치 zip이 추가되면 재실행하면 새로 추가된 것만 추출합니다.

#### 5-2. 학습

```bash
python -m sign_to_speech.train --epochs 50 --batch_size 128

# 중단 후 이어서
python -m sign_to_speech.train --epochs 50 --batch_size 128 --resume
```

학습 중 출력 예시:
```
Epoch 001/50 [Train]
  batch [237/237] loss=1.9201  elapsed=86s
  [Val]   30/30
  train_loss=1.9201  val_loss=2.0134  WER=0.921  lr=5.00e-05  98s
  ✓ Best 저장  val_loss=2.0134
```

체크포인트는 5 epoch마다 `checkpoints/epoch_NNN.pt`로 저장됩니다.

#### 5-3. 모델 평가

```bash
# val 전체 WER/F1 + 랜덤 샘플 10개 출력 (기본)
python -m sign_to_speech.evaluate

# 샘플 수 조정
python -m sign_to_speech.evaluate --n_sample 20

# 특정 체크포인트로
python -m sign_to_speech.evaluate --ckpt checkpoints/epoch_025.pt

# 글로스 → 한국어까지 풀 파이프라인 확인
python -m sign_to_speech.evaluate --n_sample 10 --pipeline

# train set으로 과적합 여부 확인
python -m sign_to_speech.evaluate --split train --n_sample 5
```

출력 예시:
```
========================================
  WER        : 0.8212  (82.12%)
  Precision  : 31.45%
  Recall     : 28.73%
  F1         : 30.03%
  샘플 수    : 960
========================================

[01] ✗
  정답:   버스 곳 내리다 맞다
  예측:   버스 내리다
  맞춤:   버스 내리다
  놓침:   곳 맞다
```

#### 5-4. 파이프라인 추론 검증

> keypoint 추출은 별도 모듈에서 담당. `infer.py`는 `(T, 134)` keypoint를 입력받아 글로스 → 한국어 → 음성까지 처리.

```bash
# 프레임별 keypoint JSON 폴더 (파일명 오름차순 = 프레임 순서)
python -m sign_to_speech.infer --json_dir path/to/frame_jsons/

# 단일 JSON 파일 (프레임 배열 또는 단일 프레임)
python -m sign_to_speech.infer --json path/to/keypoints.json

# TTS 없이 글로스/한국어 텍스트만 확인
python -m sign_to_speech.infer --json_dir path/to/frame_jsons/ --no_tts
```

코드에서 직접 사용:
```python
from sign_to_speech.infer import infer
import numpy as np

keypoints = np.load("cache/NIA_SL_SEN0001_REAL01_F.npy")  # (T, 134)
result = infer(keypoints=keypoints)
# {"gloss": "버스 곳 내리다", "korean": "...", "audio": Path}
```

**keypoint JSON 포맷** (AIHUB 표준):
```json
{
  "people": {
    "pose_keypoints_2d":      [x,y,c, x,y,c, ...],  // 25pt × 3
    "hand_left_keypoints_2d": [x,y,c, x,y,c, ...],  // 21pt × 3
    "hand_right_keypoints_2d":[x,y,c, x,y,c, ...]   // 21pt × 3
  }
}
```

---

## 미등록 글로스 처리 (지문자 폴백)

word_db에 없는 글로스는 다음 우선순위로 처리됩니다:

```
글로스 "선생님" 처리 흐름:
  1. word_db["선생님"] 검색 → 없음
  2. jamo_db["선생님"] 검색 → 없음
  3. 한글 자모 분해: ['ㅅ','ㅓ','ㄴ','ㅅ','ㅐ','ㅇ','ㄴ','ㅣ','ㅁ']
     → jamo_db['ㅅ'] + jamo_db['ㅓ'] + ... 순서대로 이어붙이기
  4. jamo_db도 없으면 스킵 (로그 출력)
```

숫자('일','이','삼'...)는 word_db에 클립이 있어 즉시 처리됩니다.  
개별 자모 지문자 클립이 확보되면:

```bash
python -m data_utils.jamo_db_builder \
  --video_zip    "경로/지문자_video.zip" \
  --morpheme_zip "경로/지문자_morpheme.zip"
```

---

## 글로스 변환 로직

### T5 백엔드 (권장)

```
입력 한국어
  → pko-t5-small 직접 생성 (RAG 없음)
  → word_db 필터 (DB에 있는 토큰만 통과)
  → 글로스 시퀀스

[로그]
[korean_to_gloss] 입력: '지하철 환승은 어떻게 하나요?'
[korean_to_gloss] T5 raw: '지하철 갈아타다 방법'
[korean_to_gloss] T5 filtered: ['지하철', '갈아타다', '방법']
```

### ollama / OpenAI 백엔드

```
입력 한국어
  → RAG (ko-sroberta 임베딩 → 유사 글로스 후보 top-12)
  → LLM 프롬프트에 후보 주입 → 시퀀스 생성
  → vocab 필터
  → 글로스 시퀀스
```

RAG는 LLM hallucination 방지용으로 LLM 백엔드에서만 사용됩니다.

---

## Keypoint 피처 (134차원)

```
[0:50]    pose 25개 관절 × (x, y)
[50:92]   hand_left 21개 관절 × (x, y)
[92:134]  hand_right 21개 관절 × (x, y)
```

confidence 제외, x/y 좌표만 사용.  
어깨 중심 기준 상대좌표 + 어깨 너비 스케일링으로 카메라 거리에 강건하게 정규화.

---

## 모델 아키텍처 (Sign-to-Speech CTC)

```
(T, 134) keypoint 시퀀스
    ↓
Linear(134 → 256) + LayerNorm + ReLU
    ↓
Bi-LSTM (2 layer, hidden=256)
    ↓
Linear(512 → vocab_size)
    ↓
CTCLoss (학습) / Greedy Decode (추론)
    ↓
글로스 시퀀스 → T5 / LLM → 한국어 → TTS
```

---

## 파이프라인 흐름

### Sign-to-Speech (농인 → 청인)

```
수어 영상 파일
  → POST /sign-to-speech/video
  → [FastAPI / poc — Python 단독]
      video_to_keypoints.py
        MediaPipe Holistic → 33pt 랜드마크 추출
        mediapipe_converter.py → OpenPose 25pt 변환 + X 반전
        normalize_sequence() → 어깨 기준 상대좌표
        → (T, 134) float32
      SignLSTM + CTC → 글로스 시퀀스
      T5 → 한국어
      gTTS → 음성 파일
  → {"gloss": "…", "korean": "…", "audio_path": "/static/audio/…"}
```

**테스트 방법**:
- 데모 페이지: `http://localhost:8000/demo` → 영상 업로드
- Swagger: `POST /sign-to-speech/video` → 영상 파일 업로드
- 데이터셋 샘플: `GET /sign-to-speech/samples` → `POST /sign-to-speech/sample?name=…`
- 빠른 테스트 (서버 불필요): `python test_ctc.py --n 5`

### Speech-to-Sign (청인 → 농인)

```
마이크/음성 파일
  → Whisper STT → 한국어
  → T5 직접 생성 (또는 RAG+LLM)
  → word_db.json → 클립 경로 (미등록 → 지문자 폴백)
  → ffmpeg concat → 수어 영상
```

---

## 생성 파일 (git 제외)

| 경로 | 생성 방법 |
|---|---|
| `word_clips/` | Step 1 (word_db_builder) |
| `word_db.json` | Step 1 |
| `jamo_clips/` | jamo_db_builder (지문자 클립 확보 시) |
| `jamo_db.json` | jamo_db_builder |
| `vocab.json` | Step 2 |
| `cache/` | Step 5-1 (precache) — keypoint .npy |
| `seq2seq/gksl_pairs.json` | Step 4-2 (data_builder) |
| `checkpoints/seq2seq/` | Step 4-3 (T5 fine-tuning) |
| `checkpoints/best.pt` | Step 5-2 (CTC 학습) |

---

## 개선 로드맵

| 단계 | 상태 | 내용 |
|---|---|---|
| FastAPI 서버 | ✅ | 모델 1회 로드, 단계별 타이밍 |
| T5 fine-tuning | ✅ | pko-t5-small, BLEU 73.79 (g2k) |
| word_db append | ✅ | 새 데이터 추가 시 기존 유지하며 증분 확장 |
| precache 분리 | ✅ | zip 1회 open, 빠른 .npy 캐싱 |
| Resume 학습 | ✅ | seq2seq / CTC 모두 --resume 지원 |
| 지문자 폴백 구조 | ✅ | hangul_utils + jamo_db_builder, 클립만 있으면 즉시 동작 |
| crowd 어휘 추가 | ✅ | FS 시리즈 ~988개 (숫자·시간 표현) word_db 통합 |
| converter 연동 | ✅ | mediapipe_converter.py + /inference/record 엔드포인트 |
| T5 k2g 재학습 | 🔄 | filter_k2g=False로 데이터 재생성 후 학습 중 |
| CTC 재학습 | 🔄 | 02_real_sen_keypoint 추가 후 precache → 재학습 |
| converter 통합 테스트 | 📋 | SignLSTM 학습 완료 후 /sign-to-speech/video E2E 검증 |
| Snap 후처리 | 📋 | T5 출력 중 word_db 미보유 토큰 → nearest 매핑 |
| Transformer 인코더 | 📋 | CTC 인코더 교체 |
| 실시간 스트리밍 | 📋 | WebSocket + 슬라이딩 윈도우 |
