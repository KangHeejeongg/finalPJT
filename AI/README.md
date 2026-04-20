# 손편지 AI 파이프라인

농인(청각장애인)↔청인 실시간 양방향 수어 번역 AI 서버.

## 두 방향 파이프라인

| 방향 | 경로 | 설명 |
|-----|------|------|
| A (청인→농인) | `pipeline_a/` | 음성 → STT → 어순 변환 → 에셋 DB → 키포인트 시퀀스 |
| B (농인→청인) | `pipeline_b/` | 키포인트 스트림 → 수어 인식 → 한국어 문장 → TTS |

## 환경 설정

```bash
# conda 환경 생성 (PyTorch CUDA 12.1 포함)
conda env create -f environment.yml
conda activate sonpyeonji-ai

# .env 파일 생성 (DB/Redis/API 키 설정)
cp .env.example .env
```

## PoC 실행 순서

```
Phase 0: shared/ + data/aihub_ingest.py   ← 모든 PoC 선결 조건
Phase 1: pipeline_a/asset_db/             ← ML 불필요, 빠른 검증
Phase 1: pipeline_a/stt/                  ← STT 독립 검증
Phase 2: pipeline_a/ordering/             ← 어순 변환
Phase 2: pipeline_b/recognition/          ← 수어 단어 인식 모델
Phase 3: pipeline_b/ 나머지               ← WS + 글로스→한국어 + TTS
Phase 4: E2E 통합                         ← 전체 연결
```

## 서버 실행

```bash
# Pipeline-A (SpeechToSign)
uvicorn pipeline_a.api_server:app --host 0.0.0.0 --port 8001 --workers 1

# Pipeline-B (SignToSpeech)
uvicorn pipeline_b.api_server:app --host 0.0.0.0 --port 8002 --workers 1
```

## 테스트

```bash
pytest tests/ -v
```
