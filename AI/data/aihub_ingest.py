"""
AI Hub 한국수어 데이터셋 → PostgreSQL 배치 적재기.

AI Hub에서 다운로드한 키포인트 JSON과 형태소 라벨 JSON을 읽어
PostgreSQL 테이블(sign_clips, keypoint_sequences, sign_glosses,
morpheme_labels)에 적재한다.

사용법:
    python -m data.aihub_ingest --root data/raw --batch-size 500

선결 조건:
    1. pipeline_a/asset_db/schema.sql 로 테이블 생성 완료
    2. 환경 변수 DATABASE_URL 설정
"""

from __future__ import annotations

import argparse
import asyncio
import json
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from shared.keypoint_schema import parse_aihub_json, frame_to_dict


# ──────────────────────────────────────────────
# 클립 매니페스트 (키포인트 JSON + 형태소 JSON 쌍)
# ──────────────────────────────────────────────

@dataclass
class ClipManifest:
    """디렉토리 스캔으로 발견된 클립 1개의 경로 정보."""
    clip_id: str
    keypoint_path: Path
    morpheme_path: Optional[Path]   # 없을 수도 있음
    source: str                     # 'aihub_word' | 'aihub_sentence'


def scan_dataset_dir(root: Path) -> list[ClipManifest]:
    """
    AI Hub 데이터 루트 디렉토리를 재귀 탐색하여 ClipManifest 목록을 반환.

    예상 디렉토리 구조:
      root/
        keypoint_json/
          NIA_SL_WORD0001_REAL0001_F.json
          ...
        morpheme_json/
          NIA_SL_WORD0001_REAL0001_F.json
          ...
    """
    kp_dir = root / "keypoint_json"
    mo_dir = root / "morpheme_json"

    if not kp_dir.exists():
        raise FileNotFoundError(f"키포인트 디렉토리 없음: {kp_dir}")

    manifests: list[ClipManifest] = []

    for kp_path in sorted(kp_dir.glob("**/*.json")):
        clip_id = kp_path.stem

        # 파일명으로 단어/문장 구분 (AI Hub 네이밍 컨벤션 기반)
        source = "aihub_sentence" if "SENT" in clip_id.upper() else "aihub_word"

        # 대응하는 형태소 라벨 경로 탐색
        mo_path = mo_dir / kp_path.relative_to(kp_dir) if mo_dir.exists() else None
        if mo_path and not mo_path.exists():
            mo_path = None

        manifests.append(ClipManifest(
            clip_id=clip_id,
            keypoint_path=kp_path,
            morpheme_path=mo_path,
            source=source,
        ))

    print(f"  [ingest] 클립 {len(manifests)}개 발견 (단어/문장 혼합)")
    return manifests


# ──────────────────────────────────────────────
# 단일 클립 적재
# ──────────────────────────────────────────────

async def ingest_clip(pool, clip: ClipManifest) -> bool:
    """
    클립 1개를 PostgreSQL에 삽입.
    이미 존재하는 clip_id는 스킵 (ON CONFLICT DO NOTHING).

    Returns
    -------
    bool
        True: 새로 삽입됨, False: 이미 존재하여 스킵.
    """
    # 키포인트 JSON 파싱
    try:
        seq = parse_aihub_json(clip.keypoint_path, clip_id=clip.clip_id)
    except Exception as e:
        print(f"  [ingest] 파싱 실패 {clip.clip_id}: {e}")
        return False

    frames_json = json.dumps([frame_to_dict(f) for f in seq.frames])

    async with pool.acquire() as conn:
        # sign_clips 삽입
        inserted = await conn.fetchval(
            """
            INSERT INTO sign_clips
                (clip_id, gloss_label, source, duration_ms, frame_count, signer_id)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (clip_id) DO NOTHING
            RETURNING clip_id
            """,
            clip.clip_id,
            seq.gloss,
            clip.source,
            seq.duration_ms,
            seq.frame_count,
            seq.signer_id or None,
        )

        if inserted is None:
            return False  # 이미 존재

        # keypoint_sequences 삽입
        await conn.execute(
            """
            INSERT INTO keypoint_sequences (clip_id, frames, frame_count)
            VALUES ($1, $2::jsonb, $3)
            """,
            clip.clip_id,
            frames_json,
            seq.frame_count,
        )

        # sign_glosses 업서트 (클립 수 카운터 증가)
        await conn.execute(
            """
            INSERT INTO sign_glosses (gloss, clip_count, canonical_clip_id)
            VALUES ($1, 1, $2)
            ON CONFLICT (gloss) DO UPDATE
              SET clip_count        = sign_glosses.clip_count + 1,
                  canonical_clip_id = COALESCE(sign_glosses.canonical_clip_id, EXCLUDED.canonical_clip_id)
            """,
            seq.gloss,
            clip.clip_id,
        )

        # 형태소 라벨 적재 (있을 경우)
        if clip.morpheme_path:
            await _ingest_morpheme(conn, clip.clip_id, clip.morpheme_path)

    return True


async def _ingest_morpheme(conn, clip_id: str, morpheme_path: Path) -> None:
    """AI Hub 형태소/비수지 라벨 JSON을 morpheme_labels 테이블에 삽입."""
    try:
        with open(morpheme_path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print(f"  [ingest] 형태소 파싱 실패 {morpheme_path.name}: {e}")
        return

    # AI Hub 형태소 라벨 구조 (추정):
    # {"morphemes": [{"start_ms": 0, "end_ms": 500, "text": "안녕하세요",
    #                 "attrs": {"question_type": null, "negation": false}}]}
    morphemes = data.get("morphemes", [])
    if not morphemes:
        return

    rows = [
        (
            clip_id,
            int(m.get("start_ms", 0)),
            int(m.get("end_ms", 0)),
            str(m.get("text", "")),
            json.dumps(m.get("attrs", {})),
        )
        for m in morphemes
    ]

    await conn.executemany(
        """
        INSERT INTO morpheme_labels (clip_id, start_ms, end_ms, morpheme, grammar_attr)
        VALUES ($1, $2, $3, $4, $5::jsonb)
        """,
        rows,
    )


# ──────────────────────────────────────────────
# 배치 적재 메인
# ──────────────────────────────────────────────

async def run_batch_ingest(root: Path, batch_size: int = 500) -> None:
    """
    AI Hub 데이터 전체를 배치 단위로 PostgreSQL에 적재한다.

    Parameters
    ----------
    root : Path
        AI Hub 원본 데이터 루트 (keypoint_json/, morpheme_json/ 포함).
    batch_size : int
        한 번에 처리할 클립 수. 메모리와 DB 부하 균형 조정.
    """
    from shared.db import get_pg_pool

    print("\n[aihub_ingest] 배치 적재 시작")
    print(f"  데이터 루트: {root}")

    manifests = scan_dataset_dir(root)
    pool = await get_pg_pool()

    total = len(manifests)
    inserted = 0
    skipped = 0
    errors = 0

    try:
        from tqdm import tqdm
        progress = tqdm(manifests, desc="적재 중", unit="clip")
    except ImportError:
        progress = manifests

    for i, clip in enumerate(progress):
        try:
            ok = await ingest_clip(pool, clip)
            if ok:
                inserted += 1
            else:
                skipped += 1
        except Exception:
            errors += 1
            if errors <= 5:  # 최초 5개 오류만 출력
                traceback.print_exc()

        # 진행 상황 출력 (tqdm 없을 때)
        if (i + 1) % batch_size == 0:
            print(
                f"  [ingest] {i+1}/{total} | "
                f"삽입={inserted}, 스킵={skipped}, 오류={errors}"
            )

    print(
        f"\n[aihub_ingest] 완료: 총={total}, "
        f"삽입={inserted}, 스킵={skipped}, 오류={errors}"
    )


# ──────────────────────────────────────────────
# CLI 진입점
# ──────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI Hub 수어 데이터 PostgreSQL 적재")
    parser.add_argument("--root", type=Path, default=Path("data/raw"),
                        help="AI Hub 원본 데이터 루트 디렉토리")
    parser.add_argument("--batch-size", type=int, default=500,
                        help="배치 크기 (기본값: 500)")
    args = parser.parse_args()

    asyncio.run(run_batch_ingest(root=args.root, batch_size=args.batch_size))
