# E104 Workspace

이 워크스페이스는 여러 실험 저장소를 함께 관리합니다. 현재 서버 MVP와 seq2seq 재구성의 기준 프로젝트는 [`LKS/README.md`](/C:/SSAFY/E104/S14P31E104/LKS/README.md)입니다.

## 디렉터리 개요

- `AI/`
  - 초기 FastAPI 파이프라인, STT/ordering/asset DB 기반 PoC 코드
- `dashbord/`
  - MediaPipe/OpenPose 변환기와 프론트엔드 보조 프로젝트
- `LKS/`
  - 현재 주력 프로젝트
  - RunPod/Jetson 공용을 염두에 둔 FastAPI MVP 서버
  - `speech-to-sign`, `sign-to-speech`, seq2seq 학습/평가 코드 포함
- `TIL/`
  - 작업 로그와 메모

## 지금 봐야 할 문서

- 서버 실행, Swagger, 테스트, RunPod 준비:
  - [`LKS/README.md`](/C:/SSAFY/E104/S14P31E104/LKS/README.md)
- leakage-free seq2seq 데이터셋 산출물:
  - [`LKS/data/derived/seq2seq/dataset.json`](/C:/SSAFY/E104/S14P31E104/LKS/data/derived/seq2seq/dataset.json)
  - [`LKS/data/derived/seq2seq/dataset_report.json`](/C:/SSAFY/E104/S14P31E104/LKS/data/derived/seq2seq/dataset_report.json)

## 현재 상태

- FastAPI MVP 서버는 `LKS/app/main.py` 기준으로 동작합니다.
- seq2seq 데이터셋은 GKSL + 말뭉치(`malmoongchi`)를 합쳐 다시 생성하도록 정리했습니다.
- split은 example 단위가 아니라 `normalized Korean <-> normalized gloss` 연결 컴포넌트 단위로 나눠서 `train/val/test leakage`를 막습니다.
- 실행/테스트 기준은 `conda` 환경으로 문서화했습니다.
