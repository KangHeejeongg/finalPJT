# 환경 설정 및 패키지 버전 고정

## 고정 버전 이유

```
transformers==4.44.2
tokenizers==0.19.1
```

`transformers 5.x` + `tokenizers 0.20+` 조합에서 T5 slow tokenizer의 `Unigram()` API가
dict → list of tuples로 변경되어 호환 오류 발생. 4.44.2 + 0.19.1 조합이 검증된 버전.

**버전을 임의로 올리지 말 것.**

## 필수 추가 패키지 (requirements.txt 미포함 시 발생 오류)

| 패키지 | 용도 | 오류 증상 |
|---|---|---|
| `sentencepiece` | T5 tokenizer 백엔드 | `ModuleNotFoundError: No module named 'sentencepiece'` |
| `accelerate>=0.21.0` | Seq2SeqTrainer 필수 | `ImportError: requires accelerate>=0.21.0` |

## GPU 확인

```bash
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

T5 학습은 GPU 없이도 동작하나 epoch당 수 시간 소요. GPU 강력 권장.

## ollama 설정

```bash
ollama list       # 설치된 모델 확인
# gemma4:e4b 필요
```

`TRANSLATION_BACKEND = "ollama"` 사용 시 ollama 서버가 `localhost:11434`에서 실행 중이어야 함.
