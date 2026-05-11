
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
**관리자 PowerShell**에서 1회만:
```powershell
New-NetFirewallRule -DisplayName "Spring 8080 (mobile dev)" -Direction Inbound -LocalPort 8080 -Protocol TCP -Action Allow -Profile Any
New-NetFirewallRule -DisplayName "Metro 8081 (mobile dev)" -Direction Inbound -LocalPort 8081 -Protocol TCP -Action Allow -Profile Any
```

### 0-5. 폰 USB 디버깅 ON (USB 모드 사용 시)
1. 설정 → 휴대전화 정보 → **빌드 번호 7번 탭**
2. 시스템 → 개발자 옵션 → **USB 디버깅 ON**
3. PC와 USB 연결 시 폰의 "USB 디버깅 허용?" prompt → 허용

### 0-6. dev client APK 빌드 + 폰 설치 (1회만, 또는 native 의존성 변경 시)
```powershell
cd C:\Users\SSAFY\Desktop\S14P31E104\android\frontend
npx expo prebuild --platform android --clean
eas build --profile development --platform android
```
- 클라우드 빌드 ~10~15분
- 완료되면 link 출력 → 폰 Chrome으로 link 열어 APK 다운로드 + 설치
- "출처를 알 수 없는 앱 설치" 권한 1회 허용

> **다시 빌드해야 하는 경우**: 새 native 패키지 install (`npm install react-native-...`), `app.json` plugins/permissions 변경, `package.json` native dep 변경 시. JS-only 변경은 다시 빌드 X.

---

## 1. 매일 작업 (3가지 환경별)

### 환경 A: 집/카페 — PC와 폰 같은 wifi
가장 빠름. 셋업 X.

```powershell
cd C:\Users\SSAFY\Desktop\S14P31E104\android\frontend
npx expo start --dev-client
```
- `.env.local`의 `EXPO_PUBLIC_API_URL`은 PC LAN IP (예: `http://192.168.x.x:8080`)
- 폰 dev client 실행 → 자동으로 PC LAN IP 발견 + 연결

### 환경 B: SSAFY 강의장 wifi 또는 폰 핫스팟 — client isolation 차단
USB 케이블 + adb reverse 사용. 가장 안정적.

```powershell
# 폰 USB 연결 후
adb devices                          # 폰 인식 확인 (device로 떠야)
adb reverse tcp:8081 tcp:8081        # Metro
adb reverse tcp:8080 tcp:8080        # Spring 백엔드
adb reverse --list                   # 확인

# Metro 띄우기
cd C:\Users\SSAFY\Desktop\S14P31E104\android\frontend
npx expo start --dev-client
```
- `.env.local`의 `EXPO_PUBLIC_API_URL`은 `http://localhost:8080` (폰 localhost = adb forward → PC 8080)
- Metro 창은 작업 내내 살려둘 것 (Ctrl+C 누르면 죽음)
- USB 빼면 reverse 사라짐 → 다시 연결 시 reverse 명령만 다시

### 환경 C: ngrok tunnel — wifi/USB 없이
ngrok 정상일 때만. status 다운 또는 SSAFY 정책 시 막힘.

```powershell
cd C:\Users\SSAFY\Desktop\S14P31E104\android\frontend
npx expo start --dev-client --tunnel
```
- 첫 실행 시 `Install @expo/ngrok? Y/n` → Y
- tunnel URL 자동 발견 → dev client 연결

---

## 2. .env.local 환경 변수

`android/frontend/.env.local` (gitignored, 환경별 갱신):
```env
# 환경 A (같은 wifi):
EXPO_PUBLIC_API_URL=http://<PC LAN IP>:8080

# 환경 B (USB + adb reverse):
EXPO_PUBLIC_API_URL=http://localhost:8080

# 환경 C (ngrok tunnel + 백엔드도 ngrok 노출 시):
EXPO_PUBLIC_API_URL=https://<백엔드 ngrok URL>
```

`.env` 변경 후 Metro 재시작 (Ctrl+C → 다시 `expo start --dev-client`).

---

## 3. 자주 막히는 포인트

| 증상 | 원인 | 해결 |
|---|---|---|
| dev client 화면에 Metro 자동 발견 X | 다른 네트워크 또는 IP 변경 | 환경 분기 다시. 또는 dev client에서 "Enter URL manually" → `http://<IP>:8081` |
| `Connection refused 8081` | Metro 안 떠있음 | `npx expo start --dev-client` 다시. PowerShell 창 살아있는지 확인 |
| `Connection refused 8080` (백엔드 호출) | Spring 8080 안 떠있음 | `cd backend; .\gradlew bootRun` |
| `Network request failed` (백엔드 호출) | `EXPO_PUBLIC_API_URL`이 placeholder 또는 잘못된 IP | `.env.local` 갱신 + Metro 재시작 |
| `502 Bad Gateway` (Spring 응답) | FastAPI 안 떠있음 또는 path env override 누락 | `.claude/backend-local-setup.md` 참조 |
| EAS Build "archive too big" (>2GB) | git root부터 archive (monorepo) | repo root에 `.easignore` 작성 (다른 팀 디렉터리 제외) |
| EAS Build Gradle 컴파일 실패 | native 패키지 호환성 (특히 vision-camera 메이저) | 패키지 버전 downgrade 또는 다른 라이브러리 |
| `adb: device unauthorized` | 폰 USB 디버깅 권한 미허용 | 폰에서 prompt 다시 허용 + `adb kill-server; adb start-server` |
| `adb devices` 빈 list | USB 케이블 인식 X 또는 드라이버 | 다른 USB 포트/케이블, 폰 USB 모드 "파일 전송" 또는 "MTP" |
| `Failed to start tunnel` (ngrok) | ngrok status 다운 또는 네트워크 차단 | https://status.ngrok.com 확인. 안 되면 환경 B (USB)로 |
| 핫스팟 wifi에서 폰↔PC 안 됨 | client isolation | USB + adb reverse (환경 B)로 전환 |

---

## 4. dev client 재빌드 vs JS hot reload

| 변경 종류 | 액션 |
|---|---|
| `.tsx`/`.ts` 코드 | Metro hot reload 즉시 (저장만) |
| `app.json` 일반 변경 | Metro reload (`r` 키) |
| `npm install` 새 native 패키지 | dev client 재빌드 (0-6 단계) |
| `app.json` plugins/permissions 변경 | prebuild + dev client 재빌드 |
| `.env.local` 변경 | Metro 재시작 |

---

## 5. 빠른 체크리스트 (매일 작업 시작)

### 환경 B (USB) 기준
- [ ] 폰 USB 연결 + `adb devices` 확인
- [ ] `adb reverse tcp:8081 tcp:8081 && adb reverse tcp:8080 tcp:8080`
- [ ] `npx expo start --dev-client`
- [ ] 폰 dev client 앱 실행 → 자동 연결
- [ ] (백엔드 검증 필요 시) Spring 8080 + FastAPI 8000 별도 띄움 (`.claude/backend-local-setup.md`)

---

## 6. 관련 문서

- 백엔드 셋업: `.claude/backend-local-setup.md`
- API 명세: `.claude/mobile_api_spec.md`
- MediaPipe 핸드오프: `.claude/react_native_mediapipe_guide.md`
- MediaPipe 검증: `docs/mediapipe-testing.md`
