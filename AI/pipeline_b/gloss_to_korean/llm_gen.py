"""
LLM 기반 글로스 → 한국어 문장 생성.

수어 인식 결과(글로스 목록 + 감정 태그)를 자연스러운 한국어 문장으로 변환한다.

감정 태그 목록:
  QUESTION — 의문형 문장
  NEG      — 부정형
  EMPHASIS — 강조
  (없음)   — 평서문

통과 기준: BLEU-4 > 0.35, 감정태그 F1 > 0.80
"""

from __future__ import annotations

import os
import traceback

_SYSTEM_PROMPT = """당신은 한국수어(KSL) 글로스 시퀀스를 자연스러운 한국어 문장으로 변환하는 전문가입니다.

글로스는 수어 단어들을 수어 어순으로 나열한 것입니다.
특수 마커:
  QUESTION — 의문형 문장으로 변환하세요
  NEG      — 부정형 문장으로 변환하세요
  EMPHASIS — 강조 표현을 사용하세요

규칙:
- 자연스러운 한국어 구어체로 변환
- 수어 마커(QUESTION/NEG/EMPHASIS)는 출력에 포함하지 않음
- 짧고 명확하게 작성

출력: 한국어 문장만 출력. 설명 없음."""

_FEW_SHOT = """
예시:
글로스: 가다 어디 QUESTION
한국어: 어디 가세요?

글로스: 밥 먹다 NEG
한국어: 밥을 먹지 않았어요

글로스: 오늘 학교 가다
한국어: 오늘 학교에 가요

글로스: 안녕하세요
한국어: 안녕하세요

글로스: 이름 무엇 QUESTION
한국어: 이름이 뭐예요?

글로스: 나 물 마시다 NEG
한국어: 저는 물을 못 마셔요
"""


async def generate_korean(
    glosses: list[str],
    emotion_tags: list[str] | None = None,
) -> dict:
    """
    글로스 목록을 한국어 문장으로 변환한다.

    Parameters
    ----------
    glosses : list[str]
        수어 인식 결과 글로스 목록.
    emotion_tags : list[str] | None
        비수지 표정에서 감지된 감정 태그 목록.
        예: ["QUESTION"]

    Returns
    -------
    dict
        {"korean_text": str, "provider": str, "latency_ms": float}
    """
    import time
    t0 = time.perf_counter()

    # 감정 태그를 글로스에 통합
    full_glosses = glosses[:]
    if emotion_tags:
        for tag in emotion_tags:
            if tag not in full_glosses:
                full_glosses.append(tag)

    gloss_str = " ".join(full_glosses)
    prompt    = f"{_FEW_SHOT}\n글로스: {gloss_str}\n한국어:"
    result    = ""
    provider  = ""

    # ── 1순위: Claude Haiku ──
    try:
        import anthropic
        client = anthropic.AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        msg = await client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=128,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        result   = msg.content[0].text.strip()
        provider = "claude-haiku"

    except Exception as e:
        print(f"  [llm_gen] Claude Haiku 실패 ({e})")

        # ── 2순위: GPT-3.5-turbo ──
        try:
            from openai import AsyncOpenAI
            client = AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
            resp = await client.chat.completions.create(
                model="gpt-3.5-turbo",
                max_tokens=128,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user",   "content": prompt},
                ],
                temperature=0.3,
            )
            result   = (resp.choices[0].message.content or "").strip()
            provider = "gpt-3.5-turbo"

        except Exception as e2:
            print(f"  [llm_gen] GPT-3.5 실패 ({e2})")
            traceback.print_exc()
            # 글로스를 그대로 이어 붙여서 최소한의 출력 제공
            result   = " ".join(g for g in glosses if g not in {"QUESTION","NEG","EMPHASIS"})
            provider = "fallback"

    latency_ms = (time.perf_counter() - t0) * 1000
    return {
        "korean_text": result,
        "provider":    provider,
        "latency_ms":  round(latency_ms, 1),
    }
