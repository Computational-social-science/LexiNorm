"""Optional local NER, phonetics and contextual reranking."""

import os
from collections.abc import Mapping
from typing import Optional

from symspellpy import Verbosity

from .bert_reranker import BertReranker
from .checker import ENGLISH_WORD, SpellingChecker
from .config import DataDir
from .ner_protector import NERProtector
from .phonetic_generator import PhoneticGenerator


class IntelligentChecker(SpellingChecker):
    """Extend the core engine when configured local resources are available."""

    def __init__(self, data_dir: Optional[DataDir] = None):
        super().__init__(data_dir)
        vocab = self.data_dir / "oewn_vocab_with_freq.csv" if self.data_dir else None
        self.ner = NERProtector()
        self.phonetic = PhoneticGenerator(vocab)
        self.reranker = BertReranker(os.environ.get("SPELLING_BERT_MODEL"))

    @property
    def feature_status(self) -> Mapping[str, str]:
        phonetics = self.phonetic.status
        if self.phonetic.enabled and not self.reranker.enabled:
            phonetics = "ready (requires BERT for reranking)"
        return {
            "NER": self.ner.status,
            "Phonetics": phonetics,
            "BERT": self.reranker.status,
        }

    def correct_text(self, text: str) -> str:
        protected = [(start, end) for start, end, _, _ in self.ner.find_entities(text)]
        choose = self._rank if self.reranker.enabled else None
        return self._correct(text, protected, choose)

    def _rank(self, text: str, start: int, end: int, word: str, fallback: str) -> str:
        suggestions = sorted(
            self.sym_spell.lookup(word, Verbosity.ALL, max_edit_distance=2),
            key=lambda item: (item.distance, -item.count, item.term),
        )
        candidates = [fallback, word, *(item.term for item in suggestions[:5])]
        candidates.extend(term.lower() for term in self.phonetic.get_candidates(word))
        candidates = list(
            dict.fromkeys(
                term
                for term in candidates
                if ENGLISH_WORD.fullmatch(term) and abs(len(term) - len(word)) <= 3
            )
        )
        if len(candidates) < 2:
            return fallback
        return self.reranker.rank_at(text, start, end, candidates)[0]
