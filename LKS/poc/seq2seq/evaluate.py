"""
seq2seq 모델 성능 검증

지표:
  gloss→Korean: BLEU, ROUGE-L
  Korean→gloss: Gloss-F1, Vocab Coverage Rate
  공통:         추론 속도(ms/sample)

실행:
    python -m seq2seq.evaluate
    python -m seq2seq.evaluate --compare_ollama   # ollama 대비 비교
"""
import json
import time
from pathlib import Path
from typing import List, Tuple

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


# ── 지표 함수 ────────────────────────────────────────────────────────────────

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
    """토큰 레벨 Precision / Recall / F1"""
    p_total = r_total = f_total = 0
    for pred, ref in zip(preds, refs):
        pred_toks = set(pred.strip().split())
        ref_toks  = set(ref.strip().split())
        if not pred_toks and not ref_toks:
            p_total += 1; r_total += 1; f_total += 1
            continue
        tp = len(pred_toks & ref_toks)
        p  = tp / len(pred_toks) if pred_toks else 0
        r  = tp / len(ref_toks)  if ref_toks  else 0
        f  = 2 * p * r / (p + r) if (p + r) > 0 else 0
        p_total += p; r_total += r; f_total += f
    n = len(preds)
    return round(p_total/n*100, 2), round(r_total/n*100, 2), round(f_total/n*100, 2)


def vocab_coverage(preds: List[str], word_db_glosses: set) -> float:
    """예측 글로스 토큰 중 word_db에 있는 비율"""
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
    """ms/sample 측정"""
    sample = inputs[:n]
    t0 = time.perf_counter()
    for inp in sample:
        predictor_fn(inp)
    elapsed = (time.perf_counter() - t0) / len(sample) * 1000
    return round(elapsed, 1)


# ── 메인 평가 ────────────────────────────────────────────────────────────────

def evaluate(compare_ollama: bool = False):
    from seq2seq.infer import GlossTranslator

    print("[evaluate] 모델 로드 중...")
    translator = GlossTranslator()

    g2k_pairs, k2g_pairs = _load_val_pairs()
    word_db_glosses = _load_word_db_glosses()

    print(f"[evaluate] 검증셋: g2k={len(g2k_pairs)}  k2g={len(k2g_pairs)}")

    # ── gloss → Korean 평가 ──────────────────────────────────────────────────
    print("\n[1] gloss → Korean")
    g2k_inputs  = [p[0] for p in g2k_pairs]
    g2k_refs    = [p[1] for p in g2k_pairs]
    g2k_preds   = [translator.gloss_to_korean(g) for g in g2k_inputs]

    b  = bleu_score(g2k_preds, g2k_refs)
    rl = rouge_l(g2k_preds, g2k_refs)
    print(f"  BLEU:    {b}")
    print(f"  ROUGE-L: {rl}")

    ms = speed_test(translator.gloss_to_korean, g2k_inputs)
    print(f"  속도:    {ms} ms/sample")

    # 샘플 출력
    print("\n  [샘플 5개]")
    for gloss, ref, pred in list(zip(g2k_inputs, g2k_refs, g2k_preds))[:5]:
        print(f"    글로스: {gloss}")
        print(f"    정답:   {ref}")
        print(f"    예측:   {pred}")
        print()

    # ── Korean → gloss 평가 ──────────────────────────────────────────────────
    print("\n[2] Korean → gloss")
    k2g_inputs = [p[0] for p in k2g_pairs]
    k2g_refs   = [p[1] for p in k2g_pairs]
    k2g_preds  = [translator.korean_to_gloss_str(k) for k in k2g_inputs]

    prec, rec, f1 = gloss_f1(k2g_preds, k2g_refs)
    cov = vocab_coverage(k2g_preds, word_db_glosses)
    print(f"  Gloss Precision: {prec}%")
    print(f"  Gloss Recall:    {rec}%")
    print(f"  Gloss F1:        {f1}%")
    print(f"  Vocab Coverage:  {cov}%  (word_db 기준)")

    ms2 = speed_test(translator.korean_to_gloss_str, k2g_inputs)
    print(f"  속도:            {ms2} ms/sample")

    print("\n  [샘플 5개]")
    for korean, ref, pred in list(zip(k2g_inputs, k2g_refs, k2g_preds))[:5]:
        print(f"    한국어: {korean}")
        print(f"    정답:   {ref}")
        print(f"    예측:   {pred}")
        print()

    # ── ollama 비교 ──────────────────────────────────────────────────────────
    if compare_ollama:
        print("\n[3] ollama 비교 (gloss→Korean)")
        from sign_to_speech.gloss_to_korean import gloss_to_korean as ollama_g2k
        ollama_preds = [ollama_g2k(g) for g in g2k_inputs[:50]]
        b_ollama = bleu_score(ollama_preds, g2k_refs[:50])
        ms_ollama = speed_test(ollama_g2k, g2k_inputs[:50], n=20)
        print(f"  ollama BLEU:  {b_ollama}  ({ms_ollama} ms/sample)")
        print(f"  T5     BLEU:  {b}          ({ms} ms/sample)")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--compare_ollama", action="store_true")
    args = parser.parse_args()
    evaluate(compare_ollama=args.compare_ollama)
