# LKS MVP Server

`LKS`는 수어 양방향 서비스를 위한 Python 기반 서버 프로젝트입니다. 이번 1차 MVP에서는 `RunPod에서도 바로 띄울 수 있는 FastAPI 서버`를 목표로 구조를 정리했습니다.

## 이번 정리의 목적

- 기존 추론 코드를 최대한 재사용하면서 서버형 MVP로 묶기
- `sign-to-speech`, `speech-to-sign`, `converter inference` 진입점을 한 앱으로 통합
- 오래된 로컬 절대경로 기반 `word_db.json`을 현재 프로젝트 자산 경로로 복구
- 요청별 산출물 mp4/mp3를 분리 저장하고 URL로 응답
- RunPod/Jetson/local 실행을 고려한 프로파일 기반 앱 구조 추가

## 저장소 구조

### 루트 기준

- `core/`
  - 공통 모델 정의, 데이터 로더, 전처리, seq2seq 추론 코드
- `runtime/`
  - 기존 런타임 코드와 호환 레이어
  - `runtime/api/main.py`는 이제 새 앱 엔트리포인트를 가리키는 래퍼입니다
- `app/`
  - 이번 MVP에서 추가한 새 애플리케이션 계층
  - API, 서비스, 설정, 컨테이너를 분리했습니다
- `data/`
  - 모델 체크포인트, 캐시, word clip, 외부 원천 데이터
- `tests/`
  - 단위 테스트와 API smoke 테스트
- `scripts/`
  - 성능 smoke 테스트 스크립트
- `deploy/`
  - RunPod용 Dockerfile

### `app/` 세부 구조

- `app/main.py`
  - FastAPI 앱 생성 진입점
- `app/settings.py`
  - `local`, `runpod`, `jetson` 프로파일과 실행 설정 로더
- `app/container.py`
  - 모델/자산/라벨 인덱스 로딩과 산출물 경로 관리를 담당
- `app/services/`
  - 실제 유스케이스 파이프라인 조립 계층
  - `speech_to_sign.py`
  - `sign_to_speech.py`
- `app/api/`
  - 라우터, 스키마, 의존성
- `app/static/`
  - 서버가 직접 서빙하는 mp3/mp4 산출물 디렉터리

## 제공 엔드포인트

- `GET /health`
  - 현재 프로파일, 모델 상태, artifact root 확인
- `POST /speech-to-sign/text`
  - 한국어 텍스트 -> gloss -> sign video
- `POST /speech-to-sign/audio`
  - 음성 파일 -> Whisper STT -> gloss -> sign video
- `GET /sign-to-speech/samples`
  - 캐시된 npy 샘플 목록
- `POST /sign-to-speech/sample`
  - 캐시된 샘플 npy -> gloss -> 한국어 -> TTS
- `POST /sign-to-speech/npy`
  - 업로드한 npy -> gloss -> 한국어 -> TTS
- `POST /sign-to-speech/gloss`
  - gloss 문자열 -> 한국어 -> TTS
- `POST /sign-to-speech/video`
  - 비디오 -> MediaPipe keypoints -> gloss -> 한국어 -> TTS
- `POST /inference/record`
  - converter가 주는 frame list -> gloss -> 한국어 -> TTS

## 준비 사항

### 권장 Python

- 권장: `Python 3.10`
- 로컬에서 `3.12`도 일부 smoke 테스트는 가능하지만, `mediapipe`와 일부 ML 패키지는 3.10이 가장 안전합니다.

### 필수 데이터

다음 자산이 준비되어 있어야 주요 엔드포인트가 동작합니다.

- `data/derived/checkpoints/best.pt`
  - sign-to-speech CTC 모델
- `data/derived/checkpoints/seq2seq/best/*`
  - gloss <-> korean T5 모델
- `data/derived/word_db.json`
  - gloss -> clip path DB
- `data/derived/word_clips/*.mp4`
  - speech-to-sign용 실제 clip 자산
- `data/derived/cache/*.npy`
  - sign-to-speech sample endpoint용 캐시 샘플

## 빠른 실행

### 1. 가상환경 생성

```powershell
cd C:\SSAFY\E104\S14P31E104\LKS
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

### 2. 의존성 설치

```powershell
pip install -r requirements-mvp.txt
```

### 3. 비디오 입력까지 쓰려면 추가 확인

`/sign-to-speech/video`는 OpenCV + MediaPipe가 필요합니다. Python 3.10 환경을 권장합니다.

```powershell
pip install opencv-python mediapipe==0.10.9
```

### 4. 서버 실행

신규 엔트리포인트:

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

기존 엔트리포인트 호환:

```powershell
uvicorn runtime.api.main:app --host 0.0.0.0 --port 8000
```

## 실행 프로파일

기본값은 `local`입니다.

```powershell
$env:LKS_PROFILE="runpod"
$env:LKS_PRELOAD_MODELS="1"
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

지원 프로파일:

- `local`
  - lazy load 중심, 로컬 개발용
- `runpod`
  - 모델 preload 기본 활성화
- `jetson`
  - 온디바이스 실행을 고려한 lazy load 기본값

추가 환경 변수:

- `LKS_PROFILE`
- `LKS_PRELOAD_MODELS`
- `LKS_ENABLE_TTS`
- `LKS_ENABLE_STT`
- `LKS_HOST`
- `LKS_PORT`

## 테스트

### 단위 테스트

```powershell
pytest tests/unit -q
```

포함된 단위 테스트:

- 프로파일/정적 디렉터리 설정 로딩 확인
- `word_db.json` 경로 복구 후 실제 clip 파일 확인

### API smoke 테스트

```powershell
pytest tests/integration -q
```

설명:

- 모델을 직접 돌리지 않고 API 계약과 앱 기동을 확인합니다
- 서비스 메서드는 monkeypatch로 대체하여 엔드포인트 응답 구조를 검증합니다

## 성능 smoke 테스트

실제 앱을 in-process로 띄우고 대표 엔드포인트를 여러 번 호출합니다.

```powershell
python scripts/perf_smoke.py --runs 3
```

대상:

- `GET /health`
- `POST /speech-to-sign/text`
- `POST /sign-to-speech/sample`

주의:

- 이 스크립트는 실제 모델과 자산을 사용합니다
- TTS, T5, ffmpeg, clip 자산 상태에 따라 시간이 달라집니다
- `/sign-to-speech/video`는 별도 의존성 때문에 기본 smoke 대상에서 제외했습니다

## RunPod 배포

### Docker 이미지 빌드

```powershell
cd C:\SSAFY\E104\S14P31E104\LKS
docker build -f deploy/runpod/Dockerfile -t lks-mvp:latest .
```

`.dockerignore`는 대용량 `data/external/`과 실험 디렉터리를 제외하도록 설정했습니다.

### 컨테이너 실행 예시

```powershell
docker run --rm -p 8000:8000 -e LKS_PROFILE=runpod lks-mvp:latest
```

## 구현상 변경 포인트

- `runtime/api/main.py`
  - 새 `app.main:app`을 가리키는 호환 래퍼로 변경
- `runtime/speech_to_sign/gloss_to_video.py`
  - 오래된 절대경로를 현재 `data/derived/word_clips` 기준으로 자동 복구
  - gloss별 clip 해결 계획 수집 함수 추가
- `runtime/sign_to_speech/infer.py`
  - 예전 호출 코드 호환을 위해 `ctc_decode` alias 추가

## 현재 MVP의 한계

- `/speech-to-sign/audio`는 Whisper 모델 다운로드/의존성에 영향을 받습니다
- `/sign-to-speech/video`는 MediaPipe 설치 가능 환경이 필요합니다
- TTS는 네트워크 기반 `gTTS` 또는 로컬 `pyttsx3` fallback 특성상 환경 차이가 큽니다
- RunPod 운영 단계에서는 장기적으로 object storage 업로드와 비동기 작업 큐를 붙이는 것이 더 안전합니다
