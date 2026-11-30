"""Rerank candidates using an explicitly selected, local DistilBERT model."""

import os
from pathlib import Path
from typing import Optional


class BertReranker:
    def __init__(self, model_name: Optional[str] = None):
        self.enabled = False
        model_name = model_name or os.environ.get("SPELLING_BERT_MODEL")
        if not model_name:
            self.status = (
                "unavailable (set SPELLING_BERT_MODEL to a local model directory)"
            )
            return
        path = Path(model_name).expanduser()
        if not path.is_dir():
            self.status = f"unavailable (no local model directory at {path})"
            return
        try:
            import torch
            from transformers import AutoModelForMaskedLM, AutoTokenizer

            self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
            self.model = AutoModelForMaskedLM.from_pretrained(
                path, local_files_only=True
            )
            self.model.eval()
            self.torch = torch
            self.enabled = True
            self.status = f"enabled ({path})"
        except Exception as error:
            self.status = f"unavailable ({path}: {error})"

    def score_sentence(self, sentence: str) -> float:
        if not self.enabled:
            return 0.0
        encoded = self.tokenizer(
            sentence, truncation=True, max_length=512, return_tensors="pt"
        )
        with self.torch.inference_mode():
            output = self.model(**encoded, labels=encoded["input_ids"])
        return -float(output.loss.item())

    def rank_at(
        self, text: str, start: int, end: int, candidates: list[str]
    ) -> list[str]:
        if not self.enabled:
            return candidates
        # Keep the candidate within the model's finite context.
        before, after = text[max(0, start - 80) : start], text[end : end + 80]
        try:
            return sorted(
                candidates,
                key=lambda term: self.score_sentence(before + term + after),
                reverse=True,
            )
        except Exception as error:
            self.enabled = False
            self.status = f"unavailable (BERT inference failed: {error})"
            return candidates

    def rank_candidates(self, context_sentence, target_word, candidates):
        """Retain the original asterisk placeholder calling convention."""
        target = "*" if "*" in context_sentence else target_word
        start = context_sentence.find(target)
        if start == -1 or not target:
            return candidates
        return self.rank_at(
            context_sentence, start, start + len(target), list(candidates)
        )
