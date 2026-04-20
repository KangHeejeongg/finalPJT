"""
Speech-to-Sign용 단어 영상 DB 구축

word video zip(F각도만) + word morpheme zip
→ 글로스별 영상 클립 추출 → WORD_CLIPS_DIR/{gloss}.mp4
→ WORD_DB_PATH (word_db.json): {"버스": "word_clips/버스.mp4", ...}

실행:
    python -m data_utils.word_db_builder
"""
import json
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import WORD_VIDEO_ZIP, WORD_MORPHEME_ZIP, WORD_CLIPS_DIR, WORD_DB_PATH


def _ffmpeg_trim(src: Path, dst: Path, start: float, end: float) -> bool:
    """ffmpeg로 start~end 구간만 잘라내기"""
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start),
        "-to", str(end),
        "-i", str(src),
        "-c:v", "libx264", "-crf", "23",
        "-an",  # 오디오 제거
        str(dst),
    ]
    result = subprocess.run(cmd, capture_output=True)
    return result.returncode == 0


def build(overwrite: bool = False, max_words: int = None) -> dict:
    """
    word_db.json 빌드.

    Returns:
        {gloss: clip_path_str} 딕셔너리
    """
    WORD_CLIPS_DIR.mkdir(parents=True, exist_ok=True)

    # word morpheme → {video_name: gloss, start, end}
    print("Loading word morpheme index...")
    morph_index = {}  # video_name(without angle suffix 기준) → {angle: (gloss, start, end)}
    with zipfile.ZipFile(WORD_MORPHEME_ZIP) as zf:
        morpheme_files = [n for n in zf.namelist() if n.endswith("_morpheme.json")]
        for mf in morpheme_files:
            data = json.loads(zf.read(mf))
            fname = data["metaData"]["name"].replace(".mp4", "")  # NIA_SL_WORD0001_REAL17_F
            if not data["data"]:
                continue
            item = data["data"][0]
            gloss = item["attributes"][0]["name"]
            morph_index[fname] = {
                "gloss": gloss,
                "start": item["start"],
                "end":   item["end"],
            }

    print(f"  morpheme entries: {len(morph_index)}")

    # word video zip에서 F각도만 추출
    db = {}
    if WORD_DB_PATH.exists() and not overwrite:
        with open(WORD_DB_PATH, encoding="utf-8") as f:
            db = json.load(f)
        print(f"Loaded existing db ({len(db)} words). Use overwrite=True to rebuild.")
        return db

    print("Extracting F-angle word clips...")
    processed = 0
    skipped = 0

    with zipfile.ZipFile(WORD_VIDEO_ZIP) as zf:
        mp4s = [n for n in zf.namelist() if n.endswith("_F.mp4")]  # F각도만
        if max_words:
            mp4s = mp4s[:max_words]

        for mp4_path in mp4s:
            # mp4_path: 'WORD/17/NIA_SL_WORD0001_REAL17_F.mp4'
            video_name = Path(mp4_path).stem  # 'NIA_SL_WORD0001_REAL17_F'

            if video_name not in morph_index:
                skipped += 1
                continue

            info  = morph_index[video_name]
            gloss = info["gloss"]
            dst   = WORD_CLIPS_DIR / f"{gloss}.mp4"

            if dst.exists() and not overwrite:
                db[gloss] = str(dst)
                processed += 1
                continue

            # zip에서 임시파일로 추출 후 ffmpeg trim
            with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
                tmp.write(zf.read(mp4_path))
                tmp_path = Path(tmp.name)

            ok = _ffmpeg_trim(tmp_path, dst, info["start"], info["end"])
            tmp_path.unlink(missing_ok=True)

            if ok:
                db[gloss] = str(dst)
                processed += 1
                if processed % 100 == 0:
                    print(f"  {processed}/{len(mp4s)} processed...")
            else:
                skipped += 1

    with open(WORD_DB_PATH, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)

    print(f"Done. {processed} clips saved, {skipped} skipped.")
    print(f"DB saved: {WORD_DB_PATH}")
    return db


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--max_words", type=int, default=None, help="테스트용 제한")
    args = parser.parse_args()
    build(overwrite=args.overwrite, max_words=args.max_words)
