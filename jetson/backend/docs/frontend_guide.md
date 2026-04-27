# 프론트엔드 개발 가이드

이 문서는 프론트엔드 개발자가 WebSocket 서버와 통신하는 클라이언트를 개발할 때 필요한 모든 정보를 담고 있습니다.

---

## 엔드포인트

| 역할 | 주소 |
|---|---|
| 청인 (상담원) | `ws://host:8000/ws/hearing` |
| 농인 | `ws://host:8000/ws/deaf` |

- 각 역할당 **동시 접속 1개**만 유지됩니다.
- 같은 역할로 새 연결이 들어오면 기존 연결은 자동으로 끊깁니다.

---

## 연결 흐름

```
클라이언트 접속
      ↓
서버 → { type: "connected", role: "hearing" }        ← 내 역할 확인
      ↓ (상대방이 이미 접속 중이면)
서버 → { type: "peer_connected", role: "deaf" }       ← 상대방 접속 상태 확인
```

상대방이 나중에 접속하면:
```
서버 → { type: "peer_connected", role: "deaf" }
```

상대방이 끊기면:
```
서버 → { type: "peer_disconnected", role: "deaf" }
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

- `format`: `"webm"` / `"mp4"` / `"wav"` 등 실제 오디오 포맷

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
  "source": "deaf",
  "gloss": "병원 어디",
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

오디오 재생 예시 (JavaScript):
```js
const bytes = atob(msg.audio.data);
const arr = new Uint8Array(bytes.length);
for (let i = 0; i < bytes.length; i++) arr[i] = bytes.charCodeAt(i);
const blob = new Blob([arr], { type: msg.audio.content_type });
new Audio(URL.createObjectURL(blob)).play();
```

---

## 농인 클라이언트

### 송신 메시지

#### 수어 키포인트 전송
```json
{
  "type": "deaf_keypoints",
  "keypoints": [
    { "x": 0.10, "y": 0.25, "z": 0.0 },
    { "x": 0.15, "y": 0.30, "z": 0.0 }
  ]
}
```

- `keypoints`: MediaPipe로 추출한 좌표 배열
- 각 원소는 `{ x: float, y: float, z: float }` (정규화 좌표, 0.0 ~ 1.0)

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

#### 상대방 미접속
```json
{
  "type": "peer_unavailable",
  "target": "deaf",
  "message": "deaf client is not connected"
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
| `peer_connected` | 농인 접속 |
| `peer_disconnected` | 농인 연결 끊김 |
| `peer_unavailable` | 농인 미접속 상태에서 메시지 전송 시 |
| `processing` | AI 처리 중 |
| `sign_to_speech_result` | 농인 수어 → 음성 변환 결과 |
| `error` | 에러 |
| `pong` | Ping 응답 |

### 농인 송신
| type | 설명 |
|---|---|
| `deaf_keypoints` | 수어 키포인트 전송 |
| `ping` | 연결 확인 |

### 농인 수신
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
