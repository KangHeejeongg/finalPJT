# MediaPipe → OpenPose 변환 설계 문서

## 1. 프로젝트 개요

### 목적
- React에서 MediaPipe로 추출한 keypoint를 OpenPose 포맷으로 변환
- 변환 결과를 3패널로 시각화 (원본 / MediaPipe / OpenPose)
- 향후 Spring Boot → FastAPI AI 추론 연결을 위한 기반 구조 마련

### 기술 스택
```
Frontend:  React, MediaPipe Holistic
Backend:   Spring Boot, RestTemplate
AI 추론:   FastAPI (추후 연결)
```

---

## 2. 단계별 개발 계획

```
1단계 (현재): React + MediaPipe 시각화 프로토타입
2단계 (추후): Spring Boot 변환 로직 연결
3단계 (추후): FastAPI AI 추론 연결
```

---

## 3. 1단계: React 프로토타입

### 3.1 디렉토리 구조

```
src/
├── hooks/
│   ├── useCamera.js          # 카메라 스트림 연결
│   └── useMediaPipe.js       # MediaPipe Holistic 초기화 및 실행
├── utils/
│   └── keypointConverter.js  # MediaPipe → OpenPose 변환 로직 (핵심)
├── components/
│   ├── RawPanel.jsx          # 패널1: 원본 카메라
│   ├── MediaPipePanel.jsx    # 패널2: MediaPipe keypoint 시각화
│   └── OpenPosePanel.jsx     # 패널3: OpenPose 변환 결과 시각화
└── App.jsx
```

---

### 3.2 데이터 흐름

```
카메라
  ↓
useCamera.js
  - navigator.mediaDevices.getUserMedia()
  - video 엘리먼트에 스트림 연결
  ↓
useMediaPipe.js
  - MediaPipe Holistic 초기화
  - 매 프레임마다 holistic.send()
  - results 콜백 수신
  ↓
results 구조:
  {
    poseLandmarks:      [...33개 객체]
    leftHandLandmarks:  [...21개 객체]
    rightHandLandmarks: [...21개 객체]
    faceLandmarks:      [...478개 객체]
  }
  ↓
keypointConverter.js
  - convertToOpenPose(results, videoWidth, videoHeight)
  ↓
OpenPose JSON 반환
  ↓
3개 패널 렌더링
```

---

### 3.3 keypointConverter.js 상세 설계

#### 변환이 필요한 이유와 방식

| 차이점 | MediaPipe | OpenPose | 변환 방식 |
|--------|-----------|----------|-----------|
| 좌표 단위 | 정규화 (0~1) | 픽셀 | × videoWidth/Height |
| 데이터 구조 | 객체 배열 | 플랫 배열 | x,y,c 순서로 push |
| Pose 개수 | 33개 | 25개 | 인덱스 매핑 테이블 |
| Neck | 없음 | 있음 | (LShoulder + RShoulder) / 2 |
| MidHip | 없음 | 있음 | (LHip + RHip) / 2 |
| Hand 개수 | 21개 | 21개 | 단위 변환만 |
| Face 개수 | 478개 | 70개 | 70개 인덱스 선별 |
| 좌우 기준 | 카메라 기준 | 사람 기준 | x = 1 - x 반전 |
| confidence | 부위마다 다름 | 통일 | Hand/Face는 1.0 고정 |

#### Pose 인덱스 매핑 테이블

```javascript
// OpenPose 인덱스 : MediaPipe 인덱스
const POSE_MAP = [
  { mp: 0  },          // 0:  Nose
  { calc: [11, 12] },  // 1:  Neck       ← 어깨 중간점 계산
  { mp: 12 },          // 2:  RShoulder
  { mp: 14 },          // 3:  RElbow
  { mp: 16 },          // 4:  RWrist
  { mp: 11 },          // 5:  LShoulder
  { mp: 13 },          // 6:  LElbow
  { mp: 15 },          // 7:  LWrist
  { calc: [23, 24] },  // 8:  MidHip     ← 골반 중간점 계산
  { mp: 24 },          // 9:  RHip
  { mp: 26 },          // 10: RKnee
  { mp: 28 },          // 11: RAnkle
  { mp: 23 },          // 12: LHip
  { mp: 25 },          // 13: LKnee
  { mp: 27 },          // 14: LAnkle
  { mp: 5  },          // 15: REye
  { mp: 2  },          // 16: LEye
  { mp: 8  },          // 17: REar
  { mp: 7  },          // 18: LEar
  { mp: 31 },          // 19: LBigToe
  { mp: 17 },          // 20: LSmallToe  ← 근사값
  { mp: 29 },          // 21: LHeel
  { mp: 32 },          // 22: RBigToe
  { mp: 18 },          // 23: RSmallToe  ← 근사값
  { mp: 30 },          // 24: RHeel
];
```

#### Face 70개 선별 인덱스

```javascript
// MediaPipe 478개 중 OpenPose 70개 위치에 해당하는 인덱스
const FACE_70 = [
  // 윤곽선 17개
  127, 234, 93, 58, 172, 136, 149, 148, 152,
  377, 400, 378, 379, 365, 397, 288, 361,
  // 눈썹 10개 (좌5 + 우5)
  70, 63, 105, 66, 107,
  336, 296, 334, 293, 300,
  // 코 9개
  168, 197, 5, 4, 75, 97, 2, 326, 290,
  // 눈 12개 (좌6 + 우6)
  33, 160, 158, 133, 153, 144,
  362, 385, 387, 263, 373, 380,
  // 입술 20개
  61, 185, 40, 39, 37, 0, 267, 269, 270, 409,
  291, 375, 321, 405, 314, 17, 84, 181, 91, 146,
  // 동공 2개
  468, 473
];
```

#### 변환 함수 시그니처

```javascript
// 메인 변환 함수
export function convertToOpenPose(results, videoWidth, videoHeight)
// 반환값: OpenPose JSON 객체

// 내부 함수
function convertPose(landmarks, W, H)       // Pose 25개 변환
function convertHand(landmarks, W, H)       // Hand 21개 변환
function convertFace(landmarks, W, H)       // Face 70개 선별 변환
function calcMidpoint(lmA, lmB, W, H)      // Neck/MidHip 계산
function mirrorX(x)                         // 좌우 반전 (1 - x)
```

#### 최종 반환 포맷 (PDF 기준)

```javascript
{
  version: 1.3,
  people: [{
    person_id: -1,
    pose_keypoints_2d:       [...],  // 25개 × [x, y, c]     = 75개 값
    face_keypoints_2d:       [...],  // 70개 × [x, y, c]     = 210개 값
    hand_left_keypoints_2d:  [...],  // 21개 × [x, y, c]     = 63개 값
    hand_right_keypoints_2d: [...],  // 21개 × [x, y, c]     = 63개 값
    pose_keypoints_3d:       [...],  // 25개 × [x, y, z, c]  = 100개 값
    face_keypoints_3d:       [...],  // 70개 × [x, y, z, c]  = 280개 값
    hand_left_keypoints_3d:  [...],  // 21개 × [x, y, z, c]  = 84개 값
    hand_right_keypoints_3d: [...],  // 21개 × [x, y, z, c]  = 84개 값
  }]
}
```

> **참고**: 단일 카메라 환경이라 3D 좌표는 MediaPipe z값 기반 근사값 사용.
> 수어 분류 목적에서는 2D 만으로 충분.

---

### 3.4 useMediaPipe.js 설계

```javascript
// 초기화 옵션
const holisticOptions = {
  modelComplexity: 1,
  smoothLandmarks: true,
  refineFaceLandmarks: true,     // Face 468 → 478 (iris 포함)
  minDetectionConfidence: 0.5,
  minTrackingConfidence: 0.5,
};

// 반환값
return {
  results,        // MediaPipe 원본 결과
  openPoseData,   // 변환된 OpenPose JSON
  isLoading,      // 모델 로딩 상태
};
```

---

### 3.5 컴포넌트 설계

#### App.jsx

```jsx
// 전체 레이아웃
// useMediaPipe 훅으로 results, openPoseData 수신
// 3개 패널에 데이터 전달

<div className="panels">
  <RawPanel videoRef={videoRef} />
  <MediaPipePanel results={results} />
  <OpenPosePanel openPoseData={openPoseData} />
</div>
```

#### RawPanel.jsx
```
역할: 원본 카메라 영상 표시
입력: videoRef
출력: canvas에 미러 영상 렌더링
```

#### MediaPipePanel.jsx
```
역할: MediaPipe keypoint 시각화
입력: results (MediaPipe 원본)
출력:
  - Pose 연결선 (초록)
  - Hand 연결선 (청록)
  - Face 메시 (주황)
  - 검출 포인트 수 표시
사용 라이브러리: @mediapipe/drawing_utils
```

#### OpenPosePanel.jsx
```
역할: OpenPose 변환 결과 시각화
입력: openPoseData
출력:
  - Pose 연결선 + 인덱스 번호 (빨강)
  - Hand 연결선 + 점 (노랑)
  - Face 점 (보라)
  - JSON 미리보기
직접 canvas 2D API로 렌더링
```

---

## 4. 2단계: Spring Boot 연결 (추후)

> 프로토타입 확인 후 진행

### 4.1 추가 변경 사항

```
React:
  변환 로직 제거 (keypointConverter.js 사용 중단)
  MediaPipe 원본 → Spring으로 POST

Spring Boot:
  MediaPipe JSON 수신
  keypointConverter 로직 Java로 포팅
  OpenPose JSON 반환
```

### 4.2 API 설계

```
POST /api/keypoint/convert

Request Body:
  {
    poseLandmarks:      [...],
    leftHandLandmarks:  [...],
    rightHandLandmarks: [...],
    faceLandmarks:      [...],
    videoWidth:         1280,
    videoHeight:        720
  }

Response Body:
  {
    version: 1.3,
    people: [{ ... }]
  }
```

### 4.3 Spring Boot 패키지 구조

```
com.safepole.keypoint/
├── controller/
│   └── KeypointController.java
├── service/
│   └── KeypointConvertService.java   # 변환 핵심 로직
├── dto/
│   ├── MediaPipeDTO.java             # Request
│   └── OpenPoseDTO.java              # Response
└── constants/
    └── KeypointMappingConstants.java # POSE_MAP, FACE_70 상수
```

### 4.4 의존성

```gradle
dependencies {
    implementation 'org.springframework.boot:spring-boot-starter-web'
    compileOnly 'org.projectlombok:lombok'
    annotationProcessor 'org.projectlombok:lombok'
    testImplementation 'org.springframework.boot:spring-boot-starter-test'
}
```

> RestTemplate은 spring-boot-starter-web에 포함.
> WebClient (webflux) 불필요 - 단순 변환 API라 동기 처리로 충분.

---

## 5. 3단계: FastAPI AI 추론 연결 (추후)

> 수어 분류 모델 준비 후 진행

### 5.1 전체 아키텍처

```
[React]                [Spring Boot]              [FastAPI]
  카메라                 MediaPipe 수신              OpenPose 수신
  ↓                      ↓                           ↓
  MediaPipe 추출    →    OpenPose 변환          →    AI 모델 추론
  (원본 전송)             ↓                           ↓
                         FastAPI 호출                분류 결과 반환
                         (RestTemplate)
                         ↓
                    결과 React 반환
```

### 5.2 Spring → FastAPI 호출

```java
// RestTemplate 사용 (동기)
@Service
public class FastApiClient {
    private final RestTemplate restTemplate;
    private final String fastApiUrl = "http://localhost:8000";

    public InferenceResult inference(OpenPoseDTO openPoseDTO) {
        return restTemplate.postForObject(
            fastApiUrl + "/inference",
            openPoseDTO,
            InferenceResult.class
        );
    }
}
```

---

## 6. 핵심 변환 로직 요약

```
1. 좌표 단위:   x * videoWidth,  y * videoHeight
2. 좌우 반전:   mirroredX = (1 - x) * videoWidth
3. Neck:        (LShoulder + RShoulder) / 2
4. MidHip:      (LHip + RHip) / 2
5. Hand:        인덱스 동일, 단위만 변환
6. Face:        478개 중 70개 인덱스 선별
7. confidence:  Pose → visibility 그대로
                Hand/Face → 검출 1.0, 미검출 0
8. 미검출:      x=0, y=0, c=0
```
