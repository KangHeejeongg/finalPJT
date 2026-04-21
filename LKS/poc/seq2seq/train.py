"""
pko-t5-small fine-tuning (글로스 ↔ 한국어 양방향)

모델: paust/pko-t5-small (60M params, 한국어 특화 T5)
방식: Seq2SeqTrainer (HuggingFace)
데이터: GKSL3k + GKSL13k (양방향, task prefix)

실행:
    python -m seq2seq.train
    python -m seq2seq.train --epochs 20 --batch_size 32
"""
import json
from pathlib import Path
from typing import List, Dict

import torch
from torch.utils.data import Dataset as TorchDataset
from transformers import (
    AutoTokenizer,
    T5ForConditionalGeneration,
    Seq2SeqTrainer,
    Seq2SeqTrainingArguments,
    DataCollatorForSeq2Seq,
    EarlyStoppingCallback,
)
import evaluate as hf_evaluate

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import SEQ2SEQ_DATA_PATH, SEQ2SEQ_MODEL_DIR

MODEL_NAME   = "paust/pko-t5-small"
MAX_IN_LEN   = 128
MAX_OUT_LEN  = 128


class GKSLDataset(TorchDataset):
    def __init__(self, pairs: List[Dict], tokenizer, max_in: int, max_out: int):
        self.pairs     = pairs
        self.tokenizer = tokenizer
        self.max_in    = max_in
        self.max_out   = max_out

    def __len__(self):
        return len(self.pairs)

    def __getitem__(self, idx):
        item   = self.pairs[idx]
        model_inputs = self.tokenizer(
            item["input"],
            max_length=self.max_in,
            truncation=True,
            padding=False,
        )
        labels = self.tokenizer(
            text_target=item["target"],
            max_length=self.max_out,
            truncation=True,
            padding=False,
        )
        model_inputs["labels"] = labels["input_ids"]
        return model_inputs


def compute_metrics_fn(tokenizer, bleu_metric):
    def compute_metrics(eval_pred):
        preds, labels = eval_pred
        if isinstance(preds, tuple):
            preds = preds[0]

        preds  = torch.tensor(preds).clamp(min=0)
        labels = [[l for l in label if l != -100] for label in labels]

        decoded_preds  = tokenizer.batch_decode(preds,  skip_special_tokens=True)
        decoded_labels = tokenizer.batch_decode(labels, skip_special_tokens=True)

        # 공백 정리
        decoded_preds  = [p.strip() for p in decoded_preds]
        decoded_labels = [l.strip() for l in decoded_labels]

        result = bleu_metric.compute(
            predictions=decoded_preds,
            references=[[l] for l in decoded_labels],
        )
        return {"bleu": round(result["score"], 2)}

    return compute_metrics


def train(
    epochs:     int = 15,
    batch_size: int = 16,
    lr:         float = 5e-5,
    warmup_steps: int = 200,
):
    # ── 데이터 로드 ──────────────────────────────────────────────────────────
    if not SEQ2SEQ_DATA_PATH.exists():
        print("[train] 학습 데이터 없음 → data_builder 실행")
        from seq2seq.data_builder import build
        train_pairs, val_pairs = build()
    else:
        with open(SEQ2SEQ_DATA_PATH, encoding="utf-8") as f:
            data = json.load(f)
        train_pairs = data["train"]
        val_pairs   = data["val"]

    print(f"[train] train={len(train_pairs)}  val={len(val_pairs)}")

    # ── 모델 / 토크나이저 ─────────────────────────────────────────────────────
    print(f"[train] 모델 로드: {MODEL_NAME}")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model     = T5ForConditionalGeneration.from_pretrained(MODEL_NAME)

    # ── Dataset ───────────────────────────────────────────────────────────────
    train_ds = GKSLDataset(train_pairs, tokenizer, MAX_IN_LEN, MAX_OUT_LEN)
    val_ds   = GKSLDataset(val_pairs,   tokenizer, MAX_IN_LEN, MAX_OUT_LEN)

    collator = DataCollatorForSeq2Seq(
        tokenizer, model=model, padding=True, label_pad_token_id=-100
    )

    # ── BLEU metric ───────────────────────────────────────────────────────────
    bleu_metric = hf_evaluate.load("sacrebleu")

    # ── TrainingArguments ─────────────────────────────────────────────────────
    SEQ2SEQ_MODEL_DIR.mkdir(parents=True, exist_ok=True)
    args = Seq2SeqTrainingArguments(
        output_dir=str(SEQ2SEQ_MODEL_DIR),
        num_train_epochs=epochs,
        per_device_train_batch_size=batch_size,
        per_device_eval_batch_size=batch_size,
        learning_rate=lr,
        warmup_steps=warmup_steps,
        weight_decay=0.01,
        predict_with_generate=True,
        generation_max_length=MAX_OUT_LEN,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="bleu",
        greater_is_better=True,
        save_total_limit=2,
        fp16=torch.cuda.is_available(),
        logging_steps=50,
        report_to="none",
    )

    trainer = Seq2SeqTrainer(
        model=model,
        args=args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        tokenizer=tokenizer,
        data_collator=collator,
        compute_metrics=compute_metrics_fn(tokenizer, bleu_metric),
        callbacks=[EarlyStoppingCallback(early_stopping_patience=3)],
    )

    print("[train] 학습 시작...")
    trainer.train()

    # best model 저장
    best_dir = SEQ2SEQ_MODEL_DIR / "best"
    trainer.save_model(str(best_dir))
    tokenizer.save_pretrained(str(best_dir))
    print(f"[train] 저장 완료: {best_dir}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs",     type=int,   default=15)
    parser.add_argument("--batch_size", type=int,   default=128)
    parser.add_argument("--lr",         type=float, default=5e-5)
    args = parser.parse_args()
    train(epochs=args.epochs, batch_size=args.batch_size, lr=args.lr)
