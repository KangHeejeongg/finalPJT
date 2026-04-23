# Sign Language PoC

농인 ↔ 청인 양방향 수어 번역 시스템의 기능 검증용 PoC 코드입니다.

- `Sign-to-Speech`: 수어 영상 -> keypoint -> 글로스 -> 한국어 텍스트 -> 음성
- `Speech-to-Sign`: 음성/텍스트 -> 한국어 -> 글로스 -> 수어 영상

데이터는 [AI Hub 한국어 수어 영상](https://www.aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&searchKeyword=%EC%88%98%EC%96%B4%20%EC%98%81%EC%83%81&aihubDataSe=data&dataSetSn=103)과 `GKSL-dataset`을 사용합니다.

## 문서

| 문서 | 내용 |
|---|---|
| [docs/architecture.md](docs/architecture.md) | 전체 아키텍처 설계 의도 |
| [docs/data_pipeline.md](docs/data_pipeline.md) | 데이터 파이프라인 구조 |
| [docs/decisions.md](docs/decisions.md) | 주요 설계 결정 기록 |
| [docs/evaluation.md](docs/evaluation.md) | 모델 평가 결과 |
| [docs/env_setup.md](docs/env_setup.md) | 환경 설정 및 버전 고정 이유 |

## 프로젝트 구조

```text
poc/
├── config.py
├── requirements.txt
├── data_utils/
│   ├── keypoint_loader.py
│   ├── gloss_retriever.py
│   ├── hangul_utils.py
│   ├── jamo_db_builder.py
│   ├── mediapipe_converter.py
│   ├── morpheme_parser.py
│   ├── unified_db_builder.py
│   ├── video_to_keypoints.py
│   └── word_db_builder.py
├── sign_to_speech/
│   ├── dataset.py
│   ├── evaluate.py
│   ├── gloss_to_korean.py
│   ├── infer.py
│   ├── model.py
│   ├── precache.py
│   ├── train.py
│   └── tts.py
├── speech_to_sign/
│   ├── gloss_to_video.py
│   ├── korean_to_gloss.py
│   └── stt.py
├── seq2seq/
│   ├── data_builder.py
│   ├── evaluate.py
│   ├── infer.py
│   └── train.py
├── app/
│   ├── main.py
│   ├── schemas.py
│   ├── state.py
│   ├── timer.py
│   ├── routers/
│   │   ├── inference.py
│   │   ├── sign_to_speech.py
│   │   └── speech_to_sign.py
│   └── static/
│       └── demo.html
├── demo_sign_to_speech.py
├── demo_speech_to_sign.py
└── test_ctc.py
```

레포 바깥 다운로드 폴더에 의존하지 않도록, 대용량 원본 데이터는 현재 `LKS/data/` 아래에서 관리합니다.

```text
LKS/
├── data/
│   ├── external/
│   │   ├── aihub_sign/       # AIHub 원본 zip, CSV, 매뉴얼
│   │   └── GKSL-dataset/     # seq2seq fine-tuning 데이터
│   └── raw/                  # 디버깅/샘플 단일 파일
└── poc/
    └── ...
```

## 핵심 구성

### 1. Sign-to-Speech

```text
수어 영상
  -> MediaPipe Holistic
  -> OpenPose 호환 134차원 keypoint
  -> Bi-LSTM + CTC
  -> 글로스 시퀀스
  -> T5 / LLM
  -> 한국어
  -> TTS
```

- 입력 피처: `pose 25pt + hand_left 21pt + hand_right 21pt`, 각 `(x, y)`만 사용
- 정규화: 어깨 중심 기준 상대 좌표 + 어깨 너비 스케일링
- API 엔드포인트: `/sign-to-speech/video`, `/sign-to-speech/npy`, `/sign-to-speech/gloss`

### 2. Speech-to-Sign

```text
텍스트/음성
  -> Whisper STT
  -> 한국어
  -> T5 또는 RAG + LLM
  -> 글로스 시퀀스
  -> word_db / jamo_db
  -> ffmpeg concat
  -> 수어 영상
```

- API 엔드포인트: `/speech-to-sign/text`, `/speech-to-sign/audio`
- 미등록 글로스는 `jamo_db`가 있을 때만 지문자 폴백을 시도
- 지문자 폴백은 필요한 자모 클립이 모두 있을 때만 수행하며, 일부만 있는 경우는 스킵

### 3. Converter 연동

Spring Boot converter가 보내는 OpenPose 형식 프레임을 바로 추론할 수 있습니다.

- `/inference`: 단일 프레임 ack
- `/inference/record`: 전체 시퀀스 -> 글로스 -> 한국어

## 데이터 준비

데이터는 git에 포함하지 않습니다. 현재는 레포 내부의 `LKS/data/` 루트 아래에 원본 데이터를 두고, `config.py`는 이 구조를 기준으로 상대경로를 사용합니다.

```python
POC_DIR = Path(__file__).parent
LKS_DIR = POC_DIR.parent
DATA_DIR = LKS_DIR / "data"
EXTERNAL_DATA_DIR = DATA_DIR / "external"

BASE  = EXTERNAL_DATA_DIR / "aihub_sign"
TRAIN = BASE / "1.Training"
VAL   = BASE / "2.Validation"
AI    = BASE / "03.AI모델" / "03.AI모델"
GKSL_DIR = EXTERNAL_DATA_DIR / "GKSL-dataset"
```

### 현재 실제로 사용하는 데이터

#### 1. AIHub 한국어 수어 영상 원본

위치:

```text
LKS/data/external/aihub_sign/
```

현재 코드에서 직접 참조하는 주요 파일은 아래와 같습니다.

| 구분 | 실제 경로 | 용도 |
|---|---|---|
| 문장 keypoint train | `1.Training/[라벨]01_real_sen_keypoint.zip` | CTC 학습 입력 |
| 문장 keypoint val | `2.Validation/[라벨]09_real_sen_keypoint.zip` | CTC 검증 입력 |
| crowd keypoint | `2.Validation/[라벨]01_crowd_keypoint.zip` | 확장 실험용 |
| synthetic sentence keypoint | `2.Validation/[라벨]02_syn_sen_keypoint.zip` | 확장 실험용 |
| real word keypoint | `2.Validation/[라벨]09_real_word_keypoint.zip` | 향후 단어 keypoint 통합용 |
| synthetic word keypoint | `2.Validation/[라벨]02_syn_word_keypoint.zip` | 향후 단어 keypoint 통합용 |
| 문장 morpheme train | `1.Training/[라벨]01_real_sen_morpheme.zip` | CTC 정답 레이블 |
| 문장 morpheme val | `2.Validation/[라벨]09_real_sen_morpheme.zip` | CTC 검증 정답 |
| 단어 morpheme | `2.Validation/[라벨]01_real_word_morpheme.zip` | `word_db.json` 구축 |
| 단어 video | `2.Validation/[원천]01_real_word_video.zip` | word clip 추출 |
| 문장 video train | `1.Training/[원천]01_real_sen_video.zip` | clip 추출/원본 참조 |
| 문장 video val | `2.Validation/[원천]09_real_sen_video.zip` | clip 추출/원본 참조 |
| split CSV train | `03.AI모델/03.AI모델/NIA_SEN_train.csv` | CTC split / label index |
| split CSV val | `03.AI모델/03.AI모델/NIA_SEN_val.csv` | CTC split / label index |

#### 2. GKSL 데이터셋

위치:

```text
LKS/data/external/GKSL-dataset/
```

현재 seq2seq 파이프라인은 아래 CSV를 사용합니다.

| 파일 | 용도 |
|---|---|
| `dataset/GKSL3k_original.csv` | 원본 병렬 데이터 |
| `dataset/GKSL13k_augmented.csv` | 증강 병렬 데이터 |

#### 3. 로컬 샘플 데이터

위치:

```text
LKS/data/raw/
```

현재 확인된 샘플:

| 경로 | 설명 |
|---|---|
| `video/NIA_SL_SEN1196_REAL17_F.mp4` | 디버깅용 단일 비디오 |
| `morpheme_json/NIA_SL_SEN1196_REAL17_F_morpheme.json` | 대응 morpheme JSON |
| `keypoint_json/NIA_SL_SEN1196_REAL17_F/` | 대응 keypoint 프레임 JSON |

### 데이터 역할 요약

| 데이터 | 현재 역할 |
|---|---|
| AIHub 문장 keypoint + CSV | `sign_to_speech` CTC 학습/평가 |
| AIHub 단어 video + morpheme | `word_db.json`, `word_clips/` 구축 |
| AIHub crowd 계열 | 숫자/시간 표현 보강용 |
| GKSL | `seq2seq` fine-tuning |
| `LKS/data/raw` | 디버깅 및 단일 샘플 확인 |

## 설치

```bash
pip install -r requirements.txt
```

`ffmpeg`가 필요합니다.

```bash
# Windows
winget install ffmpeg

# macOS
brew install ffmpeg
```

## 번역 백엔드

`config.py`에서 설정합니다.

```python
TRANSLATION_BACKEND = "t5"  # "t5" | "ollama" | "openai"
```

| 값 | 설명 | RAG 사용 | 서버 시작 시 로드 |
|---|---|---|---|
| `t5` | fine-tuned `pko-t5-small` | 사용 안 함 | T5만 로드 |
| `ollama` | 로컬 LLM | 사용 | RAG + word_db |
| `openai` | OpenAI API | 사용 | RAG + word_db |

현재 코드 기준으로 `t5` 모드에서는 RAG 임베딩 인덱스를 서버 시작 시 로드하지 않습니다.

## 실행 순서

### 1. word_db 구축

```bash
python -m data_utils.word_db_builder
```

crowd 데이터를 추가하려면:

```bash
python -m data_utils.word_db_builder ^
  --video_zip    "..\data\external\aihub_sign\1.Training\[원천]01_crowd_video.zip" ^
  --morpheme_zip "..\data\external\aihub_sign\1.Training\[라벨]01_crowd_morpheme.zip"
```

완료 후 `word_clips/`, `word_db.json`이 생성됩니다.

### 2. vocab / RAG 인덱스 준비

```bash
python -c "from sign_to_speech.dataset import get_or_build_vocab; get_or_build_vocab()"
python -m data_utils.gloss_retriever
```

- `t5` 모드만 사용할 경우 RAG 인덱스는 서버 시작 필수 조건은 아닙니다.
- `ollama`, `openai` 모드에서는 RAG 인덱스가 필요합니다.

### 3. CTC 캐시 생성

```bash
python -m sign_to_speech.precache
```

필요 시 split별 실행:

```bash
python -m sign_to_speech.precache --split train
python -m sign_to_speech.precache --split val
```

### 4. CTC 학습

```bash
python -m sign_to_speech.train --epochs 50 --batch_size 128
python -m sign_to_speech.train --epochs 50 --batch_size 128 --resume
```

### 5. seq2seq 데이터 생성 및 학습

```bash
python -m seq2seq.data_builder
python -m seq2seq.train --epochs 100 --batch_size 128
python -m seq2seq.train --epochs 100 --batch_size 128 --resume
python -m seq2seq.evaluate
```

`GKSL-dataset`은 현재 `LKS/data/external/GKSL-dataset`에 위치한다고 가정합니다.

### 6. API 서버 실행

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- Swagger: `http://localhost:8000/docs`
- Demo page: `http://localhost:8000/demo`
- Health check: `http://localhost:8000/health`

## API 요약

| Method | Path | 설명 |
|---|---|---|
| `POST` | `/speech-to-sign/text` | 텍스트 -> 글로스 -> 수어 영상 |
| `POST` | `/speech-to-sign/audio` | 음성 파일 -> STT -> 글로스 -> 수어 영상 |
| `POST` | `/sign-to-speech/video` | 영상 파일 -> keypoint -> CTC -> 한국어 -> TTS |
| `POST` | `/sign-to-speech/npy` | `(T,134)` npy -> CTC -> 한국어 -> TTS |
| `POST` | `/sign-to-speech/gloss` | 글로스 문자열 -> 한국어 -> TTS |
| `GET` | `/sign-to-speech/samples` | 캐시 샘플 목록 |
| `POST` | `/sign-to-speech/sample` | 캐시 샘플 직접 추론 |
| `GET` | `/sign-to-speech/samples/random` | 랜덤 샘플 추론 |
| `POST` | `/inference` | converter 단일 프레임 ack |
| `POST` | `/inference/record` | converter 전체 시퀀스 추론 |

## 생성 파일

다음 파일들은 재생성 가능하거나 로컬 산출물이므로 기본적으로 커밋 대상에서 제외합니다.

| 경로 | 생성 방법 |
|---|---|
| `word_clips/` | `python -m data_utils.word_db_builder` |
| `word_db.json` | `python -m data_utils.word_db_builder` |
| `jamo_db.json` | `python -m data_utils.jamo_db_builder` |
| `cache/` | `python -m sign_to_speech.precache` |
| `vocab.json` | `get_or_build_vocab()` |
| `checkpoints/` | `sign_to_speech.train`, `seq2seq.train` |
| `seq2seq/gksl_pairs.json` | `python -m seq2seq.data_builder` |
| `output_sign.mp4` | API / demo 실행 결과 |
| `app/static/audio/*.mp3` | TTS 실행 결과 |

원본 데이터(`LKS/data/**`)는 상위 [`LKS/.gitignore`](../.gitignore)에서 통째로 제외합니다.

## 알려진 한계

- KSL의 의문문/평서문 차이는 비수지 신호 비중이 커서, gloss-only 파이프라인만으로는 완전하게 구분하기 어렵습니다.
- `StreamingDecoder`는 현재 실험용 구조이며, 양방향 LSTM hidden state를 그대로 이어 쓰는 진짜 streaming encoder로 보기는 어렵습니다.
- `word_db`에 없는 어휘는 영상 재생이 제한됩니다. `jamo_db`가 없는 상태에서는 해당 글로스를 스킵합니다.
- CTC 품질은 데이터 캐시 범위와 최신 체크포인트에 크게 좌우됩니다.

## 현재 작업 상태

| 항목 | 상태 |
|---|---|
| FastAPI 서버 및 양방향 API | 완료 |
| T5 fine-tuning 파이프라인 | 완료 |
| word_db 증분 확장 | 완료 |
| converter 연동 엔드포인트 | 완료 |
| CTC 재학습 | 진행 중 |
| T5 k2g 재학습 | 진행 중 |
| converter E2E 검증 | 예정 |
| Snap 후처리 / nearest mapping | 예정 |
| Transformer encoder 실험 | 예정 |
| 실시간 스트리밍 고도화 | 예정 |
