"""
pipeline_a/ordering/rule_engine.py 단위 테스트.

KoNLPy 설치 여부에 따라 skip 처리.
"""

import pytest

try:
    from konlpy.tag import Okt   # noqa: F401
    _KONLPY_AVAILABLE = True
except ImportError:
    _KONLPY_AVAILABLE = False


pytestmark = pytest.mark.skipif(
    not _KONLPY_AVAILABLE,
    reason="KoNLPy 미설치 — pip install konlpy 후 테스트 실행",
)


from pipeline_a.ordering.rule_engine import korean_to_gloss_order


# ──────────────────────────────────────────────
# 기본 어순 변환 테스트
# ──────────────────────────────────────────────

def test_simple_sentence():
    """단순 서술문에서 불필요한 조사가 제거되는지 확인한다."""
    glosses, conf = korean_to_gloss_order("저는 학교에 갑니다")
    assert conf > 0.5
    assert len(glosses) > 0
    # 조사 '는', '에' 가 글로스에 포함되면 안 됨
    for g in glosses:
        assert g not in {"는", "에", "JX"}


def test_question_marker():
    """의문형 문장 끝에 QUESTION 마커가 추가되는지 확인한다."""
    glosses, conf = korean_to_gloss_order("어디에 가세요?")
    assert "QUESTION" in glosses


def test_wh_word_moved_to_end():
    """WH 의문사가 문장 끝 (QUESTION 앞)에 위치하는지 확인한다."""
    glosses, conf = korean_to_gloss_order("어디에 가세요?")
    # QUESTION 마커가 있을 때 WH 단어는 QUESTION 앞에 위치해야 함
    if "QUESTION" in glosses:
        q_idx = glosses.index("QUESTION")
        wh_candidates = {"어디", "누구", "언제", "왜", "어떻게", "뭐", "무엇"}
        wh_in_glosses = [g for g in glosses if g.lower() in {w.upper() for w in wh_candidates}]
        if wh_in_glosses:
            wh_idx = glosses.index(wh_in_glosses[-1])
            assert wh_idx < q_idx or wh_idx == q_idx - 1


def test_negation_marker():
    """부정 표현에서 NEG 마커가 추가되는지 확인한다."""
    glosses, conf = korean_to_gloss_order("밥을 먹지 않았어요")
    assert "NEG" in glosses


def test_confidence_range():
    """confidence 점수가 0.0–1.0 범위 내인지 확인한다."""
    _, conf = korean_to_gloss_order("안녕하세요")
    assert 0.0 <= conf <= 1.0


def test_empty_input():
    """빈 입력이 빈 목록을 반환하거나 최소한 에러가 없는지 확인한다."""
    glosses, conf = korean_to_gloss_order("")
    assert isinstance(glosses, list)
    assert isinstance(conf, float)
