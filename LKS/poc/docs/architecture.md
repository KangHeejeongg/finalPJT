# PoC 아키텍처 설계 의도

## 왜 이 구조로 만들었나

### 핵심 목표
농인 ↔ 청인 양방향 실시간 번역 PoC. 기능 검증이 목적이라 정확도보다 **파이프라인 완결성**을 우선했다.

---

## Sign-to-Speech (농인 → 청인)

```
keypoint (T, 134) → LSTM+CTC → 글로스 시퀀스 → T5/LLM → 한국어 → TTS
```

### LSTM + CTC를 고른 이유
- Transformer 대비 구현이 단순하고, 시퀀스 길이 가변성을 CTC로 처리
- Jetson Nano 배포 기준으로 모델 크기를 최소화해야 했음
- 134차원 keypoint (pose 25 + 양손 각 21, x/y만) → Linear projection → Bi-LSTM → CTC

### Keypoint 정규화
카메라 거리 변화에 강건하게 만들기 위해 어깨 중심 기준 상대좌표 + 어깨 너비 스케일링 적용.
confidence 값은 제외 (노이즈 원인).

### CTC 선택 이유
수어는 글로스 경계가 명확하지 않은 연속 동작이라 글로스 수와 프레임 수가 불일치함.
CTC는 alignment 없이 학습 가능해서 수어 인식에 자연스럽게 맞음.

---

## Speech-to-Sign (청인 → 농인)

```
음성/텍스트 → Whisper STT → 한국어 → RAG+LLM/T5 → 글로스 → word_db → ffmpeg concat
```

### RAG + LLM 조합을 쓴 이유
LLM에게 전체 어휘(3,000개)를 프롬프트에 넣으면 hallucination 발생.
RAG로 의미 유사 글로스 후보(top-k)만 좁혀서 LLM에 전달 → LLM이 그 안에서만 선택.

```
"지하철 환승은 어떻게 하나요?"
  → ko-sroberta 임베딩 → 유사도 검색
  → 후보: [지하철(0.82), 갈아타다(0.71), 방법(0.64)]
  → LLM: "이 중에서만 골라서 수어 순서로 배열"
  → ["지하철", "갈아타다", "방법"]
```

### word_db.json 단일 소스 원칙
초기에는 단어 DB와 문장 DB가 분리되어 있었는데, 어휘가 중복되고 관리가 복잡했음.
`word_db.json = {글로스: 클립경로}` 하나로 통합 → vocab, RAG 인덱스, CTC 어휘 모두 여기서 파생.

---

## T5 fine-tuning (seq2seq/)

### 왜 T5인가
- Jetson Nano에 ollama(7B+) 올리기 불가 → 경량 모델 필요
- pko-t5-small (60M params) → ~240MB, Jetson 4GB RAM 안에 들어감
- 한국어 특화 pre-trained 모델 (paust/pko-t5-small)

### 학습 데이터: GKSL
- AIRC-KETI/GKSL-dataset: KETI × KAIST 공동 작업
- NIA-2020 기반 → AIHUB와 동일 출처 → 글로스 어휘 호환
- 16K (글로스, 자연어) 쌍, 양방향 학습 (task prefix 방식)

### word_db 필터링 학습 의도
T5가 GKSL 전체 어휘로 학습되면 word_db에 없는 글로스를 생성할 수 있음.
k2g(Korean→gloss) target을 word_db 교집합으로 필터링해서 재학습 → 실제 영상 재생 가능한 글로스만 출력.

### task prefix 방식
단일 모델로 양방향 처리:
- `"글로스를 한국어로 번역: {gloss}"` → 자연어
- `"한국어를 글로스로 변환: {korean}"` → 글로스

---

## 백엔드 선택 구조 (TRANSLATION_BACKEND)

```python
# config.py
TRANSLATION_BACKEND = "ollama"  # "t5" | "ollama" | "openai"
```

개발 환경(ollama)과 배포 환경(t5)을 코드 변경 없이 전환하기 위해 설계.
두 방향(gloss→Korean, Korean→gloss) 모두 동일한 변수로 제어.

---

## 알려진 한계

### KSL 의문문/평서문 구분 불가
KSL에서 의문문은 글로스가 아니라 비수지 기호(눈썹, 표정)로 구분됨.
현재 gloss-only 입력으로는 모델이 의문문/평서문을 구분할 수 없음.
해결 방향: 수어 인식 시 표정 감지 → `<Q>` 토큰 추가.

### Vocab Coverage 미완
GKSL 어휘 > word_db 어휘. word_db 필터링 재학습으로 완화했지만,
근본 해결은 AIHUB 데이터 추가 다운로드로 word_db를 키우는 것.

### CTC 모델 미학습
현재 LSTM+CTC 모델은 구조만 구현되어 있고, 학습은 AIHUB keypoint 데이터 준비 후 진행 예정.
