# test-client

Spring `TranslationClient` 연동 확인용 FastAPI 서버다.

## 엔드포인트

- `GET /health`
- `POST /sign2speech`
- `GET /static/audio/{fileName}`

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
- 이후 Spring이 기대하는 sign-to-speech 응답 형식(`type`, `source`, `glosses`, `korean`, `audio_url`, `audio`)을 반환
- `audio_url`로 내려준 `/static/audio/sample-sign2speech.mp3` 요청 시 `audio/mpeg` 바이너리 응답 반환
