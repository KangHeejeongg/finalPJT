from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
import re

LKS_DIR = Path(__file__).resolve().parents[1]
if str(LKS_DIR) not in sys.path:
    sys.path.insert(0, str(LKS_DIR))

from core.config import GLOSS_PROJECTION_MAP_PATH
from poc.seq2seq.data_builder import collect_raw_records, load_word_db_vocab, normalize_gloss_string, project_gloss_to_runtime

_HANGUL_RE = re.compile(r"[가-힣]")
_INVALID_TOKEN_RE = re.compile(r"[0-9A-Za-z\[\]\{\}<>/%+\-_=*]")


def _is_meaningful_gloss_token(token: str) -> bool:
    return bool(_HANGUL_RE.search(token)) and not _INVALID_TOKEN_RE.search(token)


def build_projection_map(
    *,
    min_count: int = 5,
    min_ratio: float = 0.75,
    limit_malmoongchi_files: int | None = None,
) -> dict[str, str]:
    word_db_vocab = load_word_db_vocab()
    raw_records = collect_raw_records(limit_malmoongchi_files=limit_malmoongchi_files)

    token_totals: Counter[str] = Counter()
    cooccurrence: dict[str, Counter[str]] = defaultdict(Counter)

    for record in raw_records:
        full_tokens = normalize_gloss_string(record.gloss).split()
        runtime_tokens = project_gloss_to_runtime(full_tokens, word_db_vocab)
        if not runtime_tokens:
            continue

        runtime_unique = set(runtime_tokens)
        for token in set(full_tokens):
            if token in word_db_vocab:
                continue
            if not _is_meaningful_gloss_token(token):
                continue
            token_totals[token] += 1
            for runtime_token in runtime_unique:
                if not _is_meaningful_gloss_token(runtime_token):
                    continue
                cooccurrence[token][runtime_token] += 1

    projection_map: dict[str, str] = {}
    for token, candidates in cooccurrence.items():
        candidate, count = candidates.most_common(1)[0]
        ratio = count / token_totals[token]
        if count >= min_count and ratio >= min_ratio:
            projection_map[token] = candidate

    return dict(sorted(projection_map.items()))


def write_projection_map(output_path: Path, projection_map: dict[str, str]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump(projection_map, handle, ensure_ascii=False, indent=2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build an offline full-gloss -> runtime-gloss projection map.")
    parser.add_argument("--output", type=Path, default=GLOSS_PROJECTION_MAP_PATH)
    parser.add_argument("--min-count", type=int, default=5)
    parser.add_argument("--min-ratio", type=float, default=0.75)
    parser.add_argument("--limit-malmoongchi-files", type=int, default=None)
    args = parser.parse_args()

    projection_map = build_projection_map(
        min_count=args.min_count,
        min_ratio=args.min_ratio,
        limit_malmoongchi_files=args.limit_malmoongchi_files,
    )
    write_projection_map(args.output, projection_map)
    print(f"[gloss_projection] entries={len(projection_map)} output={args.output}")


if __name__ == "__main__":
    main()
