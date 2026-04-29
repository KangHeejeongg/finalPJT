# MediaPipe POC (React Native + Expo)

전면 카메라로 실시간 MediaPipe 랜드마크 추출을 테스트하는 POC 앱입니다.

- **Pose Landmarker** : 전신 33개 관절
- **Face Landmarker** : 얼굴 478개 포인트
- ~~**Hand Landmarker**~~ : `react-native-mediapipe` 0.6.0 미지원 (준비중 표시)

---

## 사전 준비 (Windows)

### 1. Node.js 설치
- [https://nodejs.org](https://nodejs.org) 에서 LTS 버전 설치

### 2. JDK 17 설치
- [https://adoptium.net](https://adoptium.net) 에서 **Temurin JDK 17** 설치
- 설치 후 시스템 환경변수 설정:
  ```
  JAVA_HOME = C:\Program Files\Eclipse Adoptium\jdk-17.x.x.x-hotspot
  ```
  `Path` 에 `%JAVA_HOME%\bin` 추가

### 3. Android Studio 설치
- [https://developer.android.com/studio](https://developer.android.com/studio) 에서 설치
- 설치 중 **Android SDK**, **Android Virtual Device** 체크
- 설치 완료 후 SDK Manager에서 아래 항목 설치:
  - Android SDK Platform 35 이상
  - Android SDK Build-Tools
  - Android Emulator
  - Android SDK Platform-Tools

- 시스템 환경변수 설정:
  ```
  ANDROID_HOME = C:\Users\<사용자명>\AppData\Local\Android\Sdk
  ```
  `Path` 에 아래 두 줄 추가:
  ```
  %ANDROID_HOME%\platform-tools
  %ANDROID_HOME%\emulator
  ```

### 4. Expo CLI 설치
```powershell
npm install -g expo-cli
```

---

## 설치 및 실행

### 1. 의존성 설치
```powershell
cd android\mp-poc
npm install
```

### 2. MediaPipe 모델 파일 확인
`android\app\src\main\assets\` 폴더에 아래 두 파일이 있어야 합니다.

없으면 직접 다운로드:
```powershell
$assetsDir = "android\app\src\main\assets"
New-Item -ItemType Directory -Force -Path $assetsDir

Invoke-WebRequest -Uri "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task" -OutFile "$assetsDir\pose_landmarker_lite.task"

Invoke-WebRequest -Uri "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task" -OutFile "$assetsDir\face_landmarker.task"
```

### 3. Android 네이티브 빌드 및 실행
에뮬레이터 또는 실기기를 연결한 상태에서:
```powershell
npx expo run:android
```

> 처음 빌드는 5~10분 소요됩니다.

---

## 재실행 (이미 빌드된 경우)

네이티브 코드 변경 없이 JS만 수정한 경우:
```powershell
npx expo start
```
Metro 서버가 뜨면 에뮬레이터에서 앱을 직접 실행하면 됩니다.

---

## 초기화 (네이티브 코드 재생성)

패키지 추가 / `app.json` 플러그인 변경 시:
```powershell
npx expo prebuild --clean --platform android
npx expo run:android
```

---

## 실기기 테스트 (권장)

에뮬레이터는 가상 카메라라 MediaPipe 감지가 되지 않습니다.
실제 랜드마크 확인은 **실제 Android 기기**에서 해야 합니다.

1. 기기에서 **개발자 옵션 → USB 디버깅** 활성화
2. USB 케이블로 PC에 연결
3. 연결 확인:
   ```powershell
   adb devices
   ```
4. 실행:
   ```powershell
   npx expo run:android
   ```

---

## 기술 스택

| 패키지 | 버전 | 용도 |
|--------|------|------|
| expo | ~55.0 | 앱 프레임워크 |
| react-native | 0.83.6 | - |
| react-native-vision-camera | 4.7.3 | 카메라 프레임 접근 |
| react-native-mediapipe | 0.6.0 | MediaPipe Tasks 네이티브 래퍼 |
| react-native-svg | 15.x | 랜드마크 오버레이 |
| react-native-worklets-core | 1.x | 프레임 프로세서 워크렛 |
| expo-dev-client | 55.x | 네이티브 모듈 개발 빌드 |

---

## 주요 파일

```
src/
  app/
    mediapipe.tsx              # 메인 POC 화면
  components/
    mediapipe/
      pose-overlay.tsx         # 전신 스켈레톤 SVG 오버레이
      face-overlay.tsx         # 얼굴 랜드마크 SVG 오버레이
android/
  app/src/main/assets/
    pose_landmarker_lite.task  # Pose 모델 (5.5MB)
    face_landmarker.task       # Face 모델 (3.6MB)
```
