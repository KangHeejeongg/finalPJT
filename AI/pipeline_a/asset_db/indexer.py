"""
수어 에셋 DB 인덱서.

aihub_ingest.py 가 원본 데이터를 적재한 후,
이 모듈은 sign_glosses 테이블의 카테고리 분류와
canonical_clip_id 갱신을 담당한다.

사용법:
    python -m pipeline_a.asset_db.indexer --rebuild-glosses
"""

from __future__ import annotations

import argparse
import asyncio

# 의미 카테고리 → 글로스 접두어 매핑 (AI Hub 글로스 레이블 기반 추정)
# 실제 AI Hub 데이터 수령 후 글로스 패턴에 맞게 조정 필요
CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "인사":   ["안녕", "반갑", "감사", "고마워", "미안", "실례"],
    "숫자":   ["일", "이", "삼", "사", "오", "육", "칠", "팔", "구", "십", "백", "천"],
    "가족":   ["아버지", "어머니", "부모", "형", "언니", "오빠", "동생", "할머니", "할아버지"],
    "시간":   ["오늘", "내일", "어제", "지금", "아침", "점심", "저녁", "년", "월", "일", "시간"],
    "장소":   ["집", "학교", "병원", "은행", "식당", "화장실", "역", "공항"],
    "감정":   ["기쁘다", "슬프다", "화", "무섭다", "즐겁다", "피곤하다", "아프다"],
    "음식":   ["밥", "물", "커피", "빵", "과일", "채소", "고기", "생선"],
    "이동":   ["가다", "오다", "타다", "걷다", "달리다", "버스", "지하철", "자동차"],
    "의문":   ["누구", "어디", "언제", "왜", "어떻게", "얼마", "무엇"],
}


def _guess_category(gloss: str) -> str | None:
    """글로스 레이블에서 의미 카테고리를 추정한다."""
    for category, keywords in CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw in gloss:
                return category
    return None


async def rebuild_glosses(pool) -> None:
    """
    sign_clips 테이블로부터 sign_glosses 카테고리와
    canonical_clip_id를 재구성한다.

    신규 클립 추가 후 또는 카테고리 매핑 수정 후에 실행.
    """
    print("  [indexer] sign_glosses 재구성 시작...")

    async with pool.acquire() as conn:
        # 글로스별 첫 번째 클립을 canonical로 설정
        rows = await conn.fetch(
            """
            SELECT gloss_label, COUNT(*) AS cnt,
                   MIN(clip_id) AS first_clip
            FROM sign_clips
            GROUP BY gloss_label
            """
        )

    updated = 0
    async with pool.acquire() as conn:
        for row in rows:
            gloss     = row["gloss_label"]
            cnt       = row["cnt"]
            canonical = row["first_clip"]
            category  = _guess_category(gloss)

            await conn.execute(
                """
                INSERT INTO sign_glosses
                    (gloss, category, clip_count, canonical_clip_id)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (gloss) DO UPDATE
                  SET category          = EXCLUDED.category,
                      clip_count        = EXCLUDED.clip_count,
                      canonical_clip_id = EXCLUDED.canonical_clip_id,
                      updated_at        = now()
                """,
                gloss, category, cnt, canonical,
            )
            updated += 1

    print(f"  [indexer] sign_glosses 갱신 완료: {updated}개 글로스")


async def add_alias(pool, gloss: str, alias: str) -> None:
    """글로스에 방언/변형 표기를 추가한다."""
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE sign_glosses
            SET aliases = array_append(aliases, $2),
                updated_at = now()
            WHERE gloss = $1
              AND NOT ($2 = ANY(aliases))
            """,
            gloss, alias,
        )
    print(f"  [indexer] 별칭 추가: {gloss} → {alias}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="수어 에셋 DB 인덱서")
    parser.add_argument("--rebuild-glosses", action="store_true",
                        help="sign_glosses 테이블 재구성")
    args = parser.parse_args()

    async def main():
        from shared.db import get_pg_pool
        pool = await get_pg_pool()
        if args.rebuild_glosses:
            await rebuild_glosses(pool)

    asyncio.run(main())
