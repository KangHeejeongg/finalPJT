# 프론트엔드 개발 가이드

이 문서는 현재 `jetson/backend` WebSocket 서버 기준으로 프론트엔드가 어떻게 연결하고, 어떤 JSON을 보내고, 어떤 응답을 받는지 정리한 문서입니다.

기준 날짜: 2026-05-02  
기준 구현:
- [ws.py](/Users/joonwan/S14P31E104/jetson/backend/app/routers/ws.py:1)
- [handlers.py](/Users/joonwan/S14P31E104/jetson/backend/app/websocket/handlers.py:1)
- [translation_service.py](/Users/joonwan/S14P31E104/jetson/backend/app/services/translation_service.py:1)

## 엔드포인트

| 역할 | 주소 |
|---|---|
| 청인 클라이언트 | `ws://host:8000/ws/hearing` |
| 농인 클라이언트 | `ws://host:8000/ws/signer` |

- 역할별 동시 접속은 1개만 유지됩니다.
- 같은 역할로 새 연결이 들어오면 기존 연결은 종료됩니다.

## 연결 흐름

연결 직후 서버는 먼저 `connected`를 보냅니다.

```json
{
  "type": "connected",
  "role": "hearing"
}
```

상대 역할 클라이언트가 붙어 있으면 `peer_connected`를 받습니다.

```json
{
  "type": "peer_connected",
  "role": "signer"
}
```

상대가 끊기면 `peer_disconnected`를 받습니다.

```json
{
  "type": "peer_disconnected",
  "role": "signer"
}
```

## 지금 중요한 구현 범위

현재 실제 AI 연동이 완료된 쪽은 `sign-to-speech`와 `speech-to-sign`입니다.

- 농인 클라이언트가 `signer_keypoints` 전송
- 서버가 sign-to-speech AI 실행
- 청인 클라이언트가 `sign_to_speech_result` 수신
- 청인 클라이언트는 `audio_url`로 mp3 재생
- 청인 클라이언트가 `hearing_text` 또는 `hearing_audio` 전송
- 서버가 speech-to-sign AI `text_to_keypoints` 경로 실행
- 농인 클라이언트가 `speech_to_sign_result` 수신

## sign-to-speech 호출 방법

### 1. 농인 클라이언트 WebSocket 연결

```ts
const signerWs = new WebSocket("ws://127.0.0.1:8000/ws/signer");

signerWs.onopen = () => {
  console.log("signer connected");
};

signerWs.onmessage = (event) => {
  const msg = JSON.parse(event.data);
  console.log("signer recv", msg);
};
```

### 2. `signer_keypoints` 전송

프론트는 MediaPipe 결과를 프레임 배열로 모은 뒤 한 번에 전송합니다.

```json
{
  "type": "signer_keypoints",
  "frames": [
    {
      "poseLandmarks": [
        { "x": 0.50, "y": 0.18, "z": 0.0, "visibility": 0.99 }
      ],
      "leftHandLandmarks": [
        { "x": 0.35, "y": 0.50, "z": 0.0, "visibility": 1.0 }
      ],
      "rightHandLandmarks": [
        { "x": 0.65, "y": 0.50, "z": 0.0, "visibility": 1.0 }
      ],
      "faceLandmarks": [],
      "videoWidth": 1280,
      "videoHeight": 720
    }
  ]
}
```

필수 규칙:
- `type`은 반드시 `signer_keypoints`
- `frames`는 비어 있지 않은 배열
- 각 frame에는 아래 키가 모두 있어야 함
  - `poseLandmarks`
  - `leftHandLandmarks`
  - `rightHandLandmarks`
  - `faceLandmarks`
  - `videoWidth`
  - `videoHeight`
- 각 landmark는 반드시 아래 필드를 포함
  - `x`
  - `y`
  - `z`
  - `visibility`

권장 개수:
- `poseLandmarks`: 33개
- `leftHandLandmarks`: 21개
- `rightHandLandmarks`: 21개
- `faceLandmarks`: 현재 AI는 안 쓰지만 서버 계약상 필드는 유지

### 3. 프론트 전송 예시

```ts
type Landmark = {
  x: number;
  y: number;
  z: number;
  visibility: number;
};

type SignerFrame = {
  poseLandmarks: Landmark[];
  leftHandLandmarks: Landmark[];
  rightHandLandmarks: Landmark[];
  faceLandmarks: Landmark[];
  videoWidth: number;
  videoHeight: number;
};

function sendSignerKeypoints(ws: WebSocket, frames: SignerFrame[]) {
  ws.send(
    JSON.stringify({
      type: "signer_keypoints",
      frames,
    }),
  );
}
```

## sign-to-speech 응답 형식

농인 클라이언트가 요청을 보내면, 먼저 본인에게 `processing`이 옵니다.

```json
{
  "type": "processing",
  "pipeline": "sign_to_speech"
}
```

AI 처리가 끝나면 청인 클라이언트가 아래 응답을 받습니다.

```json
{
  "type": "sign_to_speech_result",
  "source": "signer",
  "glosses": ["주차"],
  "korean": "주차하시겠습니까?",
  "audio_url": "/static/audio/59c4857720354182a2dbc00fe9dcb83c.mp3",
  "audio": {
    "format": "mp3",
    "content_type": "audio/mpeg",
    "url": "/static/audio/59c4857720354182a2dbc00fe9dcb83c.mp3"
  }
}
```

필드 의미:
- `glosses`: 모델이 인식한 gloss 배열
- `korean`: 청인 화면에 보여줄 한국어 문장
- `audio_url`: mp3 정적 파일 URL
- `audio.url`: `audio_url`와 동일한 값

중요:
- 현재 구현은 **base64 오디오를 보내지 않습니다**
- 프론트는 `audio_url` 또는 `audio.url`을 사용해 mp3를 재생해야 합니다

## 청인 클라이언트에서 응답 받는 방법

```ts
const hearingWs = new WebSocket("ws://127.0.0.1:8000/ws/hearing");

hearingWs.onmessage = (event) => {
  const msg = JSON.parse(event.data);

  if (msg.type === "sign_to_speech_result") {
    console.log("glosses", msg.glosses);
    console.log("korean", msg.korean);
    console.log("audio_url", msg.audio_url);
  }
};
```

## mp3 재생 방법

### 방법 1. `audio_url` 직접 사용

가장 단순하고 현재 구현과 잘 맞는 방식입니다.

```ts
function toAbsoluteUrl(baseHttpUrl: string, audioUrl: string) {
  return new URL(audioUrl, baseHttpUrl).toString();
}

async function playAudio(baseHttpUrl: string, audioUrl: string) {
  const src = toAbsoluteUrl(baseHttpUrl, audioUrl);
  const player = new Audio(src);
  await player.play();
}
```

예:
- backend host: `http://127.0.0.1:8000`
- `audio_url`: `/static/audio/59c4857720354182a2dbc00fe9dcb83c.mp3`
- 실제 재생 URL: `http://127.0.0.1:8000/static/audio/59c4857720354182a2dbc00fe9dcb83c.mp3`

### 방법 2. fetch 후 Blob 재생

브라우저에서 직접 제어를 더 하고 싶을 때 사용합니다.

```ts
async function playAudioViaFetch(baseHttpUrl: string, audioUrl: string) {
  const src = new URL(audioUrl, baseHttpUrl).toString();
  const response = await fetch(src);
  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const player = new Audio(objectUrl);
  await player.play();
}
```

## 전체 sign-to-speech 예시

```ts
const HTTP_BASE = "http://127.0.0.1:8000";

const hearingWs = new WebSocket("ws://127.0.0.1:8000/ws/hearing");
const signerWs = new WebSocket("ws://127.0.0.1:8000/ws/signer");

hearingWs.onmessage = async (event) => {
  const msg = JSON.parse(event.data);

  if (msg.type === "sign_to_speech_result") {
    console.log("recognized glosses:", msg.glosses);
    console.log("translated korean:", msg.korean);

    if (msg.audio_url) {
      const src = new URL(msg.audio_url, HTTP_BASE).toString();
      const player = new Audio(src);
      await player.play();
    }
  }
};

function submitSignerFrames(frames: SignerFrame[]) {
  signerWs.send(JSON.stringify({ type: "signer_keypoints", frames }));
}
```

## hearing 쪽 입력 형식

현재 hearing 쪽은 text/audio 모두 실제 AI keypoint 경로로 연결됩니다.

### 텍스트 전송

```json
{
  "type": "hearing_text",
  "text": "어디로 가고 싶으세요?"
}
```

### 오디오 전송

```json
{
  "type": "hearing_audio",
  "audio_base64": "base64 문자열",
  "format": "webm"
}
```

지원 포맷:
- `webm`
- `wav`

## speech-to-sign 응답 형식

청인 클라이언트가 요청을 보내면, 먼저 본인에게 `processing`이 옵니다.

```json
{
  "type": "processing",
  "pipeline": "speech_to_sign"
}
```

AI 처리가 끝나면 농인 클라이언트가 아래 응답을 받습니다.

```json
{
  "type": "speech_to_sign_result",
  "source": "hearing",
  "korean": "어디로 가고 싶으세요?",
  "glosses": ["장소", "가다", "원하다"],
  "gloss_str": "장소 가다 원하다",
  "keypoint_url": "/static/json/abc123.json",
  "keypoint_path": "/Users/.../jetson/backend/static/json/abc123.json",
  "keypoint_payload": {
    "glosses": ["장소", "가다", "원하다"]
  },
  "resolved_glosses": [],
  "missing_glosses": ["장소", "가다", "원하다"],
  "coverage": 0.0,
  "timings": {
    "korean_to_gloss": 0.12,
    "keypoint_payload": 0.01,
    "keypoint_save": 0.0
  }
}
```

필드 의미:
- `korean`: 원문 또는 STT 결과 한국어 문장
- `glosses`: 생성된 gloss 배열
- `gloss_str`: gloss 문자열 버전
- `keypoint_url`: 저장된 keypoint JSON의 정적 URL
- `keypoint_path`: 서버 로컬 파일 경로
- `keypoint_payload`: 실제 keypoint payload 본문
- `resolved_glosses`: 현재 keypoint payload에 실제 매핑된 gloss 목록
- `missing_glosses`: 아직 직접 매핑되지 않은 gloss 목록
- `coverage`: 매핑률
- `timings`: 단계별 소요 시간

중요:
- 현재 `speech_to_sign_result`는 `keypoint_sequence`가 아니라 `keypoint_payload` 중심 응답입니다
- 프론트는 `keypoint_payload`를 바로 쓰거나, 필요하면 `keypoint_url`로 원본 JSON을 다시 가져올 수 있습니다

## 농인 클라이언트에서 speech-to-sign 응답 받기

```ts
signerWs.onmessage = (event) => {
  const msg = JSON.parse(event.data);

  if (msg.type === "speech_to_sign_result") {
    console.log("korean", msg.korean);
    console.log("glosses", msg.glosses);
    console.log("gloss_str", msg.gloss_str);
    console.log("keypoint_url", msg.keypoint_url);
    console.log("keypoint_payload", msg.keypoint_payload);
  }
};
```

## 공통 수신 메시지

### `processing`

```json
{
  "type": "processing",
  "pipeline": "speech_to_sign"
}
```

또는

```json
{
  "type": "processing",
  "pipeline": "sign_to_speech"
}
```

요청을 보낸 쪽 본인에게 먼저 옵니다.

### `peer_unavailable`

```json
{
  "type": "peer_unavailable",
  "target": "hearing",
  "message": "hearing client is not connected"
}
```

상대 역할 클라이언트가 아직 붙어 있지 않을 때 옵니다.

### `error`

```json
{
  "type": "error",
  "message": "sign_to_speech pipeline failed"
}
```

자주 볼 수 있는 에러:
- `invalid JSON payload`
- `unknown message type: ...`
- `'frames' must be a list`
- `'frames' must include at least one frame`
- `sign_to_speech pipeline failed`
- `speech_to_sign pipeline failed`

### `pong`

```json
{ "type": "pong" }
```

## ping 예시

```ts
ws.send(JSON.stringify({ type: "ping" }));
```

## 프론트 구현 체크리스트

- signer는 raw MediaPipe `frames`를 한 번에 전송한다
- 각 frame은 `pose/left/right/face/videoWidth/videoHeight` 구조를 반드시 지킨다
- hearing은 `sign_to_speech_result`를 받으면 `audio_url`을 재생한다
- signer는 `speech_to_sign_result`를 받으면 `keypoint_payload` 또는 `keypoint_url`을 사용한다
- 오디오는 더 이상 base64가 아니라 정적 URL 기반이다
- `processing`과 `error` 메시지를 UI에서 처리한다

## 테스트용 참고 파일

- 예시 payload:
  - [sample_signer_keypoints.json](/Users/joonwan/S14P31E104/jetson/backend/docs/sample_signer_keypoints.json:1)
  - [sample_signer_keypoints.min.json](/Users/joonwan/S14P31E104/jetson/backend/docs/sample_signer_keypoints.min.json:1)
- 실제 영상에서 추출한 테스트 payload:
  - [감사합니다__8311e7f7e1.json](/Users/joonwan/S14P31E104/jetson/backend/docs/감사합니다__8311e7f7e1.json:1)
  - [감사합니다__8311e7f7e1.min.json](/Users/joonwan/S14P31E104/jetson/backend/docs/감사합니다__8311e7f7e1.min.json:1)
