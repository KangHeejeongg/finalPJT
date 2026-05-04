# Sign-to-Speech 작업 계획 (2026-05-04)

## 목표

- `signer_keypoints` 실입력, AIHub 원천영상, 말뭉치 JSON을 모두 학습 데이터로 사용할 수 있게 정리한다.
- 얼굴을 포함한 공통 입력 표현으로 통일한다.
- 먼저 빠른 실험 경로를 확보하고, 이후 구조 개선과 최종 품질 실험으로 단계적으로 올린다.

## 오늘까지 확인된 사실

### 1. 실입력 포맷

- 현재 실입력은 `signer_keypoints` JSON이다.
- 구조:
  - `frames[]`
  - `poseLandmarks`
  - `leftHandLandmarks`
  - `rightHandLandmarks`
  - `faceLandmarks`
- 샘플 확인 결과:
  - input frames: `209`
  - used frames: `207`
  - empty pose: `2`
  - 손 landmark 누락 비율은 높다.

### 2. 기존 문제

- 기존 학습 캐시는 `134-dim` OpenPose형이었다.
- 실제 입력은 MediaPipe 원시 landmark 구조라 학습/추론 입력 분포 mismatch가 있었다.
- 기존 runtime 일부도 `134` 기준 체크와 문구가 남아 있었다.

### 3. raw video 범위

- 처음에는 `precache`가 `01`, `09` 두 개 원천영상 zip만 보도록 고정돼 있었다.
- 현재 디스크 기준 raw sentence video zip 존재 범위는 다음이다.
  - `[원천]01_real_sen_video.zip`
  - `[원천]02_real_sen_video.zip`
  - `[원천]09_real_sen_video.zip`
- `09` zip 내부 실제 파일명은 `REAL09`가 아니라 `REAL17`, `REAL18` 계열이 포함되어 있었다.
- 따라서 split과 raw video 보유 범위를 실제 파일 기준으로 맞춰야 했다.

### 4. 말뭉치 원본 형식

- 말뭉치 원본은 MediaPipe가 아니다.
- `landmarks[].predictions[0].keypoints` 길이 `399`의 OpenPose형 flat 배열이다.
- 구성:
  - pose
  - face
  - hand left
  - hand right
  - 각 포인트는 `(x, y, conf)` pixel 좌표
- 따라서 말뭉치는 `OpenPose-style -> 공통 입력 차원` 변환이 필요하다.

## 현재 변경 사항

### 1. 얼굴 포함 공통 입력 차원으로 변경

- 기존: `150-dim`
  - pose 33
  - hand 21 + 21
- 변경: `192-dim`
  - pose 33
  - face selected 21
  - hand 21 + 21

### 2. 얼굴 포인트 정책

- 얼굴 전체 468점을 바로 쓰지 않고, AIHub raw video와 말뭉치 OpenPose 얼굴 점에서 공통으로 맞출 수 있는 핵심 얼굴 포인트 `21개`를 선택했다.
- 목적:
  - 눈썹
  - 눈
  - 코
  - 입
- 이후 성능에 따라 face subset은 재조정 가능하다.

### 3. 데이터 경로별 처리

- AIHub raw video:
  - MediaPipe Holistic 실행
  - pose + selected face + hands 추출
- `signer_keypoints`:
  - MediaPipe 결과 JSON에서 pose + selected face + hands 추출
- 말뭉치:
  - OpenPose-style pose/face/hand 분리
  - 공통 192차원 구조로 변환

### 4. 시각화 및 점검

- `visualize_keypoints`에 `--signer_json` 옵션 추가
- `signer_keypoints` 전용 summary / skeleton / distribution / trajectory 확인 가능
- 현재 샘플 `signer_keypoints`는 `(207, 192)`까지 확인됨
- 말뭉치 샘플도 `(135, 192)`까지 확인됨

### 5. precache 개선

- 존재하는 raw sentence video zip을 자동 탐색하도록 변경
- 진행바 출력 의미를 분리:
  - `new_ok`
  - `cached`
  - `err`
- 속도 옵션 추가:
  - `--fast`
  - `--frame_stride`
  - `--model_complexity`
  - `--smooth_sigma`
  - `--no_interpolate_hands`

## 속도 관련 판단

### 현재 결론

- 지금 로컬 Windows + conda + Python MediaPipe Holistic 경로는 CPU 기반이다.
- 로그상 `XNNPACK delegate for CPU`가 확인되었다.
- 즉 지금 코드 그대로 로컬에서 GPU 추출을 바로 켜는 건 현실적으로 어렵다.

### 현재 가능한 현실적 가속

- `model_complexity=0`
- `frame_stride=2`
- `smooth_sigma=0`
- 이것을 묶은 옵션이 `--fast`

### 해석

- `--fast`는 원본 30fps를 모두 처리하지 않고 사실상 15fps 수준으로 샘플링하는 효과가 있다.
- 속도는 빨라지지만, 손/얼굴의 짧은 변화는 일부 손실될 수 있다.

## 학습 전략

### 1차: 빠른 baseline

- 얼굴 포함 `192-dim`
- 현재 모델 구조 그대로 사용
- `frame_stride=2` 기반 `--fast`로 데이터 준비
- 먼저 전체 파이프라인이 돌고 baseline 성능이 어느 정도 나오는지 확인

예시:

```bash
python -m poc.sign_to_speech.precache --split train --fast
python -m poc.sign_to_speech.precache --split val --fast
python -m poc.sign_to_speech.precache --split malmoongchi
python -m poc.sign_to_speech.train --no_augment
```

### 2차: 모델 구조 개선 + 일반화 강화

- 같은 `frame_stride=2` 데이터 유지
- 모델 구조를 개선하며 성능을 끌어올린다.
- 동시에 일반화 성능 향상을 위한 증강 실험을 본격적으로 붙인다.

#### 구조 개선 후보

- pose / face / hand branch 분리
- hand branch capacity 확대
- face branch 별도 projection
- late fusion 또는 early fusion 비교

#### 일반화 개선 후보

- 손/팔 중요도 강화
- 체형 차이 대응
- 카메라 거리 차이 대응
- 위치 차이 대응
- 속도 차이 대응
- landmark 누락/노이즈 대응

#### 우선 증강 실험

- scale jitter
- translation jitter
- temporal speed perturbation
- frame dropout
- landmark noise
- hand missing simulation

주의:

- 좌우 반전은 수어 의미 왜곡 가능성이 있어 기본 실험에서는 신중하게 다룬다.
- 얼굴 증강은 손보다 약하게 적용한다.

### 3차: 최종 품질 실험

- 가장 성능이 좋았던 모델 구조를 유지
- `frame_stride=1`로 다시 전체 precache
- 최종 성능 실험 수행

예시:

```bash
python -m poc.sign_to_speech.precache --split train --force --model_complexity 0 --frame_stride 1
python -m poc.sign_to_speech.precache --split val --force --model_complexity 0 --frame_stride 1
python -m poc.sign_to_speech.precache --split malmoongchi --force
python -m poc.sign_to_speech.train --augment
```

## 현재 모델 구조에 대한 판단

- 현재 구조 그대로도 `192-dim` 입력으로 학습은 가능하다.
- 하지만 얼굴, 손, 포즈를 구분해서 처리하지 않기 때문에 얼굴 정보를 충분히 활용하지 못할 가능성이 있다.
- 따라서 1차 baseline은 현재 구조로 가되, 2차에서는 분기 구조 실험을 하는 것이 합리적이다.

## 지금부터의 실제 실행 순서

1. 얼굴 포함 `192-dim` 기준으로 `train --fast` precache
2. 얼굴 포함 `192-dim` 기준으로 `val --fast` precache
3. 말뭉치 precache
4. 캐시 shape 분포 확인
5. 현재 모델 구조로 baseline 학습
6. baseline 결과 확인
7. 모델 구조 개선 + 증강 실험
8. 마지막에 `frame_stride=1`로 전체 재생성 후 최종 성능 실험

## 체크 포인트

### 데이터 준비

- `signer_keypoints`: `(T, 192)` 확인
- 말뭉치: `(T, 192)` 확인
- AIHub raw video cache: `192`로 대부분 전환되는지 확인

### 학습

- baseline WER
- AIHub only / AIHub + 말뭉치 비교
- 실패 샘플 패턴 확인

### 최종 판단

- `frame_stride=2` baseline이 어느 정도 쓸 만한지
- 구조 개선이 실제 개선폭이 있는지
- 최종 `frame_stride=1` 업그레이드가 얼마나 추가 이득이 있는지
