"""
글로스 시퀀스 → 수어 영상

word_db.json에서 글로스별 클립을 찾아 이어붙여 최종 영상 생성.
미등록 글로스는 지문자(finger-spelling) / 지숫자(finger-number) 폴백.

폴백 우선순위:
  1. word_db 직접 검색
  2. jamo_db 직접 검색 (단일 자모·숫자인 경우)
  3. 한글 자모 분해 → 지문자 클립 시퀀스
  4. 클립 없으면 해당 글로스 스킵

실행:
    python -m speech_to_sign.gloss_to_video --glosses "버스 곳 내리다 맞다" --output out.mp4
"""
import json
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import WORD_DB_PATH, WORD_CLIPS_DIR
from data_utils.hangul_utils import text_to_jamo_seq, is_hangul_syllable

JAMO_DB_PATH = WORD_DB_PATH.parent / "jamo_db.json"


# ── DB 로드 ────────────────────────────────────────────────────────────────────

def load_word_db() -> dict:
    if not WORD_DB_PATH.exists():
        print(f"[gloss_to_video] word_db.json 없음. 먼저 실행:")
        print(f"  python -m data_utils.word_db_builder")
        return {}
    with open(WORD_DB_PATH, encoding="utf-8") as f:
        return json.load(f)


def load_jamo_db() -> dict:
    """지문자/지숫자 DB. 파일 없으면 빈 dict (graceful)."""
    if not JAMO_DB_PATH.exists():
        return {}
    with open(JAMO_DB_PATH, encoding="utf-8") as f:
        return json.load(f)


# ── ffmpeg ────────────────────────────────────────────────────────────────────

def concat_clips(clip_paths: List[Path], output: Path) -> bool:
    """ffmpeg concat demuxer로 클립 이어붙이기 (-c copy: 재인코딩 없음)"""
    if not clip_paths:
        return False

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    ) as f:
        for p in clip_paths:
            f.write(f"file '{p.absolute()}'\n")
        list_file = Path(f.name)

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        str(output),
    ]
    result = subprocess.run(cmd, capture_output=True)
    list_file.unlink(missing_ok=True)
    return result.returncode == 0


# ── 지문자 폴백 ───────────────────────────────────────────────────────────────

def _resolve_gloss_clips(
    gloss: str,
    word_db: dict,
    jamo_db: dict,
) -> tuple[list[Path], str]:
    """
    글로스 1개 → 클립 경로 리스트 + 처리 방식 문자열.

    Returns:
        (clips, method)
        method: 'word' | 'jamo_direct' | 'fingerspell' | 'skip'
    """
    # ── 1. word_db 직접 히트
    if gloss in word_db:
        p = Path(word_db[gloss])
        if p.exists():
            return [p], "word"

    # ── 2. jamo_db 직접 히트 (단일 자모·한자리 숫자·'영'/'일' 등)
    if gloss in jamo_db:
        p = Path(jamo_db[gloss])
        if p.exists():
            return [p], "jamo_direct"

    # ── 3. 지문자 폴백: 자모 분해
    if jamo_db:  # jamo_db가 비어있으면 시도 안 함
        jamo_seq = text_to_jamo_seq(gloss)
        clips = []
        for jamo in jamo_seq:
            if jamo in jamo_db:
                p = Path(jamo_db[jamo])
                if p.exists():
                    clips.append(p)
                    continue
            # 자모 하나라도 없으면 불완전 fingerspelling을 만들지 않는다.
            clips = []
            break
        if clips and len(clips) == len(jamo_seq):
            return clips, "fingerspell"

    # ── 4. 클립 없음 → 스킵
    return [], "skip"


# ── 메인 함수 ─────────────────────────────────────────────────────────────────

def glosses_to_video(
    glosses: List[str],
    output: Optional[Path] = None,
    word_db: Optional[dict] = None,
    jamo_db: Optional[dict] = None,
    allow_fingerspell: bool = True,
) -> Optional[Path]:
    """
    글로스 리스트 → 수어 영상 파일.

    Args:
        glosses:          ["버스", "곳", "내리다", "맞다"]
        output:           출력 경로 (None이면 임시파일)
        word_db:          {gloss: clip_path} (None이면 word_db.json 로드)
        jamo_db:          {jamo: clip_path}  (None이면 jamo_db.json 로드)
        allow_fingerspell: False면 지문자 폴백 비활성화

    Returns:
        생성된 영상 파일 경로 (실패 시 None)
    """
    if word_db is None:
        word_db = load_word_db()
    if jamo_db is None:
        jamo_db = load_jamo_db() if allow_fingerspell else {}

    if not word_db:
        return None

    if output is None:
        output = Path(tempfile.mktemp(suffix=".mp4"))

    clip_paths: List[Path] = []
    log: dict = {"word": [], "jamo_direct": [], "fingerspell": [], "skip": []}

    for gloss in glosses:
        clips, method = _resolve_gloss_clips(gloss, word_db, jamo_db)
        clip_paths.extend(clips)
        log[method].append(gloss)

    # 처리 결과 로그
    if log["word"]:
        print(f"[gloss_to_video] word_db 히트: {log['word']}")
    if log["jamo_direct"]:
        print(f"[gloss_to_video] jamo 직접: {log['jamo_direct']}")
    if log["fingerspell"]:
        print(f"[gloss_to_video] 지문자 폴백: {log['fingerspell']}")
    if log["skip"]:
        print(f"[gloss_to_video] 스킵 (클립 없음): {log['skip']}")

    if not clip_paths:
        print("[gloss_to_video] 사용 가능한 클립 없음")
        return None

    output.parent.mkdir(parents=True, exist_ok=True)
    ok = concat_clips(clip_paths, output)

    if ok:
        total   = sum(len(v) for v in log.values())
        covered = len(log["word"]) + len(log["jamo_direct"]) + len(log["fingerspell"])
        print(
            f"[gloss_to_video] 생성 완료: {output} "
            f"({covered}/{total} 글로스, {len(clip_paths)} 클립)"
        )
        return output
    else:
        print("[gloss_to_video] ffmpeg concat 실패")
        return None


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--glosses", required=True, help="공백 구분 글로스 시퀀스")
    parser.add_argument("--output",  type=Path, default=Path("output_sign.mp4"))
    parser.add_argument("--no_fingerspell", action="store_true",
                        help="지문자 폴백 비활성화")
    args = parser.parse_args()

    result = glosses_to_video(
        glosses=args.glosses.split(),
        output=args.output,
        allow_fingerspell=not args.no_fingerspell,
    )
    print(f"Output: {result}")
