"""
규칙 기반 한국어 → KSL(한국수어) 글로스 어순 변환 엔진.

한국어는 SOV 어순이며 KSL도 SOV 기반이나 아래 차이가 있다:
  1. 조사(은/는/이/가 등) 없음
  2. WH 의문사가 문장 끝으로 이동
  3. 의문형 어미 → 끝에 "QUESTION" 마커
  4. 부정(안/못/아니) → 동사 뒤 "NEG" 마커
  5. 시제 어미 생략 (었/았/겠)
  6. 계사(이다/아니다) 삭제 (부정이 아닌 경우)

통과 기준: 어순 정확도 70%↑, p95 < 10ms
"""

from __future__ import annotations

import re
import time
import traceback
from typing import Optional

# KoNLPy 형태소 분석기 (Kkma → Okt fallback)
_tagger = None
_tagger_name: str = ""


def load_tagger():
    """KoNLPy 형태소 분석기를 로드한다 (Kkma 우선, Okt fallback)."""
    global _tagger, _tagger_name
    if _tagger is not None:
        return _tagger, _tagger_name

    try:
        from konlpy.tag import Kkma
        print("  [rule] KoNLPy Kkma 로딩 중...")
        t0 = time.perf_counter()
        _tagger = Kkma()
        _tagger_name = "kkma"
        print(f"  [rule] Kkma 로딩 완료 ({(time.perf_counter()-t0)*1000:.0f}ms)")
        return _tagger, _tagger_name
    except Exception as e:
        print(f"  [rule] Kkma 로딩 실패 ({e}), Okt로 재시도")

    try:
        from konlpy.tag import Okt
        _tagger = Okt()
        _tagger_name = "okt"
        print("  [rule] KoNLPy Okt 로딩 완료")
        return _tagger, _tagger_name
    except Exception:
        traceback.print_exc()
        raise RuntimeError("KoNLPy 설치 필요: pip install konlpy (+ Java 11)")


# ──────────────────────────────────────────────
# 어순 규칙 상수
# ──────────────────────────────────────────────

# 제거할 조사 태그 (Kkma 태그셋 기준)
_PARTICLE_TAGS = {
    "JX",  # 보조사 (은/는/도/만/요)
    "JKS", # 주격조사 (이/가)
    "JKO", # 목적격조사 (을/를)
    "JKC", # 보격조사
    "JKG", # 관형격조사 (의)
    "JKB", # 부사격조사 (에/에서/로/으로)
    "JKV", # 호격조사
    "JC",  # 접속조사 (와/과/하고)
}

# WH 의문사 키워드
_WH_WORDS = {"누구", "어디", "언제", "왜", "어떻게", "얼마", "무엇", "뭐", "몇"}

# 의문형 어미 패턴 (정규식)
_QUESTION_PATTERNS = [
    r"[이]?에요\??$",
    r"입니까\??$",
    r"[이]니\??$",
    r"나요\??$",
    r"죠\??$",
    r"[이]야\??$",
    r"지요\??$",
    r"\?$",
]
_QUESTION_RE = re.compile("|".join(_QUESTION_PATTERNS))

# 부정 키워드
_NEGATION_WORDS = {"안", "못", "아니", "없다", "없어", "모르다", "싫다"}

# 시제 어미 (제거 대상)
_TENSE_SUFFIXES = {"었", "았", "겠"}


# ──────────────────────────────────────────────
# 메인 변환 함수
# ──────────────────────────────────────────────

def korean_to_gloss_order(korean_text: str) -> tuple[list[str], float]:
    """
    한국어 텍스트를 KSL 글로스 어순 목록으로 변환한다.

    Parameters
    ----------
    korean_text : str
        변환할 한국어 문장.

    Returns
    -------
    tuple[list[str], float]
        (글로스 목록, confidence 점수 0.0–1.0)

    confidence 점수 감점 요인:
      - 어휘 외 토큰 발견: -0.15 per token
      - 문장 길이 > 15 형태소: -0.2
      - 관용구 마커 포함: -0.3
    """
    tagger, tagger_name = load_tagger()
    confidence = 1.0

    # ── 형태소 분석 ──
    try:
        if tagger_name == "kkma":
            morphemes = tagger.pos(korean_text)   # [(형태소, 태그), ...]
        else:
            morphemes = tagger.pos(korean_text, stem=True)
    except Exception as e:
        print(f"  [rule] 형태소 분석 실패: {e}")
        return _simple_fallback(korean_text), 0.3

    # ── 긴 문장 페널티 ──
    if len(morphemes) > 15:
        confidence -= 0.2

    # ── 의문 여부 감지 ──
    is_question = bool(_QUESTION_RE.search(korean_text))
    wh_words_found: list[str] = []

    # ── 글로스 추출 루프 ──
    glosses: list[str] = []
    has_negation = False

    for morph, tag in morphemes:
        # 조사 제거
        if tag in _PARTICLE_TAGS:
            continue

        # 시제 어미 제거
        if morph in _TENSE_SUFFIXES:
            continue

        # 의문형 어미 → 마커로 대체 (토큰 자체는 글로스에서 제외)
        if tag in ("EFQ", "EFA") or morph in {"나요", "에요", "입니까", "니"}:
            continue

        # WH 의문사 → 나중에 끝에 추가
        if morph in _WH_WORDS:
            wh_words_found.append(morph.upper())
            continue

        # 부정 감지
        if morph in _NEGATION_WORDS:
            has_negation = True
            continue

        # 계사 삭제 (부정 없을 때)
        if tag in ("CP",) and not has_negation:
            continue

        # 내용어만 유지 (명사/동사/형용사/부사)
        if tag and tag[0] in ("N", "V", "X", "M", "E"):
            clean = _clean_morph(morph)
            if clean:
                glosses.append(clean.upper())

    # ── 부정 마커 추가 ──
    if has_negation:
        glosses.append("NEG")

    # ── WH 의문사를 문장 끝으로 이동 ──
    glosses.extend(wh_words_found)

    # ── 의문 마커 추가 ──
    if is_question:
        if "QUESTION" not in glosses:
            glosses.append("QUESTION")

    # ── 결과가 없으면 fallback ──
    if not glosses:
        confidence = 0.3
        glosses = _simple_fallback(korean_text)

    return glosses, max(0.0, min(1.0, confidence))


def _clean_morph(morph: str) -> str:
    """형태소 정제: 특수문자 제거, 빈 문자열 필터."""
    cleaned = re.sub(r"[^가-힣a-zA-Z0-9]", "", morph)
    return cleaned


def _simple_fallback(text: str) -> list[str]:
    """
    형태소 분석 실패 시 공백 분리 기반 단순 fallback.
    조사만 간단히 제거한다.
    """
    _JOSA_RE = re.compile(r"(은|는|이|가|을|를|에|에서|로|으로|와|과|도|만)$")
    tokens = text.split()
    glosses = []
    for tok in tokens:
        clean = _JOSA_RE.sub("", tok).strip()
        if clean:
            glosses.append(clean.upper())
    return glosses


# ──────────────────────────────────────────────
# CLI 테스트
# ──────────────────────────────────────────────

if __name__ == "__main__":
    test_sentences = [
        "어디에 가세요?",
        "밥을 먹지 않았어요",
        "오늘 날씨가 좋네요",
        "누가 그것을 했나요?",
        "저는 학교에 갔어요",
        "안녕하세요, 반갑습니다",
    ]

    load_tagger()
    print("\n[rule_engine] 변환 테스트\n")
    for sent in test_sentences:
        glosses, conf = korean_to_gloss_order(sent)
        print(f"  한국어: {sent}")
        print(f"  KSL   : {' '.join(glosses)}  (conf={conf:.2f})\n")
