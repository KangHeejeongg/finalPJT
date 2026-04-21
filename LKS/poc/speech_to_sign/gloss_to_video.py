"""
글로스 시퀀스 → 수어 영상

word_db.json에서 글로스별 클립을 찾아 이어붙여 최종 영상 생성.
미등록 글로스는 finger-spelling(지문자) 또는 스킵 처리.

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


def load_word_db() -> dict:
    if not WORD_DB_PATH.exists():
        print(f"[gloss_to_video] word_db.json 없음. 먼저 실행:")
        print(f"  python -m data_utils.word_db_builder")
        return {}
    with open(WORD_DB_PATH, encoding="utf-8") as f:
        return json.load(f)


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
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",          # 재인코딩 없이 스트림 복사 → 인코딩 시간 제거
        str(output),
    ]
    result = subprocess.run(cmd, capture_output=True)
    list_file.unlink(missing_ok=True)
    return result.returncode == 0


def glosses_to_video(
    glosses: List[str],
    output: Optional[Path] = None,
    word_db: Optional[dict] = None,
) -> Optional[Path]:
    """
    글로스 리스트 → 수어 영상 파일.

    Args:
        glosses: ["버스", "곳", "내리다", "맞다"]
        output:  출력 경로 (None이면 임시파일)
        word_db: {gloss: clip_path} (None이면 word_db.json 로드)

    Returns:
        생성된 영상 파일 경로 (실패 시 None)
    """
    if word_db is None:
        word_db = load_word_db()

    if not word_db:
        return None

    if output is None:
        output = Path(tempfile.mktemp(suffix=".mp4"))

    clip_paths = []
    missing    = []

    for gloss in glosses:
        if gloss in word_db:
            p = Path(word_db[gloss])
            if p.exists():
                clip_paths.append(p)
            else:
                missing.append(gloss)
        else:
            missing.append(gloss)

    if missing:
        print(f"[gloss_to_video] 미등록 글로스 스킵: {missing}")

    if not clip_paths:
        print("[gloss_to_video] 사용 가능한 클립 없음")
        return None

    output.parent.mkdir(parents=True, exist_ok=True)
    ok = concat_clips(clip_paths, output)

    if ok:
        print(f"[gloss_to_video] 생성 완료: {output} ({len(clip_paths)}/{len(glosses)} 클립)")
        return output
    else:
        print("[gloss_to_video] ffmpeg concat 실패")
        return None


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--glosses", required=True, help="공백 구분 글로스 시퀀스")
    parser.add_argument("--output",  type=Path, default=Path("output_sign.mp4"))
    args = parser.parse_args()

    result = glosses_to_video(
        glosses=args.glosses.split(),
        output=args.output,
    )
    print(f"Output: {result}")
