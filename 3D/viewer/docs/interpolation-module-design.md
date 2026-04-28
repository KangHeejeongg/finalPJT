# Interpolation Module Design

## 1. 목적

이 문서는 한국어 문장을 한국수어용 keypoint 시퀀스로 합성할 때, 단어 단위 clip 사이의 끊김을 줄이기 위한 보간 모듈의 설계를 정의한다.

목표는 다음 두 가지다.

- 현재 프로젝트의 `frameData -> applyFrameData()` 경로에 바로 연결 가능할 것
- Jetson Orin Nano 장비에서 실시간 재생이 가능할 것

이 모듈은 `단어/구 clip 선택`과 `Three.js 아바타 리타게팅` 사이에 위치한다.

```text
문장/글로스
-> clip 선택기(phrase 우선, word fallback)
-> 보간 모듈
-> frameData sequence
-> applyFrameData()
-> GLB avatar
```

## 2. 범위

보간 모듈의 책임은 아래로 제한한다.

- 선택된 clip들을 하나의 연속 frame sequence로 합성
- clip 경계에서 transition 생성
- 몸, 손, 얼굴 keypoint를 현재 `frameData.people.*` 스키마로 출력
- 경량 temporal smoothing 수행

보간 모듈의 책임에 포함하지 않는 항목은 아래와 같다.

- STT
- 한국어 -> 수어 문법 변환
- vector search 자체
- 아바타 본 회전 계산
- 무거운 IK solver

## 3. 전제 조건

- 현재 런타임은 `loadFrameByName()` 이후 `applyFrameData()`에서 `pose_keypoints_3d`, `hand_left_keypoints_3d`, `hand_right_keypoints_3d`, `face_keypoints_2d/3d`를 읽어 직접 본 회전과 morph 값을 적용한다.
- 따라서 보간 모듈의 출력도 현재와 동일한 `frameData` 구조를 유지해야 한다.
- Jetson Orin Nano에서는 학습, 대규모 검색, 무거운 생성 모델 추론을 런타임에 수행하지 않는다.
- phrase clip, transition clip, 정규화 메타데이터는 PC에서 오프라인 생성한다.

## 4. 하드웨어 제약

대상 장비는 NVIDIA Jetson Orin Nano로 가정한다.

- CPU: 6-core Arm Cortex-A78AE v8.2 64-bit CPU
- 메모리: Orin Nano SKU에 따라 4GB 또는 8GB LPDDR5
- GPU 자원은 렌더링과 브라우저/런타임이 함께 사용

런타임 설계 원칙은 아래와 같다.

- frame 당 동적 할당 최소화
- JSON 파싱 최소화
- clip 선택 결과는 최대 3개만 메모리에 유지
- 출력 FPS는 24 또는 30을 기본값으로 사용하고, 부하가 큰 환경에서는 20 FPS fallback을 둔다.
- 전이는 짧고 결정적인 규칙 기반으로 처리

## 5. 현재 코드와의 연결 지점

현재 구조에서 보간 모듈은 아래 위치에 삽입한다.

```text
sequence selection
-> clip frame 로드
-> interpolateSequence()
-> applyFrameData(frameData, ...)
```

가장 안전한 1차 통합 방식은 `applyFrameData()`를 변경하지 않고, 그 앞단에서 보간된 `frameData[]` 배열을 만들어 기존 재생 루프에 넘기는 것이다.

즉, 현재의 본 리타게팅 코드는 유지하고, 보간 모듈은 `frame source` 역할만 수행한다.

## 6. 입력 / 출력 계약

### 6.1 입력

보간 모듈의 입력은 clip 선택기가 반환하는 clip 목록이다.

```ts
type ClipKind = 'phrase' | 'word' | 'transition';

type PoseClass =
  | 'rest-center'
  | 'left-extended'
  | 'right-extended'
  | 'both-raised'
  | 'face-near'
  | 'torso-near'
  | 'unknown';

type PoseSummary = {
  poseClass: PoseClass;
  dominantHand: 'left' | 'right' | 'both';
  leftWristAnchor: [number, number, number];
  rightWristAnchor: [number, number, number];
  signingSpaceOffset: [number, number, number];
};

type ClipRef = {
  id: string;
  kind: ClipKind;
  label: string;
  frames: FrameData[];
  fps: number;
  meta: {
    startPose?: PoseSummary;
    endPose?: PoseSummary;
    dominantHand?: 'left' | 'right' | 'both';
  };
};

type SegmentKind = 'source' | 'cached-transition' | 'generated-transition';

type SegmentTrace = {
  kind: SegmentKind;
  label: string;
  startFrame: number;
  endFrame: number;
  isTransition: boolean;
  strokeRange?: [number, number];
};

type ComposeRequest = {
  clips: ClipRef[];
  targetFps: 20 | 24 | 30;
  transitionPolicy: 'cached-first' | 'generated-only';
};
```

### 6.2 출력

출력은 현재 프로젝트에서 바로 쓸 수 있는 `FrameData[]` 배열이다.

```ts
type ComposeResult = {
  frames: FrameData[];
  segments: SegmentTrace[];
  stats: {
    sourceClipCount: number;
    generatedTransitionCount: number;
    outputFrameCount: number;
  };
};
```

`FrameData`는 현재 JSON 스키마와 동일하게 유지한다.

- `people.pose_keypoints_3d`
- `people.hand_left_keypoints_3d`
- `people.hand_right_keypoints_3d`
- `people.face_keypoints_2d`
- `people.face_keypoints_3d`

추가 원칙:

- Phase 1의 `TransitionSelector`는 `(prevLabel, nextLabel)`만 필수 키로 사용한다.
- `PoseSummary.poseClass`는 Phase 2에서 transition cache 선택 정확도를 올릴 때만 보조 키로 사용한다.
- 즉, `PoseSummary`는 Phase 1 구현의 블로커가 아니라 wrist anchor 와 signing space 메타 보존용 최소 구조다.

## 7. 모듈 구성

보간 모듈은 아래 5개 서브 컴포넌트로 나눈다.

### 7.1 ClipNormalizer

역할:

- 모든 clip을 공통 좌표계로 변환
- root 기준 정렬
- target FPS로 리샘플링
- confidence가 낮은 joint 안정화

규칙:

- root는 `shoulderCenter`를 기본값으로 사용
- 향후 데이터가 안정화되면 `Hips` 기반 root로 변경 가능
- body 전체의 전역 translation은 root-relative로 정규화
- 단, signing space 복원을 위해 `signingSpaceOffset`를 clip meta에 유지
- wrist anchor 는 각 side별로 별도 보존
- target FPS가 원본과 다르면 이 단계에서 리샘플링 수행

이유:

- 단어 clip을 그대로 이어 붙이면 촬영 위치 차이로 점프가 발생한다.
- transition 길이와 smoothing 파라미터가 frame 단위이므로, 보간 전에 FPS를 통일해야 한다.

### 7.2 TransitionSelector

역할:

- 인접 clip 쌍에 대해 사용할 transition을 결정

우선순위:

```text
cached transition
> generated transition
```

선택 키:

```text
(Phase 1) (prevLabel, nextLabel)
(Phase 2) (prevLabel, nextLabel, prevEndPoseClass, nextStartPoseClass)
```

### 7.3 TransitionGenerator

역할:

- transition clip이 없을 때 짧은 보간 구간 생성

기본 규칙:

- transition 길이: 6~10 프레임
- body와 hand는 내부적으로 분리 처리하되, wrist는 공통 anchor로 고정
- face는 과한 변화 대신 보수적으로 연결

알고리즘:

1. 이전 clip의 마지막 `M` 프레임과 다음 clip의 첫 `M` 프레임을 추출
2. 왼손/오른손 각각에 대해 `canonicalWrist = 0.35 * poseWrist + 0.65 * handWrist`를 계산
3. transition 중 pose wrist 와 hand wrist[0] 는 동일한 canonical wrist로 강제
4. body joint 와 hand joint 는 wrist를 기준 anchor로 하여 상대 위치를 보간
5. 각 joint 위치에 대해 Phase 1은 smoothstep, Phase 2는 cubic Hermite 보간 수행
6. 손목, 손바닥 방향, 손가락 끝 위치는 별도 jerk 제한 적용

초기 구현 기준:

- 1차 버전은 `smoothstep + velocity clamp`
- 이후 품질 부족 시 `cubic Hermite`로 교체

세부 파라미터:

- 기본 `M = 4`
- transition frame 수 `T = clamp(round(0.25 * targetFps), 6, 10)`
- clip 길이가 `M + 1`보다 짧으면 가능한 범위까지만 사용
- 길이가 2프레임 이하인 edge case는 Hermite를 사용하지 않고 smoothstep 으로 강등

Hermite tangent 규칙:

- Phase 2에서만 사용
- 시작 접선: 이전 clip 마지막 3프레임의 finite difference 평균
- 종료 접선: 다음 clip 첫 3프레임의 finite difference 평균
- 유효 프레임이 3개 미만이면 zero tangent 사용
- tangent norm 이 임계값 초과 시 velocity clamp 후 사용

### 7.4 TemporalSmoother

역할:

- 최종 sequence의 떨림과 불연속을 줄임

규칙:

- transition 구간: smoothing 강하게
- lexical stroke 구간: smoothing 약하게
- 손가락은 과도한 smoothing 금지

권장 기본값:

- EMA는 아래 공식을 기준으로 정의한다.

```text
y_t = alpha * x_t + (1 - alpha) * y_(t-1)
```

- 이 정의에서 `alpha`가 작을수록 smoothing 이 강하다.
- 어깨/팔꿈치/손목: EMA alpha 0.45
- 손가락: EMA alpha 0.7
- 얼굴: EMA alpha 0.55

인터페이스:

```ts
type SmoothOptions = {
  bodyAlpha?: number;
  handAlpha?: number;
  faceAlpha?: number;
};

function smoothSequence(
  frames: FrameData[],
  segments: SegmentTrace[],
  options?: SmoothOptions,
): FrameData[]
```

- `segments`를 함께 받아 transition 구간과 stroke 구간에 서로 다른 alpha를 적용한다.

### 7.5 FramePacker

역할:

- 보간된 내부 프레임을 현재 런타임이 읽는 `frameData` 구조로 재조립

원칙:

- `applyFrameData()` 수정 최소화
- 런타임은 새 frame source만 교체하면 동작

## 8. 보간 규칙 상세

### 8.1 Body

대상:

- neck
- left/right shoulder
- left/right elbow
- left/right wrist

규칙:

- 주요 상체 joint는 위치 기반 보간
- shoulder line 과 torso forward 방향은 별도로 안정화
- transition 중 vertical 흔들림은 clamp

이유:

- 현재 리타게팅은 방향 벡터 기반이므로, shoulder/elbow/wrist 위치가 튀면 본 회전이 즉시 불안정해진다.

### 8.2 Hand

대상:

- wrist
- index/middle/ring/pinky/thumb 각 4개 keypoint

규칙:

- 손바닥 orientation은 `wrist -> middleBase`와 `indexBase <-> ringBase`로 만든 좌표계를 보간
- 손가락은 체인 단위로 보간
- wrist는 body/hand 공통 anchor 를 공유
- 프레임 간 굽힘 변화량 제한

권장 제한:

- finger tip 이동량이 이전 프레임 대비 임계값 초과 시 clamp

이유:

- 현재 런타임은 손가락 본 체인을 직접 회전시키므로 손 keypoint 품질이 가장 민감하다.

### 8.3 Face

대상:

- 현재 스키마에 존재하는 face 2D/3D keypoint

규칙:

- 1차 버전은 mouth, blink, brow에 영향이 큰 점만 우선 안정화
- transition 중 face는 body/hand보다 보수적으로 연결
- 명시적 문법 정보가 없으면 neutral 상태로 수렴

중요:

- 얼굴 전체를 정교하게 생성하는 것이 아니라, 현재 `applyFaceBlendshapesFromFrame()`가 안정적으로 읽을 수 있는 정도만 보장한다.

## 9. 오프라인 준비물

Jetson Orin Nano에서는 아래 자산만 읽도록 한다.

### 9.1 Word Lexicon

- 단어 clip
- start/end pose summary
- dominant hand
- signing space offset

### 9.2 Phrase Lexicon

- 자주 쓰는 2~3 gloss clip
- word 우선보다 phrase 우선 사용

### 9.3 Transition Cache

- 자주 나오는 인접 단어 쌍의 실제 전이 clip
- transition payload는 packed `Float32Array` 기준으로 저장

### 9.4 Label Normalization Table

- lexical label
- grammatical label
- face hint
- speed hint

## 10. 런타임 처리 순서

```text
1. phrase longest-match
2. 남은 token은 word clip 선택
3. 인접 clip 쌍마다 cached transition 조회
4. 없으면 generated transition 생성
5. 전체 sequence smoothing
6. frameData[] 출력
7. 기존 applyFrameData()로 재생
```

## 11. 성능 설계

### 11.1 목표

- 단일 아바타 기준 24~30 FPS 유지, 부하가 큰 환경에서는 20 FPS fallback 허용
- 보간 계산은 렌더링을 제외하고 frame 당 2ms 이하 목표
- phrase/word 선택 이후 sequence 합성은 문장당 50ms 이하 목표

### 11.2 금지 사항

- 런타임 대형 Transformer 추론
- full IK solver
- 매 프레임 JSON deep clone
- 대규모 벡터 검색

### 11.3 권장 사항

- clip 메타데이터는 메모리 상주
- 프레임 본문은 필요 시만 로드
- transition 결과는 고정 상한 LRU cache 유지
- 내부 계산용 버퍼 재사용

### 11.4 메모리 예산

권장 기준:

- 활성 clip buffer: 최대 3개
- prefetch clip: 최대 1개
- transition work buffer: 1개
- 총 보간 작업 메모리: 64MB 이내

Orin Nano 기본값:

- transition 하나는 최대 10프레임 기준 약 38KB 이하로 가정한다.
- 계산 근거는 현재 frame 스키마의 pose/hand/face 2D/3D float payload 기준이다.
- Orin Nano 런타임에서는 transition LRU 를 `32 entries` 기본값으로 제한하고, 실기기 측정 후 `64 entries`까지 확장할 수 있다.
- raw payload 기준 약 1.2MB, 메타데이터와 버퍼 여유를 포함해도 4MB 이내를 목표로 한다.

## 12. 파일 포맷 권장

현재 데모는 JSON 기반이지만, Jetson Orin Nano 배포용은 아래 구조를 권장한다.

```text
public/data/runtime/
  clips.manifest.json
  phrases.manifest.json
  transitions.manifest.json
  clips/*.bin
```

권장 포맷:

- manifest: JSON
- frame payload: float32 binary 또는 float16 압축 binary

이유:

- JSON 파싱 비용 감소
- 메모리 사용량 예측 가능

단, 1차 구현은 기존 구조와 통합 속도를 위해 JSON 호환 layer를 둔다.

## 13. 예외 처리

### 13.1 transition 없음

- generated transition 수행

### 13.2 confidence 낮음

- 이전 안정 프레임 값 유지
- 양옆 프레임 평균으로 대체

### 13.3 손이 몸통을 관통

- 1차 버전은 경고 플래그만 남김
- 2차 버전에서 wrist depth clamp 추가

### 13.4 face 데이터 부정확

- neutral morph로 수렴
- 입/눈만 최소 반영

## 14. 통합 인터페이스 초안

```ts
function interpolateSequence(request: ComposeRequest): ComposeResult
function generateTransition(prev: ClipRef, next: ClipRef, options?: TransitionOptions): FrameData[]
function smoothSequence(frames: FrameData[], segments: SegmentTrace[], options?: SmoothOptions): FrameData[]
```

현재 `handlePlaySequence()` 쪽 통합 예시는 아래와 같다.

```ts
const composed = interpolateSequence({
  clips: selectedClips,
  targetFps: 24,
  transitionPolicy: 'cached-first',
});

for (const frame of composed.frames) {
  applyFrameData(frame, frame.meta.name, ...);
}
```

## 15. 구현 단계

### Phase 1

- word/phrase clip 연결
- generated transition
- body/hand/face 기본 smoothing
- 기존 `applyFrameData()` 호환

### Phase 2

- cached transition 사용
- label normalization 반영
- binary payload 도입

### Phase 3

- face prosody 강화
- torso collision 보정
- transition 품질 메트릭 추가

## 16. 수용 기준

아래 조건을 만족하면 1차 완료로 본다.

- 단어 clip 두 개를 연결할 때 손/팔이 순간 점프하지 않을 것
- phrase clip이 있으면 word 조합보다 우선 사용될 것
- 기존 `applyFrameData()` 수정 없이 재생 가능할 것
- Jetson Orin Nano 환경에서 단일 아바타 24 FPS 이상 유지 가능하고, 부하가 큰 환경에서는 20 FPS 이상을 유지할 것

## 17. 결론

이 설계의 핵심은 `단어 keypoint를 바로 재생하지 않고, frameData 호환 보간 계층을 한 번 더 둔다`는 점이다.

현재 프로젝트는 이미 경량 bone retargeting 구조를 갖고 있으므로, 보간 모듈은 `본 계산`이 아니라 `입력 keypoint sequence 품질 개선`에 집중해야 한다.

Jetson Orin Nano 배포 제약을 고려하면, 최선의 방향은 아래 한 줄로 정리된다.

```text
오프라인에서 clip/transition을 준비하고, 런타임에서는 짧은 보간과 smoothing만 수행한다.
```
