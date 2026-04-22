# 주요 설계 결정 기록 (Decision Log)

개발 중 내린 주요 결정과 그 이유를 기록합니다.
"왜 이렇게 했지?"라는 질문에 대한 답변 모음.

---

## D-001. 단어/문장 DB 통합

**결정**: `word_db_builder` + `sentence_gloss_db_builder` → `unified_db_builder` 통합

**이유**:
- 두 소스의 글로스 어휘가 겹침 (문장 morpheme에도 단어 글로스 포함)
- vocab, RAG 인덱스, CTC 레이블이 서로 다른 어휘를 참조하면 파이프라인 불일치 발생
- 단일 소스(`word_db.json`)로 관리하면 데이터 추가 시 한 곳만 재실행

---

## D-002. LLM 대신 T5-small fine-tuning 채택

**결정**: ollama(gemma4 7B+) → pko-t5-small(60M) fine-tuning으로 전환 지원

**이유**:
- 최종 배포 환경이 Jetson Nano (4GB RAM) → ollama 실행 불가
- T5-small ~240MB, 추론 속도 ~140ms/sample (GPU 기준)
- GKSL 데이터(AIHUB 동일 출처)로 fine-tuning 시 BLEU 73.79 달성 → 실용 수준

**트레이드오프**: 도메인 외 문장 일반화 능력은 LLM 대비 낮음

---

## D-003. TRANSLATION_BACKEND config 변수

**결정**: `config.py`의 변수 하나로 번역 백엔드 전환

**이유**:
- 개발 중에는 ollama로 빠르게 테스트, 배포 시 t5로 전환하는 워크플로우
- 코드 분기를 한 곳에서 관리 → 실수 방지
- openai 옵션은 정확도 비교 실험용

---

## D-004. RAG threshold 0.35 기본값

**결정**: 유사도 0.35 미만 글로스는 후보에서 제외

**이유**:
- 너무 낮으면 관련 없는 글로스가 LLM에 전달되어 노이즈 증가
- 너무 높으면 후보가 너무 적어 LLM이 선택지 부족
- 0.35는 실험적으로 "의미적으로 관련 있다"고 볼 수 있는 최솟값

threshold 미달 시 fallback: threshold=0 으로 낮춰 top-3만 반환.

---

## D-005. k2g 학습 데이터 word_db 필터링

**결정**: Korean→gloss 방향 학습 시 target 글로스를 word_db 어휘로만 구성

**이유**:
- T5가 GKSL 전체 어휘로 학습되면 word_db에 없는 글로스 생성 → 영상 재생 불가
- 필터링 후 빈 시퀀스가 되는 샘플은 학습에서 제외
- gloss→Korean 방향은 필터링 불필요 (입력이 글로스라 생성 제약 없음)

**트레이드오프**: word_db 미보유 어휘에 대한 k2g 능력 저하. word_db 확장 시 재학습 필요.

---

## D-006. F각도 클립만 word_db에 사용

**결정**: AIHUB 단어 영상 5각도(F/B/L/R/S) 중 F(정면)만 클립 추출

**이유**:
- Speech-to-Sign 재생 시 단일 앵글 통일이 자연스러움
- 5각도 전체 사용 시 word_db 크기 5배 증가 → 관리 복잡도 vs 효과 불균형
- 추후 다각도 합성이 필요하면 별도 파이프라인으로 분리 예정

---

## D-007. CTC greedy decode (beam search 미사용)

**결정**: 추론 시 greedy decode 사용

**이유**:
- PoC 단계에서 속도 우선
- 실시간 스트리밍(StreamingDecoder) 구조에서 beam search는 레이턴시 증가
- 추후 품질 개선 단계에서 beam search 또는 LM 결합 decode로 교체 예정

---

## D-008. 의문문/평서문 미구분 (현재 한계)

**결정**: 현재 버전에서는 의문문/평서문을 글로스로 구분하지 않음

**이유**:
- KSL 의문문은 비수지 기호(표정)로 결정 → 글로스 텍스트에 정보 없음
- GKSL 학습 데이터 자체가 글로스만 제공 → 모델 학습 불가
- PoC 범위를 초과하는 작업

**해결 방향**:
1. 단기: 의문사 토큰(어디, 어떻게 등) 기반 후처리 규칙
2. 중기: 수어 인식 모델에서 표정 감지 → `<Q>` 토큰 추가 후 재학습
