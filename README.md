<!--
  README 작성 안내 (작업 후 이 주석 블록은 지워주세요)
  - [TODO] 표시는 팀원 확인이 필요한 항목입니다. (팀원 사진/역할/기여, GitHub URL, 개발 기간, 산출물 링크 등)
  - 이미지 경로: 모든 이미지는 ./readme-assets/ 로 일원화했습니다.
    * 데모 화면 캡쳐는 exec/imges/ 에서 복사해 두었습니다.
    * 로고/아키텍처/ERD 등 아직 없는 이미지는 placeholder 파일명만 둔 상태이니 같은 폴더에 채워주세요.
-->

<div align="center">

# 🖐️ 오손도손

**손으로 마음을 잇는 AI 수어 양방향 통번역 서비스**

<img src="./readme-assets/logo_horizontal.png" width="40%"/>

- **음성과 수어를 양방향으로 번역해 농인과 청인의 실시간 대화를 잇는 서비스** <br>
- **카메라로 입력한 수어는 음성·텍스트로, 음성은 3D 아바타 수어로 변환**

- **개발 기간** : 2026.04.06 ~ 2026.05.21 **(8주)**
- **플랫폼** : 웹 · 모바일 · 인공지능 · 온디바이스(Jetson Orin Nano)
- **개발 인원** : 6명 
- **주관** : 삼성 청년 SW 아카데미(SSAFY) 14기 자율 프로젝트<br><br>

</div> <br>

## 🔎 목차

<div align="center">

### <a href="#developers">🌟 팀원 구성</a>

### <a href="#techStack">🛠️ 기술 스택</a>

### <a href="#systemArchitecture">🌐 시스템 아키텍처</a>

### <a href="#skills">📲 기능 구성</a>

### <a href="#feature">🏛️ 기능 시연</a>

### <a href="#directories">📂 디렉터리 구조</a>

### <a href="#projectDeliverables">📦 프로젝트 산출물</a>

</div>
<br>

## 🌟 팀원 구성

<a name="developers"></a>

<!-- [TODO] 팀원 사진/이름/역할/GitHub URL/기여 내용은 팀원 확인 후 채워주세요. 아래는 칸 구조만 남긴 placeholder 입니다. -->

<div align="center">

<table width="100%">
    <tr>
        <td width="25%" align="center">
            <a href="#">
                <img src="./readme-assets/member1.png" width="160px" height="200px" style="object-fit: cover;" />
            </a>
            <hr>
            <a href="#">
                <b>[팀원 이름]</b><br>([담당 역할])
            </a>
        </td>
        <td width="25%" align="center">
            <a href="#">
                <img src="./readme-assets/member2.png" width="160px" height="200px" style="object-fit: cover;" />
            </a>
            <hr>
            <a href="#">
                <b>[팀원 이름]</b><br>([담당 역할])
            </a>
        </td>
        <!-- 인원수에 맞춰 <td> 추가/삭제 -->
    </tr>
    <tr>
        <td width="25%" valign="top">
            <sub>
                - [담당 업무 ①]<br>
                - [담당 업무 ②]<br>
            </sub>
        </td>
        <td width="25%" valign="top">
            <sub>
                - [담당 업무 ①]<br>
                - [담당 업무 ②]<br>
            </sub>
        </td>
    </tr>
</table>

</div>
<br>

## 🛠️ 기술 스택

<a name="techStack"></a>

### 🌕 Frontend (Web)

<div align="center">

<!-- [TODO] https://shields.io 배지 삽입 -->

<br>

|  **Category**  | **Stack** |
| :------------: | :-------- |
|  **Language**  | TypeScript 5.9 |
| **Framework**  | React 19, React Router DOM 7 |
|  **Library**   | Three.js (3D 아바타), @mediapipe/tasks-vision, Tailwind CSS 4, lucide-react, Pretendard |
| **Build Tool** | Vite 8 |
|    **IDE**     | VS Code |

</div>

### 📱 Frontend (Mobile)

<div align="center">

<!-- [TODO] 배지 삽입 -->

<br>

|  **Category**  | **Stack** |
| :------------: | :-------- |
|  **Language**  | TypeScript 5.9 |
| **Framework**  | React Native 0.81, Expo 54 |
| **Navigation** | React Navigation 7 (Native Stack / Drawer) |
|  **Library**   | react-native-vision-camera, react-native-mediapipe, three / expo-three / expo-gl, expo-audio, expo-video, expo-haptics |
| **Build Tool** | EAS Build (Expo) |
|    **IDE**     | VS Code |

</div>

### 🌑 Backend

<div align="center">

<!-- [TODO] 배지 삽입 -->

<br>

|  **Category**  | **Stack** |
| :------------: | :-------- |
|  **Language**  | Java 17 |
| **Framework**  | Spring Boot 3.5 |
|  **Library**   | Lombok, springdoc-openapi (Swagger UI), commons-lang3 |
| **Build Tool** | Gradle |
|  **Database**  | MongoDB |
|    **IDE**     | IntelliJ IDEA |

</div>

### 🤖 AI

<div align="center">

<!-- [TODO] 배지 삽입 -->

<br>

|  **Category**  | **Stack** |
| :------------: | :-------- |
|  **Language**  | Python |
| **Framework**  | FastAPI (Uvicorn) |
|  **Library**   | PyTorch, Transformers, sentence-transformers, MediaPipe, ffmpeg-python |
|   **Model**    | OpenAI Whisper (STT), T5 seq2seq (자연어 ↔ 글로스 번역), gTTS / pyttsx3 (TTS) |
|  **Database**  | <!-- [TODO] 사용 시 기재, 미사용 시 행 삭제 --> |
| **Deployment** | RunPod (GPU 추론 서버), Jetson (온디바이스 추론) |
|    **IDE**     | VS Code / PyCharm |

</div>

### ⚙️ DevOps

<div align="center">

<!-- [TODO] 배지 삽입 -->

<br>

#### 서버 스펙

|      **요소**      | **스펙** |
| :----------------: | :------- |
|      **CPU**       | <!-- [TODO] --> |
|      **RAM**       | <!-- [TODO] --> |
| **Storage (Disk)** | <!-- [TODO] --> |

<br>

#### 사용 기술

| **기술** | **용도** |
| :------: | :------- |
| AWS EC2 | 운영 서버 호스팅 |
| Docker | 컨테이너 기반 배포 |
| Jenkins | CI/CD 자동 배포 (release 브랜치 push 트리거) |
| Nginx | 리버스 프록시 |

</div>

## 🌐 시스템 아키텍처

<a name="systemArchitecture"></a>

### 🏗️ System Architecture

<img src="./readme-assets/system-architecture.png"/>

> 클라이언트(웹·모바일·Jetson) → **AWS EC2 (Nginx + Spring Boot)** → **RunPod (FastAPI / GPU 추론)** 구조로 동작합니다.

- **운영 서버** : https://k14e104.p.ssafy.io
- **Jenkins** : http://k14e104.p.ssafy.io:8080

### ⚙️ CI/CD Sequence Diagram

<img src="./readme-assets/cicd-diagram.png"/>

> `develop` (개발) → `release` (배포) 브랜치 전략을 사용하며, `release` push 시 Jenkins가 자동 배포합니다.

<br>

## 📲 기능 구성

<a name="skills"></a>

### 🎨 주요 기능

#### 1️⃣ 청인 → 농인 (음성 → 수어)

- **음성 인식**: 청인의 음성을 Whisper STT로 텍스트화
- **수어 번역**: 자연어를 수어 글로스로 변환 (seq2seq)
- **3D 아바타 재생**: 변환된 수어를 3D 아바타 모션으로 재생

#### 2️⃣ 농인 → 청인 (수어 → 음성)

- **수어 입력**: 카메라 + MediaPipe로 손·얼굴 keypoint 추출
- **자연어 변환**: 수어 글로스를 자연어 문장으로 변환
- **음성 출력**: 변환된 문장을 TTS로 음성 재생

#### 3️⃣ 글로스 추천 (모바일)

- **글로스 추천**: 카테고리별 자주 쓰는 표현을 빠르게 선택해 음성으로 출력

## 🏛️ 기능 시연

<a name="feature"></a>

### 🖥️ 화면 구성 및 기능

<!-- 아래 이미지는 readme-assets/ 의 데모 캡쳐입니다. -->

<div align="center">

<table>
  <tr>
    <td align="center" width="33%"><b>1. 시작 화면 (역할 선택)</b></td>
    <td align="center" width="33%"><b>2. 청인 대기 화면</b></td>
    <td align="center" width="33%"><b>3. 농인 대기 화면</b></td>
  </tr>
  <tr>
    <td align="center"><img src="./readme-assets/01-localhost-entry.png"/></td>
    <td align="center"><img src="./readme-assets/02-hearing-idle.png"/></td>
    <td align="center"><img src="./readme-assets/03-signer-idle.png"/></td>
  </tr>
</table>

</div>

### 🖥️ 실제 기능 시연

<div align="center">

<table>
  <tr>
    <td align="center" width="33%"><b>1. 농인 수어 입력</b></td>
    <td align="center" width="33%"><b>2. 청인 수어 내용 수신</b></td>
    <td align="center" width="33%"><b>3. 청인 음성 응답</b></td>
  </tr>
  <tr>
    <td align="center"><img src="./readme-assets/04-signer-signing-turn1.png"/></td>
    <td align="center"><img src="./readme-assets/06-hearing-received-turn1.png"/></td>
    <td align="center"><img src="./readme-assets/07-hearing-speaking-turn1.png"/></td>
  </tr>
  <tr>
    <td align="center" width="33%"><b>4. 농인 응답 수신</b></td>
    <td align="center" width="33%"><b>5. 모바일 - 글로스 추천</b></td>
    <td align="center" width="33%"><b>6. 모바일 - 음성 출력</b></td>
  </tr>
  <tr>
    <td align="center"><img src="./readme-assets/09-signer-received-turn1.png"/></td>
    <td align="center"><img src="./readme-assets/mobile-03-recommend-category.jpg"/></td>
    <td align="center"><img src="./readme-assets/mobile-05-voice-output.jpg"/></td>
  </tr>
</table>

</div>

## 📂 디렉터리 구조

<a name="directories"></a>

### 🌕 Frontend (Web)

<details align="left">
  <summary>
    <strong>Web 프로젝트 구조</strong>
  </summary>

```
📦frontend/web/src
 ├── app/             # 앱 진입/라우팅 구성
 ├── pages/           # 페이지 단위 컴포넌트 (청인/농인 등)
 ├── components/      # 공용 UI 컴포넌트
 ├── lib/             # 아바타 렌더러 등 핵심 라이브러리
 ├── hooks/           # 커스텀 훅
 ├── contexts/        # 전역 상태 (Context)
 ├── constants/       # 상수
 ├── types/           # 타입 정의
 ├── utils/           # 유틸 함수
 ├── styles/          # 전역 스타일
 └── assets/          # 정적 리소스
```

</details>

### 📱 Frontend (Mobile)

<details align="left">
  <summary>
    <strong>Mobile 프로젝트 구조</strong>
  </summary>

```
📦android/frontend/src
 ├── screens/         # 화면 단위 컴포넌트
 ├── navigation/      # React Navigation 구성
 ├── features/        # 기능 단위 모듈
 ├── components/      # 공용 UI 컴포넌트
 ├── lib/             # 아바타 렌더러 / MediaPipe 등
 ├── hooks/           # 커스텀 훅
 ├── contexts/        # 전역 상태 (Context)
 ├── constants/       # 상수
 └── types/           # 타입 정의
```

</details>

### 🌑 Backend

<details align="left">
  <summary>
    <strong>Backend 프로젝트 구조</strong>
  </summary>

```
📦backend/src/main/java/com/ssafy/backend
 ├── domain/
 │    ├── gloss/         # 글로스 추천 도메인
 │    ├── translation/   # 수어 ↔ 음성 번역 도메인
 │    └── onehandsign/   # 한손 수어 도메인
 └── global/
      ├── client/        # FastAPI 등 외부 연동 클라이언트
      ├── config/        # 설정
      ├── exception/     # 예외 처리
      └── response/      # 공통 응답 포맷
```

</details>

### 🤖 AI

<details align="left">
  <summary>
    <strong>AI 프로젝트 구조</strong>
  </summary>

```
📦fastapi
 ├── app/
 │    ├── api/routers/   # speech-to-sign, sign-to-speech, translation 등 라우터
 │    ├── services/      # 추론 서비스
 │    └── static/        # 정적 리소스
 ├── core/               # 공통 추론 코드 (T5 seq2seq 등)
 ├── runtime/            # 런타임 호환 레이어
 ├── poc/seq2seq/        # 데이터셋 빌더 / 학습 / 평가
 ├── data/               # 체크포인트, word clips, 산출물
 ├── deploy/runpod/      # RunPod 배포용 Dockerfile
 └── tests/              # 단위 / API 테스트
```

</details>

### 🧊 3D (아바타 / 키포인트)

<details align="left">
  <summary>
    <strong>3D 프로젝트 구조</strong>
  </summary>

```
📦3D
 ├── viewer/             # 3D 아바타 뷰어 (Three.js + Vite)
 ├── keypoint-converter/ # keypoint 포맷 변환
 ├── sign_interpolator/  # 수어 모션 보간
 ├── hand_lifting/       # 손 keypoint 2D → 3D lifting
 └── viewer_past/        # 이전 버전 뷰어 (참고용)
```

</details>

### 🖥️ Jetson (온디바이스)

<details align="left">
  <summary>
    <strong>Jetson 프로젝트 구조</strong>
  </summary>

```
📦jetson
 ├── frontend/           # 온디바이스 웹 UI (React + Vite)
 ├── backend/            # 온디바이스 FastAPI 서버
 └── AI/                 # 온디바이스 추론 코드
```

</details>

## 📦 프로젝트 산출물

<a name="projectDeliverables"></a>

<h3>🖼️ 화면 설계서</h3>

<details>
  <summary><strong>화면 설계서</strong></summary>
  <br>
  <div align="left">
    <img src="./readme-assets/wireframe.png" width="100%" />
  </div>
</details>

<h3>🗄️ ERD</h3>

<div align="center">

<img src="./readme-assets/erd.png" width="100%" />

</div>

<h3><a href="#" target="_blank">📋 요구 사항 명세서</a></h3> <!-- [TODO] 링크 -->

<h3><a href="#" target="_blank">📡 API 명세서</a></h3> <!-- [TODO] 링크 (Swagger: /swagger-ui.html) -->

---

## 🚀 Getting Started

### Prerequisites

- **Node.js** 18+ (Web / Mobile)
- **JDK** 17 (Backend)
- **Python** 3.10+ (AI)
- **MongoDB** (Backend)
- **Docker** (배포)

### Installation & Running

#### 1️⃣ Frontend (Web)

```bash
cd frontend/web
npm install
npm run dev   # http://localhost:5173
```

#### 2️⃣ Frontend (Mobile)

```bash
cd android/frontend
npm install
npx expo run:android
```

#### 3️⃣ Backend

```bash
cd backend
./gradlew bootRun
```

#### 4️⃣ AI Server

```bash
cd fastapi
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Environment Variables

<!-- [TODO] 실제 사용하는 환경 변수 키로 채워주세요. -->

#### Frontend (.env)

```
EXPO_PUBLIC_API_URL=
VITE_API_URL=
```

#### Backend (application.yml)

```
spring.data.mongodb.uri=
fastapi.base-url=
```

#### AI (.env)

```
OPENAI_API_KEY=
```

---

## 📝 주요 기술적 특징

### 🤖 AI/ML

- Whisper 기반 음성 인식 + T5 seq2seq 기반 자연어 ↔ 수어 글로스 번역
- MediaPipe로 손·얼굴 keypoint를 추출해 수어 입력 인식

### 🎨 3D 아바타 렌더링

- Three.js 기반 3D 아바타로 수어 모션 재생 (웹·모바일 공통 렌더러)
- 얼굴 keypoint를 morph target에 매핑해 표정까지 표현

### 📦 CI/CD

- `release` 브랜치 push 시 Jenkins 자동 배포 (EC2 + Docker + Nginx)

---

<!-- [TODO] 이슈/스프린트 보드 캡쳐가 있으면 추가 -->

---

**© 2026 오손도손. All rights reserved.**

</div>
