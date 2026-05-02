# AI Runtime 개발 가이드

이 문서는 `jetson/backend` WebSocket 서버 안에서 AI 개발자가 `app/ai_runtime` 하위를 어떻게 수정하고 확장하면 되는지 설명합니다.

기준 날짜: 2026-05-02

## 현재 구조 한눈에 보기

현재 backend는 AI 원본 FastAPI를 직접 호출하지 않습니다.  
대신 필요한 AI 코드를 `jetson/backend/app/ai_runtime` 아래로 가져와서, WebSocket 서버가 이 코드를 **직접 import해서 호출**합니다.

즉 역할은 이렇게 나뉩니다.

- WebSocket 서버 입구
  - [app/routers/ws.py](/Users/joonwan/S14P31E104/jetson/backend/app/routers/ws.py:1)
  - [app/websocket/handlers.py](/Users/joonwan/S14P31E104/jetson/backend/app/websocket/handlers.py:1)
- WebSocket ↔ AI 연결 adapter
  - [app/services/translation_service.py](/Users/joonwan/S14P31E104/jetson/backend/app/services/translation_service.py:1)
- 실제 AI 서비스/모델/전처리/후처리
  - [app/ai_runtime](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime:1)

AI 개발자는 보통 `app/ai_runtime` 하위와 `translation_service.py`까지만 보면 됩니다.

## 어떤 파일을 어디서 봐야 하나

### 1. WebSocket 요청이 어디로 들어오는가

- [app/routers/ws.py](/Users/joonwan/S14P31E104/jetson/backend/app/routers/ws.py:1)

여기서:
- `/ws/hearing`
- `/ws/signer`

WebSocket 연결을 받고, JSON 메시지를 handler에 넘깁니다.

### 2. 어떤 메시지가 어떤 AI 파이프라인으로 들어가는가

- [app/websocket/handlers.py](/Users/joonwan/S14P31E104/jetson/backend/app/websocket/handlers.py:1)

현재 연결:
- `hearing_text` → speech-to-sign AI
- `hearing_audio` → STT → speech-to-sign AI
- `signer_keypoints` → sign-to-speech AI

여기서 중요한 건 **입출력 검증과 최종 WebSocket 응답 형식**입니다.

### 3. WebSocket에서 AI 서비스를 실제로 어떻게 부르는가

- [app/services/translation_service.py](/Users/joonwan/S14P31E104/jetson/backend/app/services/translation_service.py:1)

현재 주요 함수:
- `run_sign_to_speech()`
- `run_speech_to_sign_text()`
- `run_speech_to_sign_audio()`

이 파일이 WebSocket 계층과 AI service 계층 사이 adapter 역할을 합니다.

### 4. 실제 AI 서비스 본체는 어디인가

- sign-to-speech:
  - [app/ai_runtime/services/sign_to_speech.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/services/sign_to_speech.py:1)
- speech-to-sign:
  - [app/ai_runtime/services/speech_to_sign.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/services/speech_to_sign.py:1)

AI 모델이나 추론 로직을 바꾸고 싶으면 보통 여기부터 봅니다.

### 5. 하위 runtime/모델/전처리 모듈은 어디인가

- sign-to-speech runtime:
  - [app/ai_runtime/runtime/sign_to_speech](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/runtime/sign_to_speech:1)
- speech-to-sign runtime:
  - [app/ai_runtime/runtime/speech_to_sign](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/runtime/speech_to_sign:1)
- 공통 전처리/변환:
  - [app/ai_runtime/core](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/core:1)

## 서버 시작 시 공용 AI 객체는 어디서 초기화되나

- [app/main.py](/Users/joonwan/S14P31E104/jetson/backend/app/main.py:1)
- [app/ai_runtime/state.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/state.py:1)
- [app/ai_runtime/container.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/container.py:1)
- [app/ai_runtime/settings.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/settings.py:1)

구조:
1. 서버 시작
2. `load_settings()`
3. `RuntimeContainer(settings)` 생성
4. `container.startup()`
5. `SignToSpeechService`, `SpeechToSignService` 생성
6. `app.state.ai_runtime`에 저장

즉 요청마다 모델을 새로 만드는 구조가 아니라, **서버 시작 시 공용 객체를 만들어 재사용하는 구조**입니다.

## sign-to-speech를 개선할 때 어디를 고치나

### 1. WebSocket 입력 형식 유지

WebSocket signer 입력은 현재 raw MediaPipe frame list입니다.

- 검증 위치:
  - [handlers.py](/Users/joonwan/S14P31E104/jetson/backend/app/websocket/handlers.py:1)
- 실제 변환 위치:
  - [mediapipe_converter.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/core/data_utils/mediapipe_converter.py:1)
  - [keypoint_loader.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/core/data_utils/keypoint_loader.py:1)

모델 입력 형식을 바꾸지 않는 한, 프론트 계약은 그대로 유지하는 쪽이 안전합니다.

### 2. CTC 모델 교체/개선

- [app/ai_runtime/services/sign_to_speech.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/services/sign_to_speech.py:1)
- [app/ai_runtime/runtime/sign_to_speech/infer.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/runtime/sign_to_speech/infer.py:1)

여기서:
- 체크포인트 로딩 방식
- vocab
- decode 전략
- infer 결과 처리
를 수정할 수 있습니다.

### 3. gloss → korean 번역 모델 교체

- [app/ai_runtime/runtime/sign_to_speech/gloss_to_korean.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/runtime/sign_to_speech/gloss_to_korean.py:1)
- [app/ai_runtime/core/seq2seq/infer.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/core/seq2seq/infer.py:1)

### 4. TTS 바꾸기

- [app/ai_runtime/runtime/sign_to_speech/tts.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/runtime/sign_to_speech/tts.py:1)

현재 응답은 base64가 아니라 `audio_url` 기반입니다.  
즉 TTS 구현을 바꾸더라도 최종적으로는 mp3 파일을 만들어 public URL로 노출하는 흐름을 유지하는 것이 좋습니다.

## speech-to-sign를 개선할 때 어디를 고치나

### 1. 텍스트 → gloss 개선

- [app/ai_runtime/runtime/speech_to_sign/korean_to_gloss.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/runtime/speech_to_sign/korean_to_gloss.py:1)

여기서 gloss 생성 품질을 개선할 수 있습니다.

### 2. STT 교체/개선

- [app/ai_runtime/runtime/speech_to_sign/stt.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/runtime/speech_to_sign/stt.py:1)

현재 hearing audio는:
1. base64 오디오 수신
2. 임시 파일 저장
3. STT 실행
4. 한국어 문장 생성
5. `text_to_keypoints()` 경로 진입

즉 STT 모델을 바꾸고 싶으면 이 파일을 수정하면 됩니다.

### 3. keypoint payload 생성 로직 개선

- [app/ai_runtime/runtime/speech_to_sign/gloss_to_keypoints.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/runtime/speech_to_sign/gloss_to_keypoints.py:1)

현재는 아직 임시 더미 payload 기반입니다.  
이 파일이 실제 keypoint 사전 또는 모델 결과를 사용하도록 바뀌면 `speech-to-sign` 품질이 본격적으로 올라갑니다.

### 4. 서비스 출력 형식

- [app/ai_runtime/services/speech_to_sign.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/services/speech_to_sign.py:1)

현재 `text_to_keypoints()`는 다음 필드를 반환합니다.
- `korean`
- `glosses`
- `gloss_str`
- `keypoint_url`
- `keypoint_path`
- `keypoint_payload`
- `resolved_glosses`
- `missing_glosses`
- `coverage`
- `timings`

WebSocket 응답은 지금 이 형식에 맞춰져 있으므로, 이 필드 집합을 함부로 깨면 frontend와 adapter도 함께 수정해야 합니다.

## 요청/응답 계약을 바꿀 때 꼭 봐야 하는 파일

### sign-to-speech 응답을 바꾸는 경우

- [translation_service.py](/Users/joonwan/S14P31E104/jetson/backend/app/services/translation_service.py:1)
- [handlers.py](/Users/joonwan/S14P31E104/jetson/backend/app/websocket/handlers.py:1)
- [frontend_guide.md](/Users/joonwan/S14P31E104/jetson/backend/docs/frontend_guide.md:1)

### speech-to-sign 응답을 바꾸는 경우

- [app/ai_runtime/services/speech_to_sign.py](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/services/speech_to_sign.py:1)
- [translation_service.py](/Users/joonwan/S14P31E104/jetson/backend/app/services/translation_service.py:1)
- [handlers.py](/Users/joonwan/S14P31E104/jetson/backend/app/websocket/handlers.py:1)
- [frontend_guide.md](/Users/joonwan/S14P31E104/jetson/backend/docs/frontend_guide.md:1)

즉 **AI service 출력 형식을 바꾸면 adapter와 WebSocket 응답 검증도 같이 봐야 합니다.**

## 비동기 처리 원칙

WebSocket handler는 `async` 기반입니다.  
하지만 numpy, torch, whisper, TTS처럼 무거운 처리는 동기 함수인 경우가 많습니다.

그래서 현재 adapter는 이런 원칙으로 짜여 있습니다.

- WebSocket 입출력: async coroutine
- 무거운 AI 호출: `asyncio.to_thread(...)`

예:
- [translation_service.py](/Users/joonwan/S14P31E104/jetson/backend/app/services/translation_service.py:1)

즉 AI 개발자가 동기 모델 호출을 추가할 때도, 가능하면 WebSocket handler 안에서 바로 실행하지 말고 adapter/service 계층에서 thread offloading을 유지하는 것이 좋습니다.

## 데이터를 어디에 두는가

현재 중요한 자산 위치:
- 모델/체크포인트/DB:
  - [app/ai_runtime/data](/Users/joonwan/S14P31E104/jetson/backend/app/ai_runtime/data:1)
- 정적 산출물(mp3/json/video):
  - [static](/Users/joonwan/S14P31E104/jetson/backend/static:1)

정적 산출물은 Git ignore 대상입니다.

## AI 개발자가 손대면 안 되는 곳

보통 AI 모델 개선만 목적이라면 아래는 직접 바꾸지 않는 것을 권장합니다.

- [app/routers/ws.py](/Users/joonwan/S14P31E104/jetson/backend/app/routers/ws.py:1)
- [app/websocket/manager.py](/Users/joonwan/S14P31E104/jetson/backend/app/websocket/manager.py:1)

이 파일들은 연결 관리와 메시지 라우팅을 담당합니다.

## 작업 체크리스트

- [ ] 바꾸려는 대상이 sign-to-speech인지 speech-to-sign인지 먼저 정리
- [ ] service 출력 형식을 바꾸면 adapter와 `handlers.py` 검증 로직도 같이 확인
- [ ] static 산출물 경로를 깨지 않았는지 확인
- [ ] startup preload가 필요한 모델이면 `container.py`/`settings.py` 확인
- [ ] frontend 계약이 바뀌면 `frontend_guide.md` 갱신
- [ ] WebSocket 테스트로 end-to-end 확인

## 추천 테스트 순서

### sign-to-speech
1. `/health` 확인
2. `/ws/hearing`, `/ws/signer` 연결
3. `signer_keypoints` 전송
4. hearing에서 `sign_to_speech_result` 확인
5. `audio_url` 접근 확인

### speech-to-sign
1. `/health` 확인
2. `/ws/hearing`, `/ws/signer` 연결
3. hearing에서 `hearing_text` 전송
4. signer에서 `speech_to_sign_result` 확인
5. 필요하면 `keypoint_url` 접근 확인
