"""
seq2seq validation script.

Metrics:
  g2k: BLEU, ROUGE-L
  k2g: Gloss Precision / Recall / F1, Vocab Coverage

Examples:
    python -m seq2seq.evaluate
    python -m seq2seq.evaluate --compare_ollama
    python -m seq2seq.evaluate --export_dir C:/path/to/eval
"""
import csv
import json
import time
from pathlib import Path
from typing import Dict, List, Tuple

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import SEQ2SEQ_DATA_PATH, SEQ2SEQ_MODEL_DIR, WORD_DB_PATH


def _load_val_pairs():
    with open(SEQ2SEQ_DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)
    val = data["val"]
    g2k = [(p["input"].split(": ", 1)[1], p["target"]) for p in val if p["task"] == "g2k"]
    k2g = [(p["input"].split(": ", 1)[1], p["target"]) for p in val if p["task"] == "k2g"]
    return g2k, k2g


def _load_word_db_glosses() -> set:
    if not WORD_DB_PATH.exists():
        return set()
    with open(WORD_DB_PATH, encoding="utf-8") as f:
        return set(json.load(f).keys())


def bleu_score(preds: List[str], refs: List[str]) -> float:
    import evaluate as hf_evaluate

    metric = hf_evaluate.load("sacrebleu")
    result = metric.compute(predictions=preds, references=[[r] for r in refs])
    return round(result["score"], 2)


def rouge_l(preds: List[str], refs: List[str]) -> float:
    import evaluate as hf_evaluate

    metric = hf_evaluate.load("rouge")
    result = metric.compute(predictions=preds, references=refs, use_stemmer=False)
    return round(result["rougeL"] * 100, 2)


def gloss_f1(preds: List[str], refs: List[str]) -> Tuple[float, float, float]:
    p_total = r_total = f_total = 0.0
    for pred, ref in zip(preds, refs):
        pred_toks = set(pred.strip().split())
        ref_toks = set(ref.strip().split())
        if not pred_toks and not ref_toks:
            p_total += 1.0
            r_total += 1.0
            f_total += 1.0
            continue
        tp = len(pred_toks & ref_toks)
        precision = tp / len(pred_toks) if pred_toks else 0.0
        recall = tp / len(ref_toks) if ref_toks else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        p_total += precision
        r_total += recall
        f_total += f1
    n = max(len(preds), 1)
    return round(p_total / n * 100, 2), round(r_total / n * 100, 2), round(f_total / n * 100, 2)


def token_f1(pred: str, ref: str) -> float:
    pred_toks = set(pred.strip().split())
    ref_toks = set(ref.strip().split())
    if not pred_toks and not ref_toks:
        return 100.0
    tp = len(pred_toks & ref_toks)
    precision = tp / len(pred_toks) if pred_toks else 0.0
    recall = tp / len(ref_toks) if ref_toks else 0.0
    if precision + recall == 0:
        return 0.0
    return round(2 * precision * recall / (precision + recall) * 100, 4)


def vocab_coverage(preds: List[str], word_db_glosses: set) -> float:
    if not word_db_glosses:
        return -1.0
    total = covered = 0
    for pred in preds:
        for tok in pred.strip().split():
            total += 1
            if tok in word_db_glosses:
                covered += 1
    return round(covered / total * 100, 2) if total > 0 else 0.0


def speed_test(predictor_fn, inputs: List[str], n: int = 50) -> float:
    sample = inputs[:n]
    if not sample:
        return 0.0
    t0 = time.perf_counter()
    for inp in sample:
        predictor_fn(inp)
    elapsed = (time.perf_counter() - t0) / len(sample) * 1000
    return round(elapsed, 1)


def write_csv(rows: List[Dict[str, object]], csv_path: Path):
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "sample_id",
                "task",
                "input_text",
                "target_text",
                "pred_text",
                "exact_match",
                "token_f1",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
    print(f"[evaluate] csv saved: {csv_path}")


def build_rows(task: str, pairs: List[Tuple[str, str]], preds: List[str]) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    for idx, ((inp, ref), pred) in enumerate(zip(pairs, preds), 1):
        rows.append(
            {
                "sample_id": f"{task}_{idx:05d}",
                "task": task,
                "input_text": inp,
                "target_text": ref,
                "pred_text": pred,
                "exact_match": int(pred.strip() == ref.strip()),
                "token_f1": token_f1(pred, ref),
            }
        )
    return rows


def print_samples(task: str, rows: List[Dict[str, object]], limit: int = 5):
    print(f"\n  [samples: {task}]")
    for row in rows[:limit]:
        print(f"    id:    {row['sample_id']}")
        print(f"    input: {row['input_text']}")
        print(f"    gold:  {row['target_text']}")
        print(f"    pred:  {row['pred_text']}")
        print(f"    exact_match={row['exact_match']}  token_f1={row['token_f1']}")
        print()


def evaluate(compare_ollama: bool = False, export_dir: Path | None = None):
    from seq2seq.infer import GlossTranslator

    print("[evaluate] loading seq2seq model...")
    translator = GlossTranslator()

    g2k_pairs, k2g_pairs = _load_val_pairs()
    word_db_glosses = _load_word_db_glosses()
    export_dir = export_dir or (SEQ2SEQ_MODEL_DIR / "eval")

    print(f"[evaluate] validation pairs: g2k={len(g2k_pairs)}  k2g={len(k2g_pairs)}")

    print("\n[1] gloss -> korean")
    g2k_inputs = [p[0] for p in g2k_pairs]
    g2k_refs = [p[1] for p in g2k_pairs]
    g2k_preds = [translator.gloss_to_korean(g) for g in g2k_inputs]

    g2k_bleu = bleu_score(g2k_preds, g2k_refs)
    g2k_rouge = rouge_l(g2k_preds, g2k_refs)
    g2k_ms = speed_test(translator.gloss_to_korean, g2k_inputs)
    g2k_rows = build_rows("g2k", g2k_pairs, g2k_preds)
    write_csv(g2k_rows, export_dir / "val_g2k_predictions.csv")

    print(f"  BLEU:       {g2k_bleu}")
    print(f"  ROUGE-L:    {g2k_rouge}")
    print(f"  Speed:      {g2k_ms} ms/sample")
    print_samples("g2k", g2k_rows)

    print("\n[2] korean -> gloss")
    k2g_inputs = [p[0] for p in k2g_pairs]
    k2g_refs = [p[1] for p in k2g_pairs]
    k2g_preds = [translator.korean_to_gloss_str(k) for k in k2g_inputs]

    prec, rec, f1 = gloss_f1(k2g_preds, k2g_refs)
    cov = vocab_coverage(k2g_preds, word_db_glosses)
    k2g_ms = speed_test(translator.korean_to_gloss_str, k2g_inputs)
    k2g_rows = build_rows("k2g", k2g_pairs, k2g_preds)
    write_csv(k2g_rows, export_dir / "val_k2g_predictions.csv")

    print(f"  Gloss Precision: {prec}%")
    print(f"  Gloss Recall:    {rec}%")
    print(f"  Gloss F1:        {f1}%")
    print(f"  Vocab Coverage:  {cov}%")
    print(f"  Speed:           {k2g_ms} ms/sample")
    print_samples("k2g", k2g_rows)

    if compare_ollama:
        print("\n[3] ollama comparison (gloss -> korean)")
        from sign_to_speech.gloss_to_korean import gloss_to_korean as ollama_g2k

        ollama_preds = [ollama_g2k(g) for g in g2k_inputs[:50]]
        bleu_ollama = bleu_score(ollama_preds, g2k_refs[:50])
        ms_ollama = speed_test(ollama_g2k, g2k_inputs[:50], n=20)
        print(f"  ollama BLEU:  {bleu_ollama}  ({ms_ollama} ms/sample)")
        print(f"  T5 BLEU:      {g2k_bleu}  ({g2k_ms} ms/sample)")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--compare_ollama", action="store_true")
    parser.add_argument("--export_dir", type=Path, default=None)
    args = parser.parse_args()
    evaluate(compare_ollama=args.compare_ollama, export_dir=args.export_dir)
