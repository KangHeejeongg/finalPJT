# test-client

Spring `TranslationClient` 연동 확인용 FastAPI 서버다.

## 엔드포인트

- `GET /health`
- `POST /sign2speech`

## 로컬 실행

```bash
cd test-client
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Docker 실행

```bash
cd test-client
docker build -t sign2speech-test-client .
docker run --rm -p 8000:8000 sign2speech-test-client
```

## 응답 동작

- 요청을 받으면 2초 대기
- 이후 Spring이 기대하는 형식의 가짜 응답 반환
