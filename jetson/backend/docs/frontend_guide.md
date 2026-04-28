# 프론트엔드 개발 가이드

이 문서는 프론트엔드 개발자가 WebSocket 서버와 통신하는 클라이언트를 개발할 때 필요한 모든 정보를 담고 있습니다.

---

## 엔드포인트

| 역할 | 주소 |
|---|---|
| 청인 (상담원) | `ws://host:8000/ws/hearing` |
| 수어 사용자 | `ws://host:8000/ws/signer` |

- 각 역할당 **동시 접속 1개**만 유지됩니다.
- 같은 역할로 새 연결이 들어오면 기존 연결은 자동으로 끊깁니다.

---

## 연결 흐름

```
클라이언트 접속
      ↓
서버 → { type: "connected", role: "hearing" }        ← 내 역할 확인
      ↓ (상대방이 이미 접속 중이면)
서버 → { type: "peer_connected", role: "signer" }       ← 상대방 접속 상태 확인
```

상대방이 나중에 접속하면:
```
서버 → { type: "peer_connected", role: "signer" }
```

상대방이 끊기면:
```
서버 → { type: "peer_disconnected", role: "signer" }
```

---

## 메시지 구조

모든 메시지는 JSON이며 반드시 `type` 필드를 포함합니다.

---

## 청인 클라이언트

### 송신 메시지

#### 텍스트 입력
```json
{
  "type": "hearing_text",
  "text": "어디로 가고 싶으세요?"
}
```

#### 음성 입력
```json
{
  "type": "hearing_audio",
  "audio_base64": "base64로 인코딩된 오디오 데이터",
  "format": "webm"
}
```

- `audio_base64`: 녹음 종료 후 전체 오디오 바이너리를 Base64로 인코딩한 문자열
- `format`: 실제 오디오 포맷. `"webm"` 또는 `"wav"`만 지원합니다
- 청인 클라이언트는 오디오를 청크로 나누지 않고, 녹음이 끝난 뒤 전체 데이터를 한 번에 전송합니다

#### Ping (연결 확인)
```json
{ "type": "ping" }
```

---

### 수신 메시지

#### 수어 변환 결과 (농인에게서 온 결과)
```json
{
  "type": "sign_to_speech_result",
  "source": "signer",
  "glosses": ["병원", "어디"],
  "korean": "병원이 어디에 있나요?",
  "audio": {
    "format": "mp3",
    "encoding": "base64",
    "content_type": "audio/mpeg",
    "byte_length": 1234,
    "data": "base64로 인코딩된 mp3 데이터"
  }
}
```

- `glosses`: 수어 인식 결과 글로스 배열
- `korean`: 청인 화면에 표시할 최종 한국어 문장
- `audio`: 청인 화면에서 반복 재생할 MP3 음성 데이터

오디오 재생 예시 (JavaScript):
```js
const bytes = atob(msg.audio.data);
const arr = new Uint8Array(bytes.length);
for (let i = 0; i < bytes.length; i++) arr[i] = bytes.charCodeAt(i);
const blob = new Blob([arr], { type: msg.audio.content_type });
new Audio(URL.createObjectURL(blob)).play();
```

---

## 수어 사용자 클라이언트

### 송신 메시지

#### 수어 키포인트 전송
```json
{
  "type": "signer_keypoints",
  "frames": [
    {
      "poseLandmarks": [
        { "x": 0.10, "y": 0.25, "z": 0.0, "visibility": 0.99 }
      ],
      "leftHandLandmarks": [
        { "x": 0.20, "y": 0.35, "z": 0.0, "visibility": 0.0 }
      ],
      "rightHandLandmarks": [
        { "x": 0.30, "y": 0.45, "z": 0.0, "visibility": 0.0 }
      ],
      "faceLandmarks": [
        { "x": 0.40, "y": 0.15, "z": 0.0, "visibility": 0.0 }
      ],
      "videoWidth": 640,
      "videoHeight": 360
    }
  ]
}
```

- `frames`: 녹화 종료 후 전송하는 MediaPipe 프레임 시퀀스
- 각 프레임은 `poseLandmarks`, `leftHandLandmarks`, `rightHandLandmarks`, `faceLandmarks`, `videoWidth`, `videoHeight`를 포함합니다
- 각 landmark 원소는 `{ x: float, y: float, z: float, visibility: float }` 형식이며, `x`, `y`는 정규화 좌표입니다
- `frames`가 비어 있거나 필수 필드가 누락되면 서버는 `error` 메시지로 요청을 거절합니다

#### Ping (연결 확인)
```json
{ "type": "ping" }
```

---

### 수신 메시지

#### 수어 변환 결과 (청인에게서 온 결과)
```json
{
  "type": "speech_to_sign_result",
  "source": "hearing",
  "korean": "어디로 가고 싶으세요?",
  "glosses": ["장소", "가다", "원하다"],
  "gloss_str": "장소 가다 원하다",
  "keypoint_sequence": [
    {
      "frame_index": 0,
      "pose": [
        { "x": 0.0, "y": 0.0, "z": 0.0 }
      ],
      "left_hand": [
        { "x": 0.0, "y": 0.0, "z": 0.0 }
      ],
      "right_hand": [
        { "x": 0.0, "y": 0.0, "z": 0.0 }
      ]
    }
  ]
}
```

- `keypoint_sequence`: 프레임 단위 골격 시퀀스
  - `pose`: 33개 랜드마크 (MediaPipe Pose)
  - `left_hand`: 21개 랜드마크 (MediaPipe Hand)
  - `right_hand`: 21개 랜드마크 (MediaPipe Hand)

---

## 공통 수신 메시지

모든 클라이언트(청인/농인)가 받을 수 있는 메시지입니다.

#### 처리 중 알림
```json
{
  "type": "processing",
  "pipeline": "speech_to_sign"
}
```
AI 파이프라인이 결과를 생성 중일 때 먼저 옵니다. 로딩 UI를 표시할 때 활용하세요.

- `pipeline` 값: `"speech_to_sign"` / `"sign_to_speech"`
- 이 메시지는 요청을 보낸 클라이언트 본인에게 전달됩니다
- `speech_to_sign`: 청인 화면에 로딩 UI 표시
- `sign_to_speech`: 수어 사용자 화면에 로딩 UI 표시

#### 상대방 미접속
```json
{
  "type": "peer_unavailable",
  "target": "signer",
  "message": "signer client is not connected"
}
```
메시지를 보냈는데 상대방이 연결되어 있지 않을 때 수신합니다.

#### 에러
```json
{
  "type": "error",
  "message": "unknown message type: foo"
}
```

수어 입력 흐름에서는 아래와 같은 에러 메시지를 받을 수 있습니다.

- `invalid JSON payload`
- `'frames' must be a list`
- `'frames' must include at least one frame`
- `invalid sign_to_speech result payload`
- `sign_to_speech pipeline failed`
- `unexpected signer websocket error`

청인 입력 흐름에서는 아래와 같은 에러 메시지를 받을 수 있습니다.

- `invalid JSON payload`
- `'text' must be a non-empty string`
- `'audio_base64' must be a non-empty string`
- `'format' must be provided`
- `'format' must be one of: wav, webm`
- `invalid speech_to_sign result payload`
- `speech_to_sign pipeline failed`
- `unexpected hearing websocket error`

#### Pong
```json
{ "type": "pong" }
```

---

## 전체 메시지 타입 요약

### 청인 송신
| type | 설명 |
|---|---|
| `hearing_text` | 텍스트 입력 |
| `hearing_audio` | 음성 입력 (base64) |
| `ping` | 연결 확인 |

### 청인 수신
| type | 설명 |
|---|---|
| `connected` | 접속 성공 |
| `peer_connected` | 수어 사용자 접속 |
| `peer_disconnected` | 수어 사용자 연결 끊김 |
| `peer_unavailable` | 수어 사용자 미접속 상태에서 메시지 전송 시 |
| `processing` | AI 처리 중 |
| `sign_to_speech_result` | 수어 사용자 수어 → 음성 변환 결과 |
| `error` | 에러 |
| `pong` | Ping 응답 |

### 수어 사용자 송신
| type | 설명 |
|---|---|
| `signer_keypoints` | 수어 MediaPipe 프레임 시퀀스 전송 |
| `ping` | 연결 확인 |

### 수어 사용자 수신
| type | 설명 |
|---|---|
| `connected` | 접속 성공 |
| `peer_connected` | 청인 접속 |
| `peer_disconnected` | 청인 연결 끊김 |
| `peer_unavailable` | 청인 미접속 상태에서 메시지 전송 시 |
| `processing` | AI 처리 중 |
| `speech_to_sign_result` | 청인 음성 → 수어 골격 시퀀스 변환 결과 |
| `error` | 에러 |
| `pong` | Ping 응답 |

---

## JavaScript 연동 예시

```js
const ws = new WebSocket('ws://localhost:8000/ws/hearing');

ws.onopen = () => {
  console.log('연결됨');
};

ws.onmessage = (e) => {
  const msg = JSON.parse(e.data);

  switch (msg.type) {
    case 'connected':
      console.log('내 역할:', msg.role);
      break;

    case 'peer_connected':
      console.log('상대방 접속:', msg.role);
      break;

    case 'peer_disconnected':
      console.log('상대방 연결 끊김:', msg.role);
      break;

    case 'processing':
      console.log('AI 처리 중:', msg.pipeline);
      break;

    case 'sign_to_speech_result':
      console.log('수어 변환 결과:', msg.korean);
      playAudio(msg.audio);
      break;

    case 'error':
      console.error('에러:', msg.message);
      break;
  }
};

ws.onclose = () => {
  console.log('연결 끊김');
};

// 텍스트 전송
function sendText(text) {
  ws.send(JSON.stringify({
    type: 'hearing_text',
    text,
  }));
}

// 오디오 재생
function playAudio(audio) {
  const bytes = atob(audio.data);
  const arr = new Uint8Array(bytes.length);
  for (let i = 0; i < bytes.length; i++) arr[i] = bytes.charCodeAt(i);
  const blob = new Blob([arr], { type: audio.content_type });
  new Audio(URL.createObjectURL(blob)).play();
}
```

---

## 개발 시 주의사항

1. **상대방 접속 확인 후 메시지 전송**: `peer_connected` 수신 전에 메시지를 보내면 `peer_unavailable` 에러가 옵니다.

2. **processing 수신 후 결과 대기**: AI 처리 시간이 걸릴 수 있으므로 `processing`을 받으면 로딩 상태를 표시하고 결과를 기다리세요.

3. **연결 끊김 재시도**: 서버는 재연결 로직을 제공하지 않습니다. 클라이언트에서 `onclose` 시 재연결 처리를 구현하세요.
