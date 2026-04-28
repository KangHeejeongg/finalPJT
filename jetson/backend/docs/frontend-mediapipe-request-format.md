# Frontend MediaPipe 요청 형식 문서

## 1. 목적

이 문서는 `dashbord/converter` 백엔드가 프론트엔드(`dashbord/converter_front`)에서 전달받는 MediaPipe 데이터 형식을 정리한다.

프론트엔드는 브라우저에서 MediaPipe Holistic을 실행한 뒤, 프레임별 landmark 데이터를 JSON으로 만들어 Spring Boot 백엔드에 전송한다. 백엔드는 이 데이터를 `MediaPipeRequestDTO` 또는 `RecordRequestDTO`로 수신한 뒤 OpenPose 1.3 포맷으로 변환하거나 FastAPI 추론 서버로 전달한다.

---

## 2. 전체 데이터 흐름

```
브라우저 카메라 / 녹화 영상
  ↓
MediaPipe Holistic
  ↓
MediaPipe results
  {
    poseLandmarks,
    leftHandLandmarks,
    rightHandLandmarks,
    faceLandmarks
  }
  ↓
프론트엔드 JSON 변환
  ↓
Spring Boot API
  - POST /api/keypoint/convert
  - POST /api/keypoint/record
  - POST /api/inference
  - POST /api/inference/record
```

현재 프론트엔드의 녹화 플로우는 녹화된 WebM 영상을 30fps 기준으로 다시 읽고, 각 프레임마다 MediaPipe Holistic을 실행해 `frames` 배열을 만든다.

관련 프론트 코드:

- `dashbord/converter_front/src/hooks/useHolistic.js`
- `dashbord/converter_front/src/App.jsx`

관련 백엔드 DTO:

- `MediaPipeRequestDTO`
- `LandmarkDTO`
- `RecordRequestDTO`
- `RecordResponseDTO`

---

## 3. 단일 프레임 요청 형식

단일 프레임 MediaPipe 데이터는 `MediaPipeRequestDTO` 형식으로 전달된다.

### 3.1 사용 API

| Method | URL | 설명 |
|--------|-----|------|
| POST | `/api/keypoint/convert` | 단일 프레임 MediaPipe 데이터를 OpenPose 1.3 JSON으로 변환 |
| POST | `/api/inference` | 단일 프레임 MediaPipe 데이터를 OpenPose로 변환 후 FastAPI 추론 서버로 전달 |

### 3.2 Request Body

```json
{
  "poseLandmarks": [
    {
      "x": 0.5123,
      "y": 0.2345,
      "z": -0.1234,
      "visibility": 0.9987
    }
  ],
  "leftHandLandmarks": [
    {
      "x": 0.4123,
      "y": 0.5345,
      "z": -0.0234,
      "visibility": 0.0
    }
  ],
  "rightHandLandmarks": [
    {
      "x": 0.6123,
      "y": 0.5345,
      "z": -0.0334,
      "visibility": 0.0
    }
  ],
  "faceLandmarks": [
    {
      "x": 0.5023,
      "y": 0.2145,
      "z": -0.0134,
      "visibility": 0.0
    }
  ],
  "videoWidth": 640,
  "videoHeight": 360
}
```

### 3.3 필드 설명

| 필드 | 타입 | 개수 | 설명 |
|------|------|------|------|
| `poseLandmarks` | `LandmarkDTO[]` | 최대 33개 | MediaPipe Pose landmark |
| `leftHandLandmarks` | `LandmarkDTO[]` | 최대 21개 | MediaPipe 왼손 landmark |
| `rightHandLandmarks` | `LandmarkDTO[]` | 최대 21개 | MediaPipe 오른손 landmark |
| `faceLandmarks` | `LandmarkDTO[]` | 최대 478개 | MediaPipe Face landmark. `refineFaceLandmarks: true` 사용 |
| `videoWidth` | `number` | 1개 | MediaPipe 처리 기준 영상 너비. 현재 프론트 기본값은 `640` |
| `videoHeight` | `number` | 1개 | MediaPipe 처리 기준 영상 높이. 현재 프론트 기본값은 `360` |

랜드마크가 검출되지 않은 부위는 프론트에서 빈 배열(`[]`)로 보낸다.

---

## 4. LandmarkDTO 형식

각 landmark는 아래 형식으로 전달된다.

```json
{
  "x": 0.5123,
  "y": 0.2345,
  "z": -0.1234,
  "visibility": 0.9987
}
```

| 필드 | 타입 | 설명 |
|------|------|------|
| `x` | `double` | 정규화된 x 좌표. MediaPipe 기준 `0.0 ~ 1.0` |
| `y` | `double` | 정규화된 y 좌표. MediaPipe 기준 `0.0 ~ 1.0` |
| `z` | `double` | MediaPipe가 제공하는 상대 깊이값 |
| `visibility` | `double` | Pose 전용 신뢰도. Hand/Face는 visibility가 없으므로 현재 백엔드에서는 `0.0`이어도 무방 |

백엔드는 `x`, `y`를 픽셀 좌표로 변환할 때 `videoWidth`, `videoHeight`를 사용한다.

```java
xPixel = (1.0 - x) * videoWidth
yPixel = y * videoHeight
```

`x`는 MediaPipe 카메라 기준과 OpenPose 사람 기준의 좌우 차이를 맞추기 위해 백엔드에서 좌우 반전한다.

---

## 5. 녹화 프레임 요청 형식

녹화된 전체 프레임은 `RecordRequestDTO` 형식으로 전달된다.

### 5.1 사용 API

| Method | URL | 설명 |
|--------|-----|------|
| POST | `/api/keypoint/record` | 여러 프레임의 MediaPipe 데이터를 OpenPose 1.3 JSON 배열로 변환 |
| POST | `/api/inference/record` | 여러 프레임의 MediaPipe 데이터를 OpenPose로 변환 후 FastAPI 추론 서버로 전달 |

### 5.2 Request Body

```json
{
  "frames": [
    {
      "poseLandmarks": [],
      "leftHandLandmarks": [],
      "rightHandLandmarks": [],
      "faceLandmarks": [],
      "videoWidth": 640,
      "videoHeight": 360
    }
  ]
}
```

`frames` 배열의 각 원소는 단일 프레임 요청 형식인 `MediaPipeRequestDTO`와 동일하다.

현재 프론트엔드는 다음 상수를 사용해 프레임을 생성한다.

```javascript
const RECORD_FPS = 30;
const VIDEO_W = 640;
const VIDEO_H = 360;
```

프론트엔드 전송 코드의 핵심 형태는 아래와 같다.

```javascript
const frames = mpFrames.map(res => ({
  poseLandmarks:      res.poseLandmarks      ?? [],
  leftHandLandmarks:  res.leftHandLandmarks  ?? [],
  rightHandLandmarks: res.rightHandLandmarks ?? [],
  faceLandmarks:      res.faceLandmarks      ?? [],
  videoWidth:  640,
  videoHeight: 360,
}));

await fetch('http://localhost:8080/api/keypoint/record', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ frames }),
});
```

---

## 6. 백엔드 수신 DTO

### 6.1 MediaPipeRequestDTO

```java
public class MediaPipeRequestDTO {
    private List<LandmarkDTO> poseLandmarks;
    private List<LandmarkDTO> leftHandLandmarks;
    private List<LandmarkDTO> rightHandLandmarks;
    private List<LandmarkDTO> faceLandmarks;
    private int videoWidth;
    private int videoHeight;
}
```

### 6.2 LandmarkDTO

```java
public class LandmarkDTO {
    private double x;
    private double y;
    private double z;
    private double visibility;
}
```

### 6.3 RecordRequestDTO

```java
public class RecordRequestDTO {
    private List<MediaPipeRequestDTO> frames;
}
```

---

## 7. 백엔드 변환 결과 형식

`/api/keypoint/convert`와 `/api/keypoint/record`는 MediaPipe 원본을 OpenPose 1.3 포맷으로 변환해서 응답한다.

### 7.1 단일 프레임 응답

```json
{
  "version": 1.3,
  "people": [
    {
      "person_id": -1,
      "pose_keypoints_2d": [],
      "face_keypoints_2d": [],
      "hand_left_keypoints_2d": [],
      "hand_right_keypoints_2d": [],
      "pose_keypoints_3d": [],
      "face_keypoints_3d": [],
      "hand_left_keypoints_3d": [],
      "hand_right_keypoints_3d": []
    }
  ]
}
```

### 7.2 녹화 프레임 응답

```json
{
  "receivedFrameCount": 90,
  "frames": [
    {
      "version": 1.3,
      "people": []
    }
  ]
}
```

### 7.3 OpenPose 배열 길이

| 필드 | 구조 | 값 개수 |
|------|------|---------|
| `pose_keypoints_2d` | 25개 x `[x, y, c]` | 75 |
| `face_keypoints_2d` | 70개 x `[x, y, c]` | 210 |
| `hand_left_keypoints_2d` | 21개 x `[x, y, c]` | 63 |
| `hand_right_keypoints_2d` | 21개 x `[x, y, c]` | 63 |
| `pose_keypoints_3d` | 25개 x `[x, y, z, c]` | 100 |
| `face_keypoints_3d` | 70개 x `[x, y, z, c]` | 280 |
| `hand_left_keypoints_3d` | 21개 x `[x, y, z, c]` | 84 |
| `hand_right_keypoints_3d` | 21개 x `[x, y, z, c]` | 84 |

검출되지 않은 부위는 백엔드 변환 결과에서 `0.0`으로 채워진 배열로 반환된다.

---

## 8. 주의사항

- `Content-Type`은 반드시 `application/json`으로 전송한다.
- `poseLandmarks`, `leftHandLandmarks`, `rightHandLandmarks`, `faceLandmarks`는 `null`보다 빈 배열(`[]`)로 보내는 것을 권장한다.
- `videoWidth`, `videoHeight`는 좌표 변환에 직접 사용되므로 프론트에서 MediaPipe 처리에 사용한 해상도와 동일해야 한다.
- Pose의 `visibility`는 변환 결과의 confidence 값으로 사용된다.
- Hand와 Face는 MediaPipe에서 visibility를 제공하지 않으므로 백엔드는 검출된 경우 confidence를 `1.0`으로 처리한다.
- 현재 백엔드는 단일 사람 기준으로 `people[0]`만 생성하며 `person_id`는 `-1`이다.
