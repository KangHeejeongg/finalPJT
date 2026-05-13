# 3D 수어 영상 생성

수어 keypoint 데이터 및 실제 수어 영상을 기반으로 특정 인물이 수어하는 실사 영상을 생성하는 파이프라인.

## 디렉토리 구조

```
3D/
├── poc/                    수어 영상 생성 POC
│   ├── retarget_sign_video.py   메인: 수어 영상 + reference → 실사 영상 (권장)
│   ├── run_sign_mimicmotion.py  대안: keypoint JSON → 실사 영상
│   ├── postprocess_video.py     후처리: face swap + frame interpolation + ESRGAN
│   ├── keypoint_to_pose_video.py  디버깅용 skeleton 시각화
│   ├── requirements.txt
│   └── MimicMotion/             Tencent MimicMotion (별도 clone 필요)
├── keypoint-converter/     AIHub/말뭉치 keypoint → 단어 JSON 변환
├── sign_interpolator/      단어 시퀀스 보간 (Python/FastAPI)
├── hand_lifting/           2D→3D depth lifting MLP
├── viewer/                 Three.js 3D 뷰어
└── data/                   단어 JSON, 변환 리포트 (gitignore)
```

---

## 파이프라인 A: 수어 영상 retargeting (권장)

speech-to-sign이 생성한 수어 영상에 원하는 인물의 외모를 입히는 방식.
실제 영상에서 DWPose를 추출하므로 keypoint 방식보다 자연스럽고 정확.

```
수어 영상 (글로스 합본)  +  reference 사진 (인물)
         ↓
  1. 전처리: landscape → portrait crop, 컷 감지 → 세그먼트 분리
  2. MimicMotion: 세그먼트별 DWPose 추출 + SVD 기반 영상 생성
  3. 세그먼트 합치기: 경계 blend
  4. 후처리: Face Swap → Frame Interpolation → Real-ESRGAN
         ↓
  reference 인물이 수어하는 실사 영상
```

### 실행

```bash
conda activate poc-sign-gen
cd /c/SSAFY/E104/S14P31E104/3D/poc

# 전체 파이프라인 (생성 + 후처리)
python retarget_sign_video.py \
  --video ref_video.mp4 \
  --reference ref.png \
  --steps 25

# 생성만 (후처리 스킵, 빠른 확인용)
python retarget_sign_video.py \
  --video ref_video.mp4 \
  --reference ref.png \
  --steps 25 \
  --no-postprocess

# 후처리만 (기존 생성 결과에 적용)
python postprocess_video.py \
  --input output/retargeted.mp4 \
  --reference ref.png \
  --output output/retargeted_post.mp4
```

### 주요 옵션

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `--video` | 필수 | 수어 영상 경로 |
| `--reference` | 필수 | reference 인물 이미지 |
| `--steps` | 25 | MimicMotion 추론 스텝 수 (높을수록 품질↑ 속도↓) |
| `--resolution` | 576 | 출력 해상도 (576 권장) |
| `--cut-threshold` | 30.0 | 글로스 경계 감지 임계값 |
| `--no-postprocess` | - | 후처리 스킵 |

---

## 파이프라인 B: Keypoint → 실사 영상

수어 keypoint JSON에서 직접 영상을 생성하는 방식.
수어 영상 없이 keypoint 데이터만으로 생성 가능.

```
단어 JSON (keypoint)  +  reference 사진
         ↓
  1. Body-25 → DWPose 포맷 변환 (DWPose 검출 우회)
  2. 상반신 crop 정규화 + reference 체형 rescaling
  3. MimicMotion 추론
  4. 후처리: Face Swap → Frame Interpolation → ESRGAN
```

### 실행

```bash
# 전체 파이프라인
python run_sign_mimicmotion.py \
  --word 왼쪽 \
  --reference ref.png \
  --steps 25 \
  --noise-aug 0.02 \
  --postprocess

# 테스트용 (15프레임만)
python run_sign_mimicmotion.py \
  --word 왼쪽 \
  --reference ref.png \
  --steps 25 \
  --max-frames 15 \
  --no-postprocess
```

---

## 후처리 단계 상세

```
postprocess_video.py
  Step 1: Face Swap (InsightFace inswapper_128)
    - 생성된 각 프레임 얼굴을 reference 이미지 얼굴로 교체
    - MimicMotion의 얼굴 identity 불일치 보완
    - 공식 MimicMotion 프로젝트 방식

  Step 2: Frame Interpolation (ffmpeg minterpolate)
    - 15fps → 30fps 보간
    - 자연스러운 동작 구현

  Step 3: Real-ESRGAN x2
    - 저해상도 → 고해상도 업스케일
    - 디테일 복원
```

### 단계별 실행

```bash
# face swap만
python postprocess_video.py --input output/retargeted.mp4 --reference ref.png \
  --output output/faceswap.mp4 --no-interp --no-esrgan

# frame interpolation 스킵
python postprocess_video.py --input output/retargeted.mp4 --reference ref.png \
  --output output/final.mp4 --no-interp

# ESRGAN 스킵
python postprocess_video.py --input output/retargeted.mp4 --reference ref.png \
  --output output/final.mp4 --no-esrgan
```

---

## 환경 설정

### 1. Conda 환경 생성

```bash
conda create -n poc-sign-gen python=3.10 -y
conda activate poc-sign-gen
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
pip install -r poc/requirements.txt
pip install insightface onnxruntime-gpu realesrgan basicsr
```

### 2. MimicMotion 설치

```bash
cd poc
git clone https://github.com/tencent/MimicMotion.git
pip install decord einops omegaconf

# 패치 적용 (경로/호환성 수정)
cd MimicMotion
git apply ../mimicmotion_patches.diff  # 또는 ../3D/mimicmotion_patches.diff
```

### 3. 모델 다운로드

```bash
cd poc/MimicMotion
mkdir -p models/DWPose

# DWPose
curl -L -o models/DWPose/yolox_l.onnx "https://huggingface.co/yzd-v/DWPose/resolve/main/yolox_l.onnx"
curl -L -o models/DWPose/dw-ll_ucoco_384.onnx "https://huggingface.co/yzd-v/DWPose/resolve/main/dw-ll_ucoco_384.onnx"

# MimicMotion 체크포인트 (~2GB)
curl -L -o models/MimicMotion_1-1.pth "https://huggingface.co/tencent/MimicMotion/resolve/main/MimicMotion_1-1.pth"

# SVD 기반 모델은 첫 실행 시 HuggingFace에서 자동 다운로드 (~15GB)
# HF 로그인 필요: huggingface-cli login

# Face swap 모델 (~500MB)
cd ../  # poc/ 디렉토리
mkdir -p models
curl -L -o models/inswapper_128.onnx "https://huggingface.co/ezioruan/inswapper_128.onnx/resolve/main/inswapper_128.onnx"

# Real-ESRGAN
curl -L -o models/RealESRGAN_x2plus.pth "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x2plus.pth"
```

---

## 3D 뷰어 (기존)

keypoint 기반 3D 수어 애니메이션 뷰어.

```bash
# keypoint 변환
cd keypoint-converter
node build-word-json.mjs --type aihub \
  --keypoint-root "경로/[라벨]01_real_sen_keypoint" \
  --morpheme-root "경로/[라벨]01_real_sen_morpheme/morpheme"

# 뷰어 실행
cd ../viewer
npm install
npm run dev
# → http://localhost:5173
```
