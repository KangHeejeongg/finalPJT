# AI 파이프라인 연동 가이드

이 문서는 AI 담당자가 WebSocket 서버에 실제 AI 모델을 연동하는 방법을 안내합니다.

---

## 핵심 원칙

**건드려야 할 파일은 딱 하나입니다:**

```
app/services/mock_translation.py
```

WebSocket 라우터, 메시지 계약, 클라이언트 통신 로직은 전혀 수정할 필요가 없습니다.

---

## 전체 흐름

```
클라이언트 메시지
      ↓
  handlers.py        ← 건드리지 않음
      ↓
mock_translation.py  ← 여기만 수정
      ↓
  handlers.py
      ↓
상대 클라이언트로 결과 전송
```

---

## 교체할 함수 4개

### 1. `mock_speech_to_sign` — 한국어 텍스트 → 수어

**트리거:** 청인이 텍스트를 입력했을 때

```python
async def mock_speech_to_sign(korean: str) -> dict:
```

| 파라미터 | 타입 | 설명 |
|---|---|---|
| `korean` | `str` | 청인이 입력한 한국어 텍스트 |

**반드시 반환해야 하는 dict:**

```python
{
    "korean":    str,        # 원본 한국어 텍스트
    "glosses":   list[str],  # 수어 글로스 토큰 리스트  예: ["병원", "어디", "가다"]
    "gloss_str": str,        # 글로스를 공백으로 이은 문자열  예: "병원 어디 가다"
    "keypoint_sequence": [   # 골격 시퀀스 (프레임 리스트)
        {
            "frame_index": int,
            "pose":        list[{"x": float, "y": float, "z": float}],  # 33개 (MediaPipe Pose)
            "left_hand":   list[{"x": float, "y": float, "z": float}],  # 21개 (MediaPipe Hand)
            "right_hand":  list[{"x": float, "y": float, "z": float}],  # 21개 (MediaPipe Hand)
        },
        ...
    ],
}
```

- `korean`은 비어 있지 않은 문자열이어야 합니다.
- `glosses`는 비어 있지 않은 문자열 배열이어야 합니다.
- `gloss_str`는 비어 있지 않은 문자열이어야 합니다.
- `keypoint_sequence`는 비어 있지 않은 프레임 배열이어야 합니다.
- 각 frame은 `frame_index`, `pose`, `left_hand`, `right_hand`를 포함해야 합니다.
- 각 point는 `{ "x": float, "y": float, "z": float }` 형식이어야 합니다.

**구현 예시:**

```python
async def mock_speech_to_sign(korean: str) -> dict:
    # 1. 텍스트 → 글로스 변환 모델 호출
    glosses = your_text_to_gloss_model(korean)  # list[str]

    # 2. 글로스 → 골격 시퀀스 생성
    keypoint_sequence = your_gloss_to_keypoints(glosses)
    # 반환 형태: [{"frame_index": 0, "pose": [...], "left_hand": [...], "right_hand": [...]}, ...]

    return {
        "korean":            korean,
        "glosses":           glosses,
        "gloss_str":         " ".join(glosses),
        "keypoint_sequence": keypoint_sequence,
    }
```

---

### 2. `mock_audio_to_text` — 음성(오디오) → 한국어 텍스트 (STT)

**트리거:** 청인이 오디오를 전송했을 때. 이 함수 결과가 `mock_speech_to_sign`으로 바로 이어집니다.

```python
async def mock_audio_to_text(audio_base64: str, audio_format: str) -> str:
```

| 파라미터 | 타입 | 설명 |
|---|---|---|
| `audio_base64` | `str` | Base64 인코딩된 오디오 데이터 |
| `audio_format` | `str` | 오디오 포맷. 현재 `"webm"` 또는 `"wav"` |

**반드시 반환해야 하는 값:**

```python
str  # 변환된 한국어 텍스트
```

**구현 예시:**

```python
import base64

async def mock_audio_to_text(audio_base64: str, audio_format: str) -> str:
    # Base64 디코딩
    audio_bytes = base64.b64decode(audio_base64)

    # STT 모델 호출
    korean_text = your_stt_model(audio_bytes, format=audio_format)  # str

    return korean_text
```

---

### 3. `mock_keypoints_to_speech` — 수어 MediaPipe 프레임 시퀀스 → 음성

**트리거:** 수어 사용자가 MediaPipe 프레임 시퀀스를 전송했을 때.

```python
async def mock_keypoints_to_speech(frames: list) -> dict:
```

| 파라미터 | 타입 | 설명 |
|---|---|---|
| `frames` | `list` | MediaPipe 프레임 배열. 각 프레임은 `poseLandmarks`, `leftHandLandmarks`, `rightHandLandmarks`, `faceLandmarks`, `videoWidth`, `videoHeight`를 포함 |

**반드시 반환해야 하는 dict:**

```python
{
    "glosses":     list[str],
    "korean":      str,
    "audio_bytes": bytes,  # MP3 bytes
}
```

- `glosses`는 비어 있지 않은 문자열 배열이어야 합니다.
- `korean`은 비어 있지 않은 문장 문자열이어야 합니다.
- `audio_bytes`는 비어 있지 않은 MP3 bytes 여야 합니다.

**구현 예시:**

```python
async def mock_keypoints_to_speech(frames: list) -> dict:
    # 1. MediaPipe 프레임 시퀀스 → 수어 글로스 인식
    glosses = your_keypoint_model(frames)  # list[str]

    # 2. 글로스 → 한국어
    korean = your_gloss_to_korean_model(glosses)

    # 3. 한국어 → TTS
    audio_bytes = your_tts_model(korean)

    return {
        "glosses":     glosses,
        "korean":      korean,
        "audio_bytes": audio_bytes,
    }
```

---

## 무거운 모델 로딩 방법

모델은 요청마다 로드하면 안 됩니다. FastAPI lifespan을 활용해 서버 시작 시 한 번만 로드하세요.

**`app/main.py` 수정 예시:**

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI

@asynccontextmanager
async def lifespan(app: FastAPI):
    # 서버 시작 시 모델 로드
    from app.services import mock_translation as svc
    svc.stt_model      = load_your_stt_model()
    svc.sign_model     = load_your_sign_model()
    svc.tts_model      = load_your_tts_model()
    yield
    # 서버 종료 시 정리 (필요한 경우)

app = FastAPI(lifespan=lifespan, ...)
```

**`app/services/mock_translation.py`에서 사용:**

```python
# 모듈 레벨 변수로 선언 (main.py에서 주입됨)
stt_model  = None
sign_model = None
tts_model  = None

async def mock_audio_to_text(audio_base64: str, audio_format: str) -> str:
    audio_bytes = base64.b64decode(audio_base64)
    return stt_model.transcribe(audio_bytes)
```

---

## 비동기 처리 주의사항

FastAPI는 async 기반입니다. PyTorch 등 동기 모델을 호출할 때 이벤트 루프를 블로킹하지 않으려면 `run_in_executor`를 사용하세요.

```python
import asyncio

async def mock_keypoints_to_speech(frames: list) -> dict:
    loop = asyncio.get_event_loop()

    # 동기 모델을 별도 스레드에서 실행
    glosses = await loop.run_in_executor(None, sign_model.predict, frames)
    korean = await loop.run_in_executor(None, gloss_model.translate, glosses)
    audio_bytes = await loop.run_in_executor(None, tts_model.synthesize, korean)

    return {"glosses": glosses, "korean": korean, "audio_bytes": audio_bytes}
```

---

## 체크리스트

- [ ] 4개 함수 반환 타입이 스펙과 일치하는지 확인
- [ ] `audio_bytes`는 반드시 **MP3 bytes** (`bytes` 타입)
- [ ] 모델 로딩은 서버 시작 시 1회만
- [ ] 동기 모델 호출 시 `run_in_executor` 사용
- [ ] `handlers.py`, `manager.py`, `ws.py`는 수정 금지
