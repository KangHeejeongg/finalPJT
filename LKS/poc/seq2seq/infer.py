"""
GlossTranslator: fine-tuned T5 기반 글로스 ↔ 한국어 추론

기존 ollama 기반 함수와 동일한 인터페이스로 교체 가능:
  gloss_to_korean(gloss_str)   → str
  korean_to_gloss(korean)      → List[str]
"""
from pathlib import Path
from typing import List, Optional

import torch

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import SEQ2SEQ_MODEL_DIR
from seq2seq.data_builder import GLOSS_TO_KO_PREFIX, KO_TO_GLOSS_PREFIX


class GlossTranslator:
    """
    fine-tuned pko-t5-small 로드 및 추론.
    싱글톤 패턴: 한 번 로드 후 재사용.
    """

    def __init__(self, model_dir: Optional[Path] = None):
        from transformers import AutoTokenizer, T5ForConditionalGeneration

        model_dir = model_dir or (SEQ2SEQ_MODEL_DIR / "best")
        if not model_dir.exists():
            raise FileNotFoundError(
                f"학습된 모델 없음: {model_dir}\n"
                "먼저 실행: python -m seq2seq.train"
            )

        print(f"[GlossTranslator] 모델 로드: {model_dir}")
        self.tokenizer = AutoTokenizer.from_pretrained(str(model_dir))
        self.model     = T5ForConditionalGeneration.from_pretrained(str(model_dir))
        self.device    = "cuda" if torch.cuda.is_available() else "cpu"
        self.model.to(self.device).eval()
        print(f"[GlossTranslator] 준비 완료 ({self.device})")

    def _generate(self, text: str, max_length: int = 128) -> str:
        inputs = self.tokenizer(
            text,
            return_tensors="pt",
            max_length=128,
            truncation=True,
        ).to(self.device)

        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_length=max_length,
                num_beams=4,
                early_stopping=True,
                no_repeat_ngram_size=3,
            )
        return self.tokenizer.decode(outputs[0], skip_special_tokens=True).strip()

    def gloss_to_korean(self, gloss_str: str) -> str:
        """글로스 시퀀스 → 자연어 한국어"""
        if not gloss_str.strip():
            return ""
        return self._generate(GLOSS_TO_KO_PREFIX + gloss_str.strip())

    def korean_to_gloss_str(self, korean: str) -> str:
        """한국어 → 글로스 시퀀스 (문자열)"""
        if not korean.strip():
            return ""
        return self._generate(KO_TO_GLOSS_PREFIX + korean.strip())

    def korean_to_gloss(self, korean: str, word_db_glosses: Optional[set] = None) -> List[str]:
        """
        한국어 → 글로스 리스트.
        word_db_glosses가 주어지면 DB에 있는 토큰만 통과.
        """
        raw = self.korean_to_gloss_str(korean)
        tokens = raw.strip().split()
        if word_db_glosses:
            tokens = [t for t in tokens if t in word_db_glosses]
        return tokens


# ── 모듈 레벨 싱글톤 (기존 코드 교체용) ────────────────────────────────────

_translator: Optional[GlossTranslator] = None


def _get_translator() -> GlossTranslator:
    global _translator
    if _translator is None:
        _translator = GlossTranslator()
    return _translator


def gloss_to_korean(gloss_str: str) -> str:
    """기존 sign_to_speech/gloss_to_korean.py 교체용"""
    return _get_translator().gloss_to_korean(gloss_str)


def korean_to_gloss(korean: str, word_db_glosses: Optional[set] = None) -> List[str]:
    """기존 speech_to_sign/korean_to_gloss.py 교체용"""
    return _get_translator().korean_to_gloss(korean, word_db_glosses)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--gloss",  type=str, help="글로스 → 한국어 테스트")
    parser.add_argument("--korean", type=str, help="한국어 → 글로스 테스트")
    args = parser.parse_args()

    t = GlossTranslator()

    if args.gloss:
        print(f"한국어: {t.gloss_to_korean(args.gloss)}")
    elif args.korean:
        print(f"글로스: {t.korean_to_gloss(args.korean)}")
    else:
        tests = [
            ("글로스→한국어", "버스 곳 내리다 맞다"),
            ("글로스→한국어", "지하철 갈아타다 방법"),
            ("한국어→글로스", "여기서 버스 내리는 게 맞나요?"),
            ("한국어→글로스", "지하철 환승은 어떻게 하나요?"),
        ]
        for direction, text in tests:
            if direction == "글로스→한국어":
                print(f"  {text} → {t.gloss_to_korean(text)}")
            else:
                print(f"  {text} → {t.korean_to_gloss(text)}")
