# 모바일 프론트엔드 로컬 셋업 가이드

> Expo + React Native + TypeScript 모바일 앱(`android/frontend/`)을 폰 실기기에서 띄우는 절차.
> Vision Camera + react-native-mediapipe(native module)를 쓰므로 **Expo Go 사용 불가** — 우리 전용 dev client APK를 한 번 만들어 폰에 설치해야 함.
> 백엔드(Spring + FastAPI) 로컬 셋업은 `.claude/backend-local-setup.md` 참조.

---

## 0. 사전 설치 (1회만)

### 0-1. Node + npm
```powershell
node --version   # v18+
npm --version
```

### 0-2. EAS CLI + Expo 계정
```powershell
npm install -g eas-cli
eas --version
eas login    # https://expo.dev 가입 후 username/password
```

### 0-3. Android Studio + adb (USB 디버깅 모드 사용 시)
- Android Studio 설치되면 adb는 `C:\Users\SSAFY\AppData\Local\Android\Sdk\platform-tools\adb.exe`에 자동 설치됨
- PATH에 영구 추가:
```powershell
$adbDir = "C:\Users\SSAFY\AppData\Local\Android\Sdk\platform-tools"
$userPath = [Environment]::GetEnvironmentVariable('PATH', 'User')
if ($userPath -notlike "*$adbDir*") {
  [Environment]::SetEnvironmentVariable('PATH', "$userPath;$adbDir", 'User')
}
$env:PATH = "$env:PATH;$adbDir"
adb version   # 확인
```

### 0-4. Windows 방화벽 (Wi-Fi가 Public 분류일 때 inbound 차단 우회)
**관리자 PowerShell** (시작 → "powershell" 우클릭 → "관리자 권한으로 실행") 1회만:
```powershell
New-NetFirewallRule -DisplayName "Spring 8080 (mobile dev)" -Direction Inbound -LocalPort 8080 -Protocol TCP -Action Allow -Profile Any
New-NetFirewallRule -DisplayName "Metro 8081 (mobile dev)" -Direction Inbound -LocalPort 8081 -Protocol TCP -Action Allow -Profile Any
```

> **언제 필요한가?** SSAFY 강의장 wifi, 카페 wifi, 폰 핫스팟 등은 보통 Public 분류. 같은 wifi여도 inbound 차단됨. 한 번만 등록하면 영구.

### 0-5. 폰 USB 디버깅 ON (USB 모드 사용 시, 1회만)
1. 설정 → 휴대전화 정보 → **빌드 번호 7번 탭** → "개발자가 되었습니다"
2. 시스템 → 개발자 옵션 → **USB 디버깅 ON**
3. PC와 USB 연결 시 폰의 "USB 디버깅 허용?" prompt → **허용** (이 PC 지문 항상 허용 체크)

### 0-6. dev client APK 빌드 + 폰 설치 (1회만, 또는 native 의존성 변경 시)
```powershell
cd C:\Users\SSAFY\Desktop\S14P31E104\android\frontend
npx expo prebuild --platform android --clean
eas build --profile development --platform android
```
- 클라우드 빌드 ~10~15분
- 완료되면 link 출력 → 폰 Chrome으로 link 열어 APK 다운로드 + 설치
- "출처를 알 수 없는 앱 설치" 권한 1회 허용
- 폰 홈에 우리 앱 아이콘 생김 (Expo Go 아닌 우리 전용 dev client)

> **재빌드 트리거**: §4 표 참조

---

## 1. 매일 작업 (4가지 환경 분기)

> 각 환경마다 PC↔폰 연결 방식 + Metro 띄우는 옵션 + `.env.local` 값이 다름. 본인 상황에 맞는 환경 한 가지 선택.

### 환경 A: 집/카페 — PC와 폰 같은 wifi (가장 빠름)

PC와 폰이 같은 wifi에 있고 client isolation 없는 경우.

```powershell
# 1. PC 현재 LAN IP 확인
Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -match 'Wi-Fi|이더넷' -and $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -ne '127.0.0.1' } | Select-Object IPAddress, InterfaceAlias

# 2. .env.local 수정 (예: 192.168.0.107)
#    EXPO_PUBLIC_API_URL=http://192.168.0.107:8080

# 3. Metro 띄우기
cd C:\Users\SSAFY\Desktop\S14P31E104\android\frontend
npx expo start --dev-client
```

폰에서 dev client 앱 실행 → 자동으로 PC LAN IP:8081 발견 + 연결.

### 환경 B: SSAFY 강의장 wifi — client isolation 차단 → USB + adb reverse (가장 안정적)

PC와 폰을 USB 케이블 연결 + adb로 port forward. wifi/네트워크 무관하게 동작.

```powershell
# 1. 폰 USB 연결 후 인식 확인
adb devices                          # device로 떠야 함

# 2. port forward (USB 뺄 때마다 사라짐 → 다시 연결 시 다시 실행)
adb reverse tcp:8081 tcp:8081        # Metro
adb reverse tcp:8080 tcp:8080        # Spring 백엔드
adb reverse --list                   # 확인

# 3. .env.local 수정
#    EXPO_PUBLIC_API_URL=http://localhost:8080
#    (폰 localhost = adb forward → PC 8080)

# 4. Metro 띄우기
cd C:\Users\SSAFY\Desktop\S14P31E104\android\frontend
npx expo start --dev-client
```

폰의 dev client 앱 실행 → `localhost:8081` 자동 연결.

> Metro 띄운 PowerShell 창은 작업 내내 살려둘 것. Ctrl+C 누르면 죽음.

### 환경 C: 폰 핫스팟 (PC가 폰 핫스팟 wifi에 연결) — 폰마다 client isolation 다름

PC가 폰 핫스팟에 연결된 상태. 일부 폰(SSAFY 강의장 외 환경 + 본인 폰)은 client isolation 꺼져있어 LAN 모드로 가능.

```powershell
# 1. PC 현재 IP 확인 (핫스팟 대역 — 보통 10.x.x.x 또는 192.168.43.x)
Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -match 'Wi-Fi' -and $_.IPAddress -notlike '169.254.*' } | Select-Object IPAddress, InterfaceAlias

# 2. PC 자체에서 LAN IP로 도달 가능한지 1차 확인 (Metro 떠있을 때)
Invoke-WebRequest http://<PC IP>:8081/status -UseBasicParsing
# → 200 OK + "packager-status:running"이면 PC 자체는 OK

# 3. 폰에서 PC IP에 도달 가능한지 2차 확인
#    폰 브라우저로 http://<PC IP>:8081 접속
#    → 페이지 응답 오면 client isolation 꺼져있음 → 환경 A 절차 진행 (.env.local IP + Metro)
#    → "사이트에 연결할 수 없음" 뜨면 client isolation → 환경 B (USB)로 갈아타기

# 4. 환경 A 동일하게 (.env.local IP 수정 + Metro)
```

핫스팟 wifi 변경할 때마다 PC IP 새로 받음 → `.env.local` 갱신.

### 환경 D: ngrok tunnel (인터넷만 있으면 OK, USB 없이) — 불안정

ngrok 정상일 때만. status 다운 또는 SSAFY 정책에 따라 막힘.

#### 첫 사용 시 (1회만): ngrok 가입 + auth token
1. https://dashboard.ngrok.com/signup 가입 (GitHub OAuth 빠름)
2. Your Authtoken 복사 (https://dashboard.ngrok.com/get-started/your-authtoken)
3. PowerShell에서:
```powershell
npx @expo/ngrok config add-authtoken <복사한 토큰>
```

#### 매일 사용
```powershell
cd C:\Users\SSAFY\Desktop\S14P31E104\android\frontend
npx expo start --dev-client --tunnel
```
- 첫 실행 시 `Install @expo/ngrok? Y/n` → Y
- tunnel URL 자동 발견 → 폰 dev client에 자동 연결

> **ngrok 막혔을 때 대체**: 환경 B(USB) 또는 환경 C(폰 핫스팟). USB가 가장 안정.

---

## 2. .env.local 환경 변수 (환경별)

`android/frontend/.env.local` (gitignored, 환경 바꿀 때마다 갱신):
```env
# 환경 A (집/카페 같은 wifi):
EXPO_PUBLIC_API_URL=http://<PC LAN IP>:8080

# 환경 B (USB + adb reverse):
EXPO_PUBLIC_API_URL=http://localhost:8080

# 환경 C (폰 핫스팟):
EXPO_PUBLIC_API_URL=http://<PC IP at 핫스팟 대역>:8080

# 환경 D (ngrok tunnel + 백엔드도 ngrok 노출 시):
EXPO_PUBLIC_API_URL=https://<백엔드 ngrok URL>
```

> `.env.local`에 `nonexistent.local` 같은 placeholder 두면 모바일이 `Network request failed` 던짐. 환경 바꿀 때 IP 갱신 필수.

`.env` 변경 후 Metro 재시작 (Ctrl+C → 다시 `expo start --dev-client`).

---

## 3. dev client 화면 수동 URL 입력 (Metro 자동 발견 안 될 때)

dev client 앱 첫 화면에 "Development servers — Select the local server when it appears here." 떠있는데 list에 안 뜨면:

1. PC에서 Metro 콘솔 출력 확인 — `Metro waiting on exp://...` 줄에서 정확한 URL 복사
2. 폰 dev client 화면에서 "**Enter URL manually**" 또는 비슷한 옵션 탭
3. 위 URL 입력 (예: `http://localhost:8081` 또는 `http://192.168.x.x:8081` 또는 `exp://xxx.ngrok-free.app`)

또는 Metro 띄울 때 host 명시:
```powershell
$env:REACT_NATIVE_PACKAGER_HOSTNAME = "<PC IP 또는 localhost>"
npx expo start --dev-client
```

---

## 4. dev client 재빌드 vs JS hot reload

| 변경 종류 | 액션 |
|---|---|
| `.tsx`/`.ts`/`.css` 코드 | Metro hot reload 즉시 (저장만) |
| `app.json` 일반 변경 | 폰 dev menu → Reload (`r` 키) |
| `npm install` 새 native 패키지 | dev client 재빌드 (§0-6) |
| `app.json` plugins/permissions 변경 | prebuild + dev client 재빌드 |
| `assets/mediapipe/*.task` 변경 | prebuild + dev client 재빌드 |
| `patches/*.patch` 변경 | dev client 재빌드 |
| `.env.local` 변경 | Metro 재시작 (Ctrl+C → 다시) |

폰 **dev menu 여는 법**: 폰 흔들기 (Shake) 또는 PowerShell에서 `adb shell input keyevent 82`. dev menu에서 Reload / Element Inspector / Performance Monitor 등.

---

## 5. 진단 명령 (뭐가 안 되는지 모를 때)

### 5-1. Metro가 떠있나?
```powershell
Get-NetTCPConnection -LocalPort 8081 -State Listen -ErrorAction SilentlyContinue
# → 출력 있으면 떠있음, 없으면 죽음
```

### 5-2. Spring 백엔드가 떠있나?
```powershell
Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue
```

### 5-3. PC 자체에서 Metro 도달 가능한가? (방화벽/binding 1차 체크)
```powershell
Invoke-WebRequest http://<PC LAN IP>:8081/status -UseBasicParsing
# → 200 OK이면 PC 측 정상. 폰 측 막힘 = wifi client isolation
```

### 5-4. Wi-Fi가 Public인가 Private인가? (방화벽 정책 확인)
```powershell
Get-NetConnectionProfile | Select-Object Name, NetworkCategory, IPv4Connectivity
# → NetworkCategory: Public이면 inbound default 차단 (§0-4 방화벽 rule 필요)
```

### 5-5. 폰이 PC IP에 도달하나?
폰 브라우저(Chrome 등)로 직접 `http://<PC IP>:8081` 접속 — 페이지 응답 오면 OK, "연결할 수 없음"이면 client isolation 또는 다른 wifi.

### 5-6. adb가 폰을 인식하나?
```powershell
adb devices
# → "<디바이스 ID>    device" 떠야 함
# → "unauthorized"면 폰에서 USB 디버깅 권한 prompt 다시 허용
# → 빈 list면 USB 케이블/포트/드라이버 문제
```

---

## 6. 자주 막히는 포인트

| 증상 | 원인 | 해결 |
|---|---|---|
| dev client 화면에 Metro 자동 발견 X | 다른 네트워크 또는 IP 변경 | §3 수동 URL 입력 또는 환경 분기 다시 |
| `Connection refused 8081` | Metro 안 떠있음 | `npx expo start --dev-client` 다시. PowerShell 창 살아있는지 §5-1 |
| `Connection refused 8080` (백엔드 호출) | Spring 8080 안 떠있음 | `cd backend; .\gradlew bootRun` (§5-2 확인) |
| `Network request failed` (백엔드 호출) | `EXPO_PUBLIC_API_URL`이 placeholder 또는 잘못된 IP | `.env.local` 갱신 + Metro 재시작 |
| `502 Bad Gateway` (Spring 응답) | FastAPI 안 떠있음 또는 path env override 누락 | `.claude/backend-local-setup.md` 참조 |
| EAS Build "archive too big" (>2GB) | git root부터 archive (monorepo) | repo root에 `.easignore` 작성 (다른 팀 디렉터리 제외 — 이미 있음) |
| EAS Build Gradle 컴파일 실패 | native 패키지 호환성 (특히 vision-camera 메이저 버전 충돌) | 패키지 버전 downgrade. 이력은 `.claude/sprint6_mediapipe_real_impl_progress.md` 참조 |
| `adb: device unauthorized` | 폰 USB 디버깅 권한 미허용 | 폰에서 prompt 다시 허용 + `adb kill-server; adb start-server` |
| `adb devices` 빈 list | USB 케이블 인식 X 또는 드라이버 | 다른 USB 포트/케이블, 폰 USB 모드 "파일 전송" 또는 "MTP" |
| `Failed to start tunnel` (ngrok) | ngrok status 다운 또는 네트워크 차단 | https://status.ngrok.com 확인. 안 되면 환경 B (USB)로 |
| 핫스팟 wifi에서 폰↔PC 안 됨 | 폰 핫스팟 client isolation | USB + adb reverse (환경 B)로 전환 |
| `[Frame Processor Error] RGBA_8888 config` | mediapipe + vision-camera frame format 불일치 | `<Camera>`에 `pixelFormat="rgb"` 추가 (이미 적용됨) |
| `생성된 gloss 시퀀스가 없습니다` (농인 검증 시) | 프레임은 정상 전송됐지만 백엔드 모델 매칭 X | 모바일 측 fix 아님. AI팀 모델 작업 진행 중일 때 정상. Metro 콘솔의 `[mediapipe] frames 추출 완료 { count: N, ... }` 로그로 우리 측 추출은 정상인지 확인 |
| 8080 또는 8081 inbound 막힘 | 방화벽 Public 프로필 차단 | §0-4 방화벽 rule 추가 (관리자 PowerShell) |
| Metro Bundler 자체가 시작 안 됨 | 포트 점유 또는 cache | `npx expo start --dev-client --clear` (cache reset) |

---

## 7. 빠른 체크리스트 (매일 작업 시작)

### 환경 B (USB — 강의장/핫스팟에서 가장 안정)
- [ ] 폰 USB 연결 + `adb devices` 확인
- [ ] `adb reverse tcp:8081 tcp:8081` + `adb reverse tcp:8080 tcp:8080`
- [ ] `.env.local`에 `EXPO_PUBLIC_API_URL=http://localhost:8080` 확인
- [ ] `cd android/frontend; npx expo start --dev-client`
- [ ] 폰 dev client 앱 실행 → 자동 연결
- [ ] (백엔드 검증 필요 시) Spring 8080 + FastAPI 8000 별도 띄움 (`.claude/backend-local-setup.md`)

### 환경 A (집 같은 wifi)
- [ ] PC LAN IP 확인 (§1-A 1번)
- [ ] `.env.local`에 `EXPO_PUBLIC_API_URL=http://<IP>:8080` 갱신
- [ ] Metro 재시작 (`.env` 변경 시 필수)
- [ ] 폰 dev client 앱 실행 → 자동 연결

---

## 8. 관련 문서

- 백엔드 셋업 (Spring + FastAPI 윈도우): `.claude/backend-local-setup.md`
- 백엔드 측 미해결 이슈 (path/hardcode/dep 누락): `.claude/backend_team_notes.md`
- API 명세: `.claude/mobile_api_spec.md`
- MediaPipe RN 통합 결정 history + lock-in: `.claude/sprint6_mediapipe_real_impl_progress.md`
- MediaPipe 검증 (팀원 영역): `docs/mediapipe-testing.md`
