
```markdown
# FastAPI AI 서버

## 개요
- RunPod RTX 4090 GPU 서버에서 실행되는 AI 추론 서버
- Spring Boot 백엔드와 REST API로 통신
- GitLab release 브랜치 push 시 Jenkins가 자동으로 RunPod에 배포

## 서버 접속 방법

### EC2 통해서 RunPod 접속
```bash
# 1. EC2 접속
ssh -i "C:\keys\K14E104T.pem" ubuntu@k14e104.p.ssafy.io

# 2. RunPod 접속
ssh [RunPod SSH 주소] -i ~/.ssh/id_ed25519
```

## 개발 환경 세팅

### 처음 개발 시작할 때
```bash
# 1. RunPod 접속 후
cd /workspace/fastapi

# 2. 깃에서 최신 코드 받기
git clone https://lab.ssafy.com/s14-final/S14P31E104.git temp
cp -r temp/fastapi/* /workspace/fastapi/
rm -rf temp

# 3. 라이브러리 설치
pip install -r requirements.txt
```

### .env 파일 설정 (모델 생기면)
```bash
cd /workspace/fastapi
cp .env.example .env
nano .env  # 실제 값으로 수정
```

### 모델 파일 업로드 (모델 생기면)
```bash
# 로컬에서 RunPod으로 모델 파일 전송
scp -i ~/.ssh/id_ed25519 모델파일.pt [RunPod SSH 주소]:/workspace/fastapi/models/
```

## 코드 작성 규칙

### 새 API 추가할 때
```python
# main.py에 추가
@app.post("/새기능")
def 새기능(data: 입력모델):
    # 코드 작성
    return {"result": 결과}
```

### 새 라이브러리 설치할 때
```bash
# 1. 설치
pip install 새라이브러리

# 2. requirements.txt 업데이트 (중요!)
pip freeze | grep 새라이브러리 >> requirements.txt

# 3. 깃에 반영
git add requirements.txt
git commit -m "chore: 새라이브러리 추가"
git push origin feature/브랜치명
```

### ⚠️ requirements.txt 작성 규칙
- 새 라이브러리 설치하면 **반드시** requirements.txt 업데이트
- `pip freeze > requirements.txt` 는 사용 금지 (불필요한 패키지 다 들어감)
- 버전은 `==` 으로 고정해서 작성
  ```
  # 좋은 예시
  fastapi==0.115.0
  torch==2.4.1+cu124
  
  # 나쁜 예시
  pip freeze > requirements.txt  (불필요한 패키지 수백개 들어감)
  ```

## 브랜치 전략
```
feature/기능명 → develop → release
                              ↓
                        Jenkins 자동 배포
                              ↓
                    RunPod FastAPI 자동 반영
```

## 자동 배포 흐름
```
1. feature 브랜치에서 코드 작성
2. develop으로 MR
3. develop → release로 MR
4. release merge 시 Jenkins 자동 실행
   - GitLab에서 최신 코드 pull
   - requirements.txt 기반 라이브러리 설치
   - FastAPI 서버 재시작
5. Mattermost 알림 수신
```

## API 문서
```
https://[RunPod URL]/docs  # Swagger UI 자동 생성
```

## Pod 재시작 시
```
1. Pod 시작하면 autostart.sh 자동 실행
2. 라이브러리 자동 설치
3. FastAPI 서버 자동 시작
4. RunPod URL 확인 후 희정님한테 전달
   → Jenkins Credentials 업데이트 필요
```

## .gitignore 포함 항목
```
.env          → 직접 생성 필요 (.env.example 참고)
*.pt, *.pth   → 모델 파일 (직접 업로드 필요)
*.log         → 로그 파일
```

## 주의사항
- `/workspace/fastapi/` 안에서만 작업할 것
- 모델 파일은 git에 올리지 말 것 (용량 큼)
- 새 라이브러리 추가 시 requirements.txt 반드시 업데이트
- Pod 껐다 켜면 URL 바뀌니까 희정님한테 꼭 알려줄 것
```

