# 3D Avatar Module

이 폴더는 실시간 음성-수어 양방향 번역 서비스에서 **청인 -> 농인 방향(A 방향)의 최종 출력 경험**을 담당한다.

서버가 STT, 한국어-수어 어순 변환, 수어 에셋 검색을 끝내면, 3D 모듈은 전달받은 keypoint sequence를 아바타가 재생 가능한 동작으로 변환하고 렌더링한다.

현재 작업의 핵심은 3D 아바타가 수어 keypoint를 자연스럽고 안정적으로 재생하도록 만드는 것이다. 하체는 현재 범위에서 제외한다.

## Service Role

전체 서비스 흐름은 다음과 같다.

```text
A 방향: 음성 -> 텍스트 -> 수어 어순 변환 -> 수어 에셋 검색/보간 -> 3D/2.5D 아바타 렌더링
B 방향: 수어 영상 -> keypoint 추출 -> 수어 인식 -> 텍스트 -> 음성/자막
```

3D 모듈의 직접 책임 범위는 A 방향 후반부다.

- 단어 단위 keypoint asset을 문장 sequence로 합성한다.
- 단어 경계가 튀지 않도록 보간/hold/fallback을 적용한다.
- pose, hand, head, face keypoint를 GLB avatar bone/blendshape로 retargeting한다.
- 원본 sentence keypoint와 word 기반 보간 결과를 비교할 수 있는 viewer를 제공한다.
- Jetson Orin Nano에서 돌아갈 수 있는 runtime 구조를 목표로 한다.

B 방향의 카메라 입력, MediaPipe 추출, SLR 추론은 직접 구현 범위가 아니지만, keypoint schema 호환성은 유지해야 한다.

## Jetson Target

최소 배포 타깃은 **NVIDIA Jetson Orin Nano**이다.

이 말은 모든 학습/전처리를 Jetson에서 해야 한다는 뜻이 아니다. Jetson에는 runtime에 필요한 가벼운 asset과 viewer만 올리는 것을 기본으로 한다.

권장 구분:

```text
대량 데이터 변환/리포트/학습: 개발 PC 또는 서버에서 사전 처리
Jetson runtime: 변환된 sequence asset 로드, lightweight rendering, 필요한 실시간 frame 단위 처리
```

목표:

- 기본 출력 30fps, 필요 시 24fps 또는 20fps fallback
- 오프라인 분석 스크립트는 Jetson 배포에서 제외
- viewer runtime, manifest, 압축된 sequence asset 중심 배포
- 무거운 3D lifting/LLM/STT/TTS는 Jetson 필수 경로로 두지 않음

## Data Strategy

현재 데이터 경로는 두 가지로 분리한다.

### 1. AI Hub OpenPose-like 3D 데이터

기존 작은 JSON은 다음 구조를 가진다.

```json
{
  "version": 1.3,
  "people": {
    "pose_keypoints_2d": [],
    "hand_left_keypoints_2d": [],
    "hand_right_keypoints_2d": [],
    "face_keypoints_2d": [],
    "pose_keypoints_3d": [],
    "hand_left_keypoints_3d": [],
    "hand_right_keypoints_3d": [],
    "face_keypoints_3d": []
  },
  "camparam": {}
}
```

이 데이터는 기존 3D retargeting 경로에서 그대로 사용한다.

```text
AI Hub OpenPose-like 3D JSON
-> sequence manifest
-> viewer/applyFrameData
-> 3D avatar rendering
```

### 2. 정면 COCO-WholeBody 2D 데이터

외부 큰 JSON은 영상 전체 데이터를 포함하고, 프레임별 keypoint는 다음 위치에 있다.

```text
landmarks[n].predictions[0].keypoints
```

해당 배열은 `399 = 133 * 3` 길이로, COCO-WholeBody 133 keypoint의 `[x, y, confidence]` 반복 구조로 본다.

정면 2D만 있는 데이터는 실제 3D depth를 알 수 없으므로, 완전한 3D 복원이 아니라 **2.5D 렌더링 경로**로 처리한다.

```text
COCO-WholeBody 2D JSON
-> OpenPose-like 2D 포맷 변환
-> pseudo-z 부여
-> OpenPose-like 2.5D frameData 생성
-> 기존 viewer에서 재생
```

중요한 판단:

- Jetson MVP에서는 정면 데이터만 사용하는 것이 기본이다.
- 런타임에서 5방향 데이터가 들어올 가능성은 낮다.
- 기존 5방향/3D 기반 보정은 AI Hub 3D 에셋 검증용으로는 의미가 있지만, Jetson MVP 메인 경로는 아니다.
- Jetson MVP 메인 경로는 `정면 COCO-WholeBody 2D -> 2.5D 변환 -> lightweight avatar rendering`이다.

## Path Configuration

맥/윈도우를 오가며 개발할 때는 스크립트의 파일 시스템 경로를 환경변수로 바꿀 수 있다.

주요 변수:

```text
THREE_D_PROJECT_ROOT              # 3D 모듈 루트. 기본값은 현재 scripts 기준 3D 폴더
THREE_D_PUBLIC_ROOT               # public 폴더
THREE_D_PUBLIC_DATA_ROOT          # public/data 폴더
THREE_D_PUBLIC_FRAME_ROOT         # public/data/sequences 폴더
THREE_D_PUBLIC_VIDEO_ROOT         # public/videos/sequences 폴더
THREE_D_GENERATED_ROOT            # generated 폴더
THREE_D_SEQUENCE_MANIFEST         # sequence-manifest.json 경로
THREE_D_SAMPLE_SEQUENCE_MANIFEST  # sample-sequence-manifest.json 경로
THREE_D_TRAINING_DATA_ROOT        # AI Hub Training 루트
THREE_D_MULTIVIEW_LABEL_ROOT      # multiview validation keypoint 루트
```

기존 `TRAINING_DATA_ROOT`, `MULTIVIEW_LABEL_ROOT`도 fallback으로 계속 동작한다.

macOS/zsh 예시:

```bash
export THREE_D_PROJECT_ROOT="/Users/suwon/SSAFY/2학기/자율/S14P31E104/3D"
export THREE_D_TRAINING_DATA_ROOT="/Users/suwon/SSAFY/2학기/자율/수어 영상/1.Training"
```

Windows PowerShell 예시:

```powershell
$env:THREE_D_PROJECT_ROOT="D:\ssafy\3_자율\S14P31E104\3D"
$env:THREE_D_TRAINING_DATA_ROOT="D:\ssafy\3_자율\수어 영상\1.Training"
```

브라우저 런타임에서 다른 manifest URL을 쓰려면 `VITE_SEQUENCE_MANIFEST_PATH`를 사용할 수 있다.

```bash
VITE_SEQUENCE_MANIFEST_PATH=/data/sequence-manifest.json npm run dev
```

## Converter Modules

정면 COCO-WholeBody 데이터를 viewer에 넣으려면 변환 모듈이 필요하다.

구조:

```text
src/converters/
  coco-wholebody-map.js       # COCO 133 index map
  pseudo-depth.js             # 2D -> pseudo-z 휴리스틱
  coco-wholebody-25d.js       # COCO frame -> OpenPose-like 2.5D frameData

scripts/
  convert-coco-wholebody-sequence.mjs
```

변환 모듈의 목표 API:

```js
convertCocoWholeBodyKeypointsToFrameData(flatKeypoints, options)
```

출력은 기존 viewer가 읽는 frameData 구조와 맞춘다.

```json
{
  "version": 1.3,
  "source_type": "coco_wholebody_2d_25d",
  "people": {
    "pose_keypoints_2d": [],
    "face_keypoints_2d": [],
    "hand_left_keypoints_2d": [],
    "hand_right_keypoints_2d": [],
    "pose_keypoints_3d": [],
    "face_keypoints_3d": [],
    "hand_left_keypoints_3d": [],
    "hand_right_keypoints_3d": []
  }
}
```

초기 pseudo-depth 정책:

- 몸통 pose: `z = 0`
- 얼굴: 약한 전방 depth
- 팔꿈치/손목/손가락: 부위별 고정 depth
- 손목이 torso box 또는 얼굴 근처에 있으면 더 앞으로 보정
- 좌우 손이 겹치면 depth를 조금 분리
- confidence가 낮으면 이전 프레임 또는 fallback 사용
- frame 간 z smoothing 적용

## Project Layout

```text
S14P31E104/3D
├─ index.html
├─ compare.html
├─ src/
│  ├─ main.js                         # viewer orchestration, UI, playback, frame application
│  ├─ style.css
│  ├─ compare.js                      # compare page entry
│  ├─ compare.css
│  ├─ compare/
│  │  ├─ manifest-client.js           # compare manifest loading and URL helpers
│  │  ├─ dom-renderer.js              # compare page DOM rendering
│  │  └─ playback-controller.js       # compare iframe playback/message sync
│  ├─ data/
│  │  └─ sequence-store.js            # sequence manifest, active sequence, frame cache
│  ├─ preview/
│  │  └─ keypoint-preview.js          # 2D keypoint canvas and face zoom preview
│  ├─ viewer/
│  │  ├─ keypoint-utils.js            # shared keypoint/vector helpers
│  │  ├─ rig-controller.js            # bone/morph state helpers
│  │  └─ body-motion.js               # torso, arm correction, hand/finger appliers
│  └─ lib/
│     ├─ head-face-strategies.js      # head pose and face expression strategy
│     └─ sen-correction.js            # SEN arm correction features/profile evaluation
├─ public/
│  ├─ data/
│  ├─ models/
│  └─ videos/
├─ scripts/
│  ├─ sync-training-dataset.mjs
│  ├─ build-sen-multiview-labels.mjs
│  ├─ build-sen-correction-dataset.mjs
│  ├─ build-sen-correction-profile.mjs
│  ├─ build-multiview-analysis.mjs
│  ├─ export-compare-assets.py
│  └─ lib/
│     ├─ fs-json.mjs
│     ├─ frame-names.mjs
│     └─ sequence-paths.mjs
├─ sign_interpolator/
├─ generated/
├─ docs/
├─ package.json
└─ vite.config.js
```

## Current Module Responsibilities

### `src/main.js`

Viewer entrypoint다.

- Three.js scene/camera/renderer setup
- GLB avatar load
- UI event binding
- host/compare iframe message handling
- playback orchestration
- `applyFrameData`로 frameData를 avatar에 적용

대형 계산 로직은 대부분 하위 모듈로 분리했다.

### `src/data/sequence-store.js`

- sequence manifest loading/cache
- compare registry loading
- active sequence 선택/조회
- frame JSON fetch/cache
- frame name/index/number 계산
- random middle frame 선택

### `src/preview/keypoint-preview.js`

- keypoint canvas rendering
- reference/video face crop
- keypoint face zoom preview

### `src/viewer/rig-controller.js`

- bone 등록
- bind rotation 저장
- bone quaternion 적용
- pose reset
- morph value / morph map 적용

### `src/viewer/keypoint-utils.js`

- `getKeypoint2D`
- `getKeypoint3D`
- `distance2D`
- `remapClamped`
- `datasetToWorld`
- `pointDirection`
- `blendDirections`
- `createBasis`

### `src/viewer/body-motion.js`

- shared torso motion 계산
- SEN arm correction 계산
- OpenPose-like hand/finger rig applier 생성

### `src/lib/head-face-strategies.js`

- sequence face calibration
- torso basis 생성
- head yaw/pitch/roll 분리
- face expression strategy
- `natural` / `faithful` mode

### `src/compare/*`

Compare page를 세 부분으로 나눴다.

- manifest/data loading
- DOM rendering
- playback/message sync

### `scripts/lib/*`

반복되던 script 공통 로직을 분리했다.

- JSON read/write
- directory 생성/삭제
- frame name 처리
- public sequence path 처리

## Interpolation Module

`sign_interpolator`는 word keypoint sequence를 sentence-level output으로 합성하는 runtime 구성요소다.

```text
sign_interpolator/
├─ composer.py
├─ transition_generator.py
├─ smoother.py
├─ schemas.py
├─ service.py
├─ clip_loader.py
├─ normalizer.py
└─ transition_selector.py
```

현재 정책:

- 기본 `target_fps`: 30fps
- 허용 FPS: 20 / 24 / 30
- sentence 시작: 첫 frame 3 frame hold
- sentence 끝: 마지막 frame 4 frame hold
- synthetic neutral start/end 제거
- transition은 word-word 사이에서만 생성
- transition quality guard 적용
- 실패 시 clamp retry, short transition fallback
- stats에 retry/fallback/quality failure diagnostics 기록

## Commands

설치:

```bash
npm.cmd install
```

개발 서버:

```bash
npm.cmd run dev
```

빌드:

```bash
npm.cmd run build
```

Training 데이터 동기화:

```bash
npm.cmd run sync:training-data
```

SEN 보정 데이터 생성:

```bash
npm.cmd run build:sen-correction
```

다시점 분석 산출물 생성:

```bash
npm.cmd run build:multiview
```

## Verification Status

최근 확인 결과:

- `node --check` 전체 `src/**/*.js` 통과
- `node --check` 전체 `scripts/**/*.mjs` 통과
- `python -m compileall .\sign_interpolator` 통과
- `git diff --check -- 3D/src` 통과

주의:

```text
npm.cmd run build
```

현재 Windows 환경에서는 Vite가 module transform 이후 `EXIT:-1073740791`로 종료된다. 지금까지 확인한 바로는 source syntax/import 문제라기보다 로컬 Node/Vite/Rollup 실행 환경 문제로 보인다.

## Current Scope

포함:

- 정면 기준 SEN/WORD keypoint viewer 연동
- Three.js GLB avatar viewer
- torso, shoulder, arm, hand, head, face retargeting
- head yaw/pitch/roll 분리
- face expression `natural` / `faithful`
- 원본 sentence와 interpolation 결과 비교 viewer
- interpolation compare registry 기반 버전 선택
- `boundary_hold + 30fps + transition safety guard`
- 3D runtime 모듈화

제외 또는 미완성:

- 하체 retargeting
- production API/DB/Redis 배포 구성
- STT/TTS/LLM 전체 온디바이스 경량화
- COCO-WholeBody 2D -> 2.5D 변환 모듈 구현
- Jetson Orin Nano 실기기 성능 측정

## Development Notes

- viewer는 COCO-WholeBody 구조를 직접 알면 안 된다. COCO 입력은 converter에서 OpenPose-like frameData로 변환한 뒤 viewer에 전달한다.
- AI Hub 3D 데이터는 기존 3D retargeting 경로로 유지한다.
- 정면 2D 데이터는 2.5D 경로로 따로 처리한다.
- 5방향 데이터 기반 보정은 runtime 필수 경로가 아니다.
- `public/data/compare`와 `public/data/sequences`는 생성 산출물이 많으므로 리뷰 시 전체 열거를 피한다.
- Jetson 배포에는 viewer runtime, 필요한 manifest, 필요한 sequence asset만 포함하는 방향이 적합하다.
