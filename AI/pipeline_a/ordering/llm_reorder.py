"""
LLM 기반 한국어 → KSL 글로스 어순 변환.

규칙 엔진의 confidence가 낮을 때 활성화된다.
Claude Haiku(claude-haiku-4-5) 우선, GPT-3.5-turbo fallback.
"""

from __future__ import annotations

import re
import traceback

# ──────────────────────────────────────────────
# Few-shot 예시 (KSL 어순 규칙 기반)
# ──────────────────────────────────────────────

_FEW_SHOT_EXAMPLES = """
예시:
한국어: 어디에 가세요?
KSL: 가다 어디 QUESTION

한국어: 밥을 먹지 않았어요
KSL: 밥 먹다 NEG

한국어: 오늘 학교에 갑니다
KSL: 오늘 학교 가다

한국어: 그 사람은 누구입니까?
KSL: 그 사람 누구 QUESTION

한국어: 저는 물을 마시지 못했어요
KSL: 나 물 마시다 NEG

한국어: 언제 집에 왔어요?
KSL: 집 오다 언제 QUESTION

한국어: 아버지가 밥을 드십니다
KSL: 아버지 밥 먹다

한국어: 왜 그렇게 했어요?
KSL: 그렇게 하다 왜 QUESTION
"""

_SYSTEM_PROMPT = """당신은 한국어를 한국수어(KSL) 글로스 어순으로 변환하는 전문가입니다.

변환 규칙:
1. 조사 제거 (은/는/이/가/을/를/에/에서/로/으로/와/과 등)
2. WH 의문사(누구/어디/언제/왜/어떻게/뭐/얼마)는 문장 끝으로
3. 의문형 어미 → 끝에 QUESTION 추가
4. 부정(안/못/아니)은 삭제하고 동사 뒤에 NEG 추가
5. 시제 어미(었/았/겠) 생략
6. 계사(이다/아니다) 삭제 (부정 아닐 때)
7. 기본 어순(한국어 SOV)은 유지

출력: 공백으로 구분된 글로스 목록만 출력. 설명 없음."""


def build_prompt(korean_text: str) -> str:
    """LLM에 전달할 프롬프트를 구성한다."""
    return f"{_FEW_SHOT_EXAMPLES}\n한국어: {korean_text}\nKSL:"


def extract_gloss_list(llm_response: str) -> list[str]:
    """
    LLM 응답 문자열에서 글로스 목록을 추출한다.
    불필요한 설명 텍스트나 괄호를 제거한다.
    """
    # 첫 번째 줄만 사용 (LLM이 부연 설명을 붙이는 경우 대비)
    first_line = llm_response.strip().split("\n")[0]

    # 괄호/특수문자 제거
    cleaned = re.sub(r"[^\w가-힣\s]", " ", first_line)

    tokens = [t.strip().upper() for t in cleaned.split() if t.strip()]
    return tokens


# ──────────────────────────────────────────────
# LLM 호출
# ──────────────────────────────────────────────

async def call_llm(korean_text: str) -> list[str]:
    """
    LLM API를 호출하여 KSL 글로스 어순을 반환한다.

    탐색 순서:
      1. Anthropic Claude Haiku (빠름, 저비용)
      2. OpenAI GPT-3.5-turbo fallback
      3. 실패 시 빈 리스트

    Parameters
    ----------
    korean_text : str
        변환할 한국어 문장.
    """
    prompt = build_prompt(korean_text)
    response_text = ""

    # ── 1순위: Claude Haiku ──
    try:
        import anthropic
        import os

        client = anthropic.AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        message = await client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=128,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        response_text = message.content[0].text
        print(f"  [llm] Claude Haiku 응답: '{response_text[:50]}'")

    except Exception as e:
        print(f"  [llm] Claude Haiku 실패 ({e}), GPT-3.5 fallback 시도")

        # ── 2순위: OpenAI GPT-3.5-turbo ──
        try:
            from openai import AsyncOpenAI
            import os

            client = AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
            resp = await client.chat.completions.create(
                model="gpt-3.5-turbo",
                max_tokens=128,
                messages=[
                    {"role": "system",  "content": _SYSTEM_PROMPT},
                    {"role": "user",    "content": prompt},
                ],
                temperature=0.0,
            )
            response_text = resp.choices[0].message.content or ""
            print(f"  [llm] GPT-3.5 응답: '{response_text[:50]}'")

        except Exception as e2:
            print(f"  [llm] GPT-3.5 실패 ({e2})")
            traceback.print_exc()
            return []

    return extract_gloss_list(response_text)
