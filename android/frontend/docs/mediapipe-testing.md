# MediaPipe 실기기 동작·메모리 안정성 테스트 가이드

> 모바일 `useMediaPipeKeypoints` 훅의 실기기(Android) 동작 확인 + 장시간 메모리 모니터링 절차.
> 카메라 통합(SignerInputScreen plumbing) 후 본격 검증.

---

## 1. 사전 조건

- Android 폰 (USB 디버깅 활성)
- Expo Go (또는 Dev Client) 설치
- 같은 LAN(와이파이/핫스팟)에서 PC ↔ 폰 도달 가능
- 카메라 권한 사전 허용 (PermissionScreen에서 받음)

---

## 2. 실기기 동작 확인 (마운트·init)

### 2-1. 훅 로드 검증
폰에서 SignerInputScreen 진입 → `useMediaPipeKeypoints` 마운트.

기대 동작 — 콘솔 (`expo start` 터미널 또는 Hermes Debugger):
- 정상: 로그 없음 (init 성공 → `isReady = true`)
- 실패: `[useMediaPipeKeypoints] 초기화 실패: <에러>` 출력

### 2-2. 잠재 한계 — `@mediapipe/tasks-vision`은 web SDK
- WebAssembly 기반. RN의 Hermes 엔진은 wasm 미지원.
- 마운트 자체가 fail할 가능성 큼 (`FilesetResolver.forVisionTasks` 단계에서 throw).
- 실패 시 init catch에서 `errorMessage` set, 사용자에겐 "수어 인식 준비에 실패했습니다." 노출.

### 2-3. 동작 안 할 때 escalation 옵션
1. **A2-native** — 팀의 Kotlin MediaPipe 코드를 RN native module로 wrap. Expo Go 깨짐 → prebuild + Dev Client.
2. **A1** — `react-native-vision-camera` v3+ + Frame Processor (JSI) + MediaPipe. 메모리 효율 가장 좋음. prebuild 필수.
3. **B** — 영상 자체를 백엔드 업로드 → 서버에서 MediaPipe 추출. 모바일 부담 0. 백엔드 합의 필요.

각 옵션 영향은 `react_native_mediapipe_guide.md` §3·§7 참조.

---

## 3. 장시간 메모리 모니터링 (10분 이상)

### 3-1. 측정 도구
- **Android Studio Profiler** (가장 정확)
  - 폰 USB 연결 → Android Studio → Profiler → Memory
  - Native + Java Heap 변화 추적
- **`__DEV__` 콘솔** (간이 측정)
  - `debugLogFrames(frames)` 호출로 frames 수 + landmark 수 출력
  - extraction 완료 시점마다 `framesCountRef.current` 콘솔 출력

### 3-2. 시나리오
1. 5~10초 녹화 × 60회 반복 (10분 분량)
2. 각 회마다:
   - SignerInput Idle → Recording → 자동 stop (maxDurationSec) → cancel/stop 호출
3. 종료 후 메모리 사용량이 시작 시점 ± 10MB 이내로 회수되는지 확인

### 3-3. 누수 의심 신호
- 회차마다 메모리 누적 증가 (회수 안 됨)
- `framesCountRef.current`가 stop 후에도 0으로 reset 안 됨
- GL/GPU 텍스처 native side 참조 — Profiler의 Native Heap 항목 모니터링

### 3-4. 누수 발견 시 1차 조치
- `useMediaPipeKeypoints` cleanup에서 `pose.close()` / `hand.close()` 호출되는지 확인 (이미 적용)
- `MAX_FRAMES = 300` cap 도달 여부 확인 (frames 안 비워지는 케이스 잡힘)
- `stopExtraction` 후 `framesRef = []` 즉시 비움 (chunk 4 적용)

---

## 4. 좌표 데이터 포맷 검증

`stopExtraction` 결과 받은 직후:

```typescript
import { debugLogFrames } from '@/hooks/useMediaPipeKeypoints';

const frames = mp.stopExtraction();
debugLogFrames(frames);
```

기대 출력 (`__DEV__`):
```
[mediapipe] frames 추출 완료 {
  count: 150,                  // 10초 @ 15fps
  poseCount: 33,               // pose landmark
  leftHandCount: 21,           // hand landmark (한쪽)
  rightHandCount: 21,
  faceCount: 0,                // 모바일 가드로 disable
  videoWidth: 1280,            // 카메라 해상도
  videoHeight: 720,
}
```

→ count·landmark 수 정상이면 `lib/api/types.ts`의 `SignerFrame` 정합 OK.
→ pose/hand count가 0 또는 NaN이면 카메라 frame 추출(plumbing) 단계 점검.

---

## 5. 카메라 통합(plumbing) 후 추가 확인 사항

`useMediaPipeKeypoints`의 `captureFrame` 내부에 expo-camera frame 추출 코드 plumbing 후:

- `pose.detectForVideo(frameSource, timestamp)` 호출이 실 좌표 반환하는지
- handedness(`Left`/`Right`) 분류가 카메라 미러링 방향과 맞는지
- `videoWidth`/`videoHeight`가 카메라 해상도로 채워지는지

---

## 6. 백엔드 송신 검증

`signToSpeech(frames)` 호출 후:
- Spring 200 OK 응답
- 응답 `glosses` 배열에 한국어 단어 포함

운영 FastAPI(RunPod) 가리키는 환경에서 검증 (`backend-local-setup.md` §2-B 참조).
