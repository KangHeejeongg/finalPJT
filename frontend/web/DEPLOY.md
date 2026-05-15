# frontend/web — 배포 사양

웹 배포용 React 프론트엔드 (`frontend/web`). 정적 SPA 산출 → 정적 호스팅(NGINX/CDN) + Spring API reverse proxy 가 표준 패턴.

---

## 1. 산출물 유형

**정적 SPA (Single Page Application)**

- 빌드 결과는 정적 HTML/JS/CSS/asset 파일들 → Node 런타임 서버 불필요
- 정적 호스팅(NGINX, Apache, S3+CloudFront, Vercel 등) + 백엔드 API 로 분리 운영

---

## 2. 빌드 환경

| 항목 | 값 | 비고 |
|---|---|---|
| Node.js | **20.x LTS** 이상 (22.x LTS 도 OK) | Vite 8 + React 19 호환 요구 |
| 패키지 매니저 | **npm** | `package-lock.json` 동봉, `npm ci` 사용 |
| 번들러 | **Vite 8** | |
| 언어 | TypeScript 5.9 | 빌드 시 `tsc -b` 타입체크 자동 실행 |

---

## 3. 빌드 명령

```bash
cd frontend/web
npm ci
npm run build
```

산출물: `frontend/web/dist/`

`npm run build` = `tsc -b && vite build` (TS 에러 있으면 빌드 실패).

---

## 4. 빌드타임 환경 변수

| 변수 | 필수 | 값 예시 | 설명 |
|---|---|---|---|
| `VITE_API_BASE_URL` | 선택 | `https://api.example.com` | Spring API 절대 URL. 비우면 상대경로(`/api/...`) 호출 → 정적 호스팅 측 reverse proxy 필요 |

`VITE_DEV_PROXY_TARGET` 은 로컬 dev 전용 (운영 빌드에 영향 없음).

권장: 같은 origin 에 정적 SPA + Spring `/api/` reverse proxy 운영 → `VITE_API_BASE_URL` 비워두고 빌드.

---

## 5. 정적 호스팅 요구사항

### 5-1. SPA Fallback (필수)

모든 unknown 경로 → `index.html` 반환. 미설정 시 새로고침 또는 직접 URL 진입 시 404.

### 5-2. HTTPS 필수

브라우저의 `getUserMedia` (카메라/마이크) 는 **localhost 외에는 HTTPS 만 허용**. HTTP 운영 시 핵심 기능 자체가 동작 불가.

### 5-3. MIME 타입

다음 확장자가 정확한 Content-Type 으로 서빙되어야 합니다.

| 확장자 | Content-Type |
|---|---|
| `.wasm` | `application/wasm` |
| `.task` | `application/octet-stream` |
| `.glb` | `model/gltf-binary` |
| `.svg` | `image/svg+xml` |
| `.woff2` | `font/woff2` |

### 5-4. Range 요청 지원

대용량 자산(`*.wasm`, `*.task`, `*.glb`) 에 `Accept-Ranges: bytes` 헤더 필수. Three.js / MediaPipe 가 부분 로딩 함.

### 5-5. 압축

- `gzip` 또는 `brotli` 활성화 — 특히 JS/CSS 번들에 효과 큼
- `.wasm`, `.task`, `.glb` 는 이미 압축된 바이너리라 추가 압축 효과 미미 → 압축 대상에서 제외 가능

### 5-6. 캐싱 정책

| 대상 | Cache-Control |
|---|---|
| `index.html` | `no-cache, no-store, must-revalidate` |
| 해시 붙은 번들 (`assets/*.js`, `assets/*.css`) | `public, max-age=31536000, immutable` |
| 정적 자산 (`*.wasm`, `*.task`, `*.glb`, `*.svg`, `*.png`) | `public, max-age=31536000, immutable` |

---

## 6. 백엔드 연동

- 호출 경로 (Spring REST):
  - `POST /api/translation/speech-to-sign` (multipart)
  - `POST /api/translation/sign-to-speech` (JSON)
  - `POST /api/translation/text-to-sign` (JSON)
  - `POST /api/translation/glosses-to-speech` (JSON)
  - `POST /api/glosses/recommend` (JSON)
  - `GET /api/assets/audio/{file}` (정적 오디오)

**두 가지 옵션:**

| 옵션 | 설명 | Spring CORS |
|---|---|---|
| **A. 같은 origin reverse proxy (권장)** | 웹 도메인 NGINX 가 `/api/` 를 Spring 으로 proxy | 불필요 |
| **B. 다른 origin 직접 호출** | `VITE_API_BASE_URL` 에 절대 URL, 브라우저가 cross-origin 요청 | Spring `allowedOrigins` 에 웹 도메인 + `Access-Control-Allow-Credentials` 등 설정 필요 |

옵션 A 권장 — CORS 신경 안 써도 되고, preflight 제거로 약간의 성능 이득.

---

## 7. NGINX 설정 예시 (옵션 A)

```nginx
server {
  listen 443 ssl http2;
  server_name web.example.com;

  ssl_certificate     /etc/ssl/certs/web.example.com.crt;
  ssl_certificate_key /etc/ssl/private/web.example.com.key;

  root /var/www/web/dist;
  index index.html;

  # 압축
  gzip on;
  gzip_comp_level 6;
  gzip_min_length 1024;
  gzip_types
    text/plain text/css application/javascript application/json
    image/svg+xml font/woff2;

  # SPA fallback
  location / {
    try_files $uri $uri/ /index.html;
  }

  # Spring API reverse proxy
  location /api/ {
    proxy_pass         https://api.example.com;
    proxy_http_version 1.1;
    proxy_set_header   Host              $host;
    proxy_set_header   X-Real-IP         $remote_addr;
    proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
    proxy_set_header   X-Forwarded-Proto $scheme;
    proxy_read_timeout 60s;
    client_max_body_size 25m;   # 음성 multipart 업로드 여유
  }

  # 해시 붙은 번들 — 영구 캐시
  location ~* ^/assets/.*\.(?:js|css)$ {
    expires 1y;
    add_header Cache-Control "public, immutable";
  }

  # 대용량 정적 자산 — 영구 캐시 + Range
  location ~* \.(?:wasm|task|glb|png|jpg|jpeg|webp|woff2|svg)$ {
    expires 1y;
    add_header Cache-Control "public, immutable";
    add_header Accept-Ranges bytes;
  }

  # MIME
  types {
    application/wasm     wasm;
    model/gltf-binary    glb;
  }

  # index.html 은 항상 fresh
  location = /index.html {
    expires -1;
    add_header Cache-Control "no-cache, no-store, must-revalidate";
  }
}

server {
  listen 80;
  server_name web.example.com;
  return 301 https://$host$request_uri;
}
```

---

## 8. Jenkins 파이프라인 예시 (Declarative)

```groovy
pipeline {
  agent any

  tools {
    nodejs 'NodeJS-20'    // Jenkins Global Tool Configuration 에서 등록한 이름
  }

  environment {
    // 같은 origin reverse proxy 운영이면 빈 값. 다른 origin 직접 호출이면 절대 URL.
    VITE_API_BASE_URL = ''
  }

  options {
    timeout(time: 15, unit: 'MINUTES')
    disableConcurrentBuilds()
  }

  stages {
    stage('Checkout') {
      steps { checkout scm }
    }

    stage('Install') {
      steps {
        dir('frontend/web') {
          sh 'npm ci --no-audit --no-fund'
        }
      }
    }

    stage('Lint') {
      steps {
        dir('frontend/web') {
          sh 'npm run lint'
        }
      }
    }

    stage('Build') {
      steps {
        dir('frontend/web') {
          sh 'npm run build'
        }
      }
    }

    stage('Deploy') {
      steps {
        // 옵션 1: 원격 NGINX 호스트로 rsync
        sshagent(credentials: ['web-deploy-ssh']) {
          sh '''
            rsync -az --delete \
              frontend/web/dist/ \
              deploy@web.example.com:/var/www/web/dist/
          '''
        }
        // 옵션 2: S3 + CloudFront
        // sh 'aws s3 sync frontend/web/dist/ s3://web-bucket --delete'
        // sh 'aws cloudfront create-invalidation --distribution-id XXXX --paths "/index.html" "/assets/*"'
      }
    }
  }

  post {
    success {
      archiveArtifacts artifacts: 'frontend/web/dist/**', fingerprint: true
    }
  }
}
```

---

## 9. 산출물 사이즈

| 구성 | 사이즈 | 비고 |
|---|---|---|
| JS/CSS 번들 (assets/*) | ~5~10 MB | gzip 후 ~1~2 MB |
| `mediapipe-tasks/` (WASM + pose/hand 모델) | ~46 MB | 카메라 진입 시점에 로드 |
| `models/model.glb` (3D 아바타) | ~30 MB | 농인 결과 화면 진입 시점에 로드 |
| **dist/ 총합** | **~80~90 MB** | |

**사용자 첫 페이지 진입 시 다운로드:** ~2~3 MB (gzip 후)
**카메라 진입 시 추가:** ~25 MB (mediapipe)
**농인 결과 진입 시 추가:** ~30 MB (GLB)

→ 캐시 효과 큼. 두 번째 방문 이후는 거의 캐시 hit.

---

## 10. 배포 후 헬스체크

```bash
# 1. 메인 진입
curl -I https://web.example.com/
# → 200, Content-Type: text/html

# 2. SPA fallback 동작
curl -I https://web.example.com/flow?entry=hearing
# → 200 (index.html 이 반환되어야 함)

# 3. WASM MIME / Range
curl -I https://web.example.com/mediapipe-tasks/wasm/vision_wasm_internal.wasm
# → 200, Content-Type: application/wasm, Accept-Ranges: bytes

# 4. GLB 모델
curl -I https://web.example.com/models/model.glb
# → 200, Accept-Ranges: bytes

# 5. API proxy 통과 (옵션 A)
curl -X POST https://web.example.com/api/translation/text-to-sign \
  -H "Content-Type: application/json" \
  -d '{"text":"안녕하세요"}'
# → Spring 응답 본문 (200 또는 502 — 502 면 Spring 또는 FastAPI 측 이슈)
```

---

## 11. 운영 주의사항

1. **HTTPS 필수** — 미적용 시 카메라/마이크 권한 자체가 안 뜸. 핵심 기능 100% 불가.
2. **첫 로딩 무거움** — 카메라 진입까지 +25MB, 농인 결과까지 +30MB. CDN/HTTP2 multiplexing 권장.
3. **`/api/` 프록시 timeout** — 음성→수어 모델 추론 시간 고려 60s 이상 권장.
4. **multipart upload 용량** — `/api/translation/speech-to-sign` 은 1~5MB 수준. `client_max_body_size 25m` 정도 여유.
5. **CSP (선택)** — 향후 보안 강화 시 `script-src 'self'`, `connect-src 'self' https://api.example.com`, `media-src 'self' blob:` 가이드.
6. **CORS** — 옵션 B 채택 시 Spring 측 `WebMvcConfigurer.addCorsMappings` 또는 `@CrossOrigin` 으로 웹 도메인 명시.
7. **세션/쿠키 없음** — 현재 인증 X. 향후 로그인 추가 시 `withCredentials` + `Access-Control-Allow-Credentials` 짝 맞춰야 함.

---

## 12. 디렉토리 트리 (참고)

```
frontend/web/
├── public/
│   ├── favicon.png
│   ├── favicon.svg
│   ├── icons.svg
│   ├── mediapipe-tasks/        # ~46MB (wasm + pose/hand 모델)
│   └── models/
│       └── model.glb           # ~30MB
├── src/                        # React + TS 소스
├── index.html
├── package.json
├── package-lock.json
├── vite.config.ts
├── tsconfig.json
├── tsconfig.app.json
├── tsconfig.node.json
├── eslint.config.js
├── .prettierrc
├── .env.example                # VITE_API_BASE_URL, VITE_DEV_PROXY_TARGET 템플릿
├── README.md                   # 개발자용 로컬 셋업
└── DEPLOY.md                   # (이 문서)
```

빌드 산출 → `frontend/web/dist/` (gitignored).
