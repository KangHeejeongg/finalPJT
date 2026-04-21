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
│   ├── unified_db_builder.py          # ★ 모든 소스 → word_db.json 통합 빌드
│   ├── gloss_retriever.py             # RAG용 글로스 임베딩 DB + 유사도 검색
│   ├── word_db_builder.py             # (구버전, unified_db_builder로 대체)
│   └── sentence_gloss_db_builder.py   # (구버전, unified_db_builder로 대체)
├── sign_to_speech/
│   ├── dataset.py                     # PyTorch Dataset + Vocabulary (word_db 기반)
│   ├── model.py                       # LSTM + CTC + StreamingDecoder
│   ├── train.py                       # 학습 루프 (WER 평가 포함)
│   ├── infer.py                       # 영상 → 글로스 → 한국어 → 음성
│   ├── gloss_to_korean.py             # 글로스 → 자연어 (T5 / ollama / OpenAI)
│   └── tts.py                         # gTTS / pyttsx3
├── speech_to_sign/
│   ├── stt.py                         # Whisper STT (파일 + 실시간 스트리밍)
│   ├── korean_to_gloss.py             # RAG + (T5 / ollama / OpenAI): 자연어 → 글로스
│   └── gloss_to_video.py              # 글로스 DB 조회 + ffmpeg concat
├── seq2seq/
│   ├── data_builder.py                # GKSL → gksl_pairs.json (bidirectional 학습 데이터)
│   ├── train.py                       # pko-t5-small Seq2SeqTrainer fine-tuning
│   ├── infer.py                       # GlossTranslator (singleton, drop-in 교체용)
│   └── evaluate.py                    # BLEU, ROUGE-L, Gloss-F1, 속도 평가
├── demo_sign_to_speech.py
└── demo_speech_to_sign.py
```

---

## 데이터 준비

> **데이터는 git에 포함되지 않습니다.** AIHUB에서 직접 다운로드 후 `config.py` 경로를 맞춰야 합니다.

### AIHUB 전체 데이터셋 규모

| 구분 | 전체 규모 |
|---|---|
| 수어 문장 | ~30,000문장 (10개 세트) |
| 단어 어휘 | **3,000개** × 5각도 |
| 영상 클립 | 총 **536,000개** |
| keypoint | 영상당 프레임별 JSON |

### 현재 다운로드된 파일 (`C:\Users\SSAFY\Downloads\수어 영상`)

| 경로 | 파일 | 용도 |
|---|---|---|
| `1.Training/` | `[라벨]01_real_sen_keypoint.zip` (11GB) | 문장 keypoint — CTC 학습 |
| `1.Training/` | `[라벨]01_real_sen_morpheme.zip` | 문장 글로스 레이블 (450개 unique) |
| `1.Training/` | `[원천]01_real_sen_video.zip` | 문장 영상 — sentence clip 추출 |
| `2.Validation/` | `[라벨]09_real_sen_keypoint.zip` | 추가 문장 keypoint |
| `2.Validation/` | `[라벨]09_real_sen_morpheme.zip` | 추가 문장 글로스 (320개 unique) |
| `2.Validation/` | `[라벨]01_real_word_morpheme.zip` | 단어 글로스 레이블 (2,783개 unique) |
| `2.Validation/` | `[원천]01_real_word_video.zip` (118GB) | 단어 영상 — word clip 추출 |
| `2.Validation/` | `[원천]09_real_sen_video.zip` | 추가 문장 영상 |
| `2.Validation/` | `[라벨]09_real_word_keypoint.zip` | 단어 keypoint (향후 CTC 통합 예정) |
| `03.AI모델/` | `NIA_SEN_train.csv` / `NIA_SEN_val.csv` | 학습/검증 분할 |

**현재 합산 unique 글로스: ~3,148개** (word 2,783 + sentence 365 추가)

> 데이터를 더 다운로드할수록 어휘가 늘어납니다. 특히 `02~10_real_sen_*` 세트 추가 시 효과적입니다.

### config.py 경로 확인

```python
# poc/config.py 상단
BASE  = Path(r"C:\Users\SSAFY\Downloads\수어 영상")  # 본인 경로로 수정
TRAIN = BASE / "1.Training"
VAL   = BASE / "2.Validation"
```

---

## 통합 글로스 DB 구조

**`word_db.json`이 모든 것의 단일 소스입니다.**

```
word_db.json = {글로스: 클립_경로}
      ↕ (동일)
vocab.json   = [<blank>, <unk>, 가깝다, 가능, ...]   ← word_db 키 기반
      ↕ (동일)
RAG 검색 대상 = word_db 키 (clip 보유 글로스만)
      ↕ (동일)
CTC 출력 어휘 = vocab 토큰
```

모든 컴포넌트가 같은 어휘를 공유합니다. 데이터를 추가하면 `unified_db_builder`만 재실행하면 됩니다.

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
# poc/config.py
TRANSLATION_BACKEND = "ollama"  # "t5" | "ollama" | "openai"
```

| 값 | 설명 | 권장 환경 |
|---|---|---|
| `"t5"` | fine-tuned pko-t5-small (오프라인, 빠름) | Jetson Nano / 배포 |
| `"ollama"` | 로컬 ollama LLM (gemma4:e4b) | 개발 / 비교 |
| `"openai"` | OpenAI API (gpt-4o) | 정확도 우선 |

> T5를 사용하려면 **Step 5 (T5 fine-tuning)**을 먼저 완료해야 합니다.

#### ollama 사용 시

```bash
ollama list   # gemma4:e4b 확인
```

---

## 실행 순서

### Step 1. 통합 글로스 DB 빌드 (`word_db.json`)

모든 morpheme/영상 zip을 스캔해 클립을 추출하고 word_db.json을 생성합니다.
기존 클립은 건너뜁니다 (증분 빌드).

```bash
cd poc
python -m data_utils.unified_db_builder

# 전체 재추출 (처음 실행하거나 데이터 추가 시)
python -m data_utils.unified_db_builder --rebuild
```

완료 후 `word_clips/` 폴더에 글로스별 mp4 클립, `word_db.json` 생성.

### Step 2. vocab.json 생성

`word_db.json`이 있으면 자동으로 word_db 기반으로 생성됩니다.

```bash
python -c "from sign_to_speech.dataset import get_or_build_vocab; get_or_build_vocab()"
```

`word_db.json`이 갱신될 때마다 자동으로 재빌드됩니다.

### Step 3. 글로스 임베딩 인덱스 빌드 (RAG용)

```bash
python -m data_utils.gloss_retriever

# 검색 테스트
python -m data_utils.gloss_retriever --query "지하철 환승은 어떻게 하나요?"
```

`word_db.json`이 갱신되면 자동으로 캐시를 재빌드합니다.

### Step 4. API 서버 실행

모든 모델을 서버 시작 시 1회 로드하고, 이후 요청은 추론만 실행합니다.

```bash
cd poc
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

서버 시작 후:
- API 문서 (Swagger): `http://localhost:8000/docs`
- 상태 확인: `http://localhost:8000/health`

#### 주요 엔드포인트

| Method | 경로 | 설명 |
|---|---|---|
| `POST` | `/speech-to-sign/text` | 텍스트 → 글로스 → 수어 영상 |
| `POST` | `/speech-to-sign/audio` | 음성 파일 → STT → 글로스 → 수어 영상 |
| `POST` | `/sign-to-speech/gloss` | 글로스 → 한국어 → TTS |
| `POST` | `/sign-to-speech/video` | 수어 영상 → CTC → 한국어 → TTS |
| `GET`  | `/health` | 모델 로드 상태 확인 |

각 요청마다 단계별 실행 시간이 터미널에 출력됩니다.

#### 빠른 테스트 (curl)

```bash
curl -X POST http://localhost:8000/speech-to-sign/text \
  -H "Content-Type: application/json" \
  -d '{"text": "지하철 환승은 어떻게 하나요?"}'

curl -X POST http://localhost:8000/sign-to-speech/gloss \
  -H "Content-Type: application/json" \
  -d '{"gloss": "지하철 갈아타다 방법"}'
```

### Step 5. 파이프라인 스크립트 테스트 (서버 없이)

Step 1~3 완료 후 모델 학습 없이도 바로 동작합니다 (ollama 또는 OpenAI 백엔드).

```bash
# Speech-to-Sign: 텍스트 → 글로스 → 수어 영상
python demo_speech_to_sign.py --text "지하철 환승은 어떻게 하나요?"

# Speech-to-Sign: 음성 파일 입력
python demo_speech_to_sign.py --audio input.wav

# Speech-to-Sign: 마이크 입력 (3초)
python demo_speech_to_sign.py

# Sign-to-Speech: AIHUB 샘플 keypoint → 글로스(CSV) → TTS
python demo_sign_to_speech.py --sample NIA_SL_SEN0001_REAL01_F
```

### Step 5. T5 fine-tuning (오프라인 배포용 — `TRANSLATION_BACKEND = "t5"`)

#### 5-1. GKSL 데이터셋 다운로드

```bash
cd poc
git clone https://github.com/AIRC-KETI/GKSL-dataset.git
```

> GKSL은 KETI × KAIST 공동 작업으로 NIA-2020(AIHUB와 동일 출처) 글로스-자연어 쌍 **16,000개** 포함.

#### 5-2. 학습 데이터 생성

```bash
python -m seq2seq.data_builder
# → seq2seq/gksl_pairs.json 생성 (gloss→Korean, Korean→gloss 양방향)
# k2g target은 word_db 보유 글로스로만 필터링 → Vocab Coverage 최대화
```

#### 5-3. fine-tuning

```bash
python -m seq2seq.train
# → checkpoints/seq2seq/best/ 에 모델 저장
# GPU 없으면 CPU로도 동작하나 수 시간 소요 (GPU 강력 권장)
```

#### 5-4. 성능 평가

```bash
python -m seq2seq.evaluate
# 지표: BLEU, ROUGE-L (gloss→Korean) / Gloss-F1, Vocab Coverage (Korean→gloss)

# ollama 대비 비교
python -m seq2seq.evaluate --compare_ollama
```

#### 5-5. 백엔드 전환

```python
# poc/config.py
TRANSLATION_BACKEND = "t5"   # 이것만 바꾸면 전체 파이프라인 전환
```

### Step 6. Sign-to-Speech 모델 학습

```bash
python -m sign_to_speech.train

# 옵션
python -m sign_to_speech.train --epochs 50 --batch_size 16
```

체크포인트: `checkpoints/best.pt`

### Step 7. 학습된 모델로 추론

```bash
python demo_sign_to_speech.py --video input_sign.mp4
```

---

## Keypoint 피처 (134차원)

```
[0:50]    pose 25개 관절 × (x, y)
[50:92]   hand_left 21개 관절 × (x, y)
[92:134]  hand_right 21개 관절 × (x, y)
```

confidence 제외, x/y 좌표만 사용.
어깨 중심 기준 상대좌표 + 어깨 너비 스케일링으로 카메라 거리에 강건하게 정규화.

### Keypoint ZIP별 내부 경로 구조

| ZIP | 내부 경로 패턴 |
|---|---|
| `01_real_sen_keypoint` (train) | `{folder}/{video}/...keypoints.json` |
| `09_real_sen_keypoint`, `09_real_word_keypoint` | `keypoint/{folder}/{video}/...` |
| `02_syn_word_keypoint` | `WORD/keypoint/{folder}/{video}/...` |
| `02_syn_sen_keypoint` | `SEN/keypoint/{folder}/{video}/...` |

`config.KEYPOINT_ZIP_PREFIX` 딕셔너리로 관리합니다.

---

## 글로스 변환 (RAG + LLM)

### 왜 RAG를 쓰나요?

LLM에게 전체 어휘를 넘기면 목록에 없는 글로스를 만들어낼 수 있습니다(hallucination).
RAG는 입력 문장과 의미적으로 유사한 글로스 후보만 좁혀서 LLM에 전달합니다.

```
"지하철 환승은 어떻게 하나요?"
    ↓ ko-sroberta 임베딩
    ↓ word_db 글로스 전체 코사인 유사도
    → 후보: 지하철(0.82), 갈아타다(0.71), 방법(0.64), ...
    ↓ gemma4: "이것들만 써서 시퀀스 만들어"
    → "지하철 갈아타다 방법"
    ↓ vocab 필터 (2중 안전장치)
    → ["지하철", "갈아타다", "방법"]  ← 항상 clip 보유 글로스
```

### T5 백엔드 (`TRANSLATION_BACKEND = "t5"`)

GKSL 16K 쌍으로 fine-tuning한 pko-t5-small 모델을 사용합니다.

- **gloss→Korean BLEU 73.79** (epoch 14 기준)
- **Korean→gloss F1 79.3%**, Vocab Coverage는 word_db 규모에 비례
- k2g 학습 데이터의 target 글로스를 word_db 어휘로 필터링하여 Coverage 최대화

ollama/OpenAI 대비 완전 오프라인, Jetson Nano 배포 가능.

---

## 모델 아키텍처 (Sign-to-Speech)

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

### 실시간 스트리밍 (StreamingDecoder)

```python
from sign_to_speech.model import StreamingDecoder

decoder = StreamingDecoder(model, vocab, device, window=90, stride=30)

for frame_keypoint in webcam_stream():   # (134,) numpy
    result = decoder.push(frame_keypoint)
    if result:
        print(result)  # 글로스 시퀀스
```

- `window=90`: 3초 윈도우 (90 frames @ 30fps)
- `stride=30`: 1초마다 추론

---

## 파이프라인 흐름

### Sign-to-Speech (농인 → 청인)

```
웹캠/영상
  → MediaPipe keypoint (T, 134)
  → LSTM + CTC
  → 글로스 시퀀스
  → [T5 | gemma4 | gpt-4o] → 한국어   ← TRANSLATION_BACKEND로 선택
  → gTTS → 음성
```

### Speech-to-Sign (청인 → 농인)

```
마이크/음성 파일
  → Whisper STT → 한국어
  → RAG (ko-sroberta) → 후보 글로스
  → [T5 | gemma4 | gpt-4o] → 글로스 시퀀스   ← TRANSLATION_BACKEND로 선택
  → word_db.json → 클립 경로
  → ffmpeg concat → 수어 영상
```

---

## 단계별 개선 로드맵

| 단계 | 내용 |
|---|---|
| ✅ **PoC** | LSTM+CTC, word_db 통합 클립, RAG+LLM 글로스 변환, config 백엔드 선택 |
| ✅ **T5 fine-tuning** | GKSL 16K 쌍, pko-t5-small, BLEU 73.79 / F1 79.3%, word_db 필터링 학습 |
| 어휘 확장 | AIHUB 추가 세트 다운로드 → unified_db_builder 재실행 |
| 단어 keypoint 통합 | `09_real_word_keypoint.zip`으로 CTC 학습 데이터 확장 (~3,000개 단어 추가) |
| 고도화 | Transformer 인코더, crowd/synthetic 데이터 추가 학습 |
| 실시간 | WebSocket 스트리밍, 슬라이딩 윈도우 디코딩 |
| 품질 개선 | 클립 간 보간(diffusion), 더 자연스러운 수어 생성 |

---

## 생성 파일 (git 제외, 로컬 빌드)

| 경로 | 생성 방법 |
|---|---|
| `word_clips/` | Step 1 (unified_db_builder) |
| `word_db.json` | Step 1 (unified_db_builder) |
| `vocab.json` | Step 2 (word_db 기반 자동 생성) |
| `cache/` | Step 3 (RAG 인덱스) |
| `seq2seq/gksl_pairs.json` | Step 5-2 (data_builder) |
| `checkpoints/seq2seq/` | Step 5-3 (T5 fine-tuning) |
| `checkpoints/best.pt` | Step 6 (LSTM+CTC 학습) |

---

## 주요 설정 (`config.py`)

| 변수 | 기본값 | 설명 |
|---|---|---|
| `KEYPOINT_DIM` | 134 | keypoint 피처 차원 |
| `LSTM_HIDDEN` | 256 | LSTM hidden size |
| `LSTM_LAYERS` | 2 | LSTM 레이어 수 |
| `BATCH_SIZE` | 8 | 학습 배치 크기 |
| `EPOCHS` | 50 | 학습 에포크 |
| `FPS` | 30 | 영상 프레임레이트 |
| `TRANSLATION_BACKEND` | `"ollama"` | `"t5"` / `"ollama"` / `"openai"` 중 선택 |
| `OLLAMA_MODEL` | gemma4:e4b | 로컬 LLM 모델 |
| `OPENAI_MODEL` | gpt-4o | OpenAI fallback 모델 |
