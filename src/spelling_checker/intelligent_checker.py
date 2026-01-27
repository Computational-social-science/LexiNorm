import os
import re
import sys

from symspellpy import SymSpell, Verbosity

# Local config helper
try:
    from src.spelling_checker.config import get_data_path
except Exception:
    from .config import get_data_path

# Import our new modules (with graceful fallback)
try:
    from src.spelling_checker.bert_reranker import BertReranker
    from src.spelling_checker.ner_protector import NERProtector
    from src.spelling_checker.phonetic_generator import PhoneticGenerator
except ImportError:
    # Handle running as script from different dir
    sys.path.append(os.path.join(os.path.dirname(__file__), "..", ".."))
    try:
        from src.spelling_checker.bert_reranker import BertReranker
        from src.spelling_checker.ner_protector import NERProtector
        from src.spelling_checker.phonetic_generator import PhoneticGenerator
    except Exception:
        # Minimal fallbacks when imports fail
        class NERProtector:  # type: ignore[no-redef]
            def __init__(self):
                self.enabled = False

            def find_entities(self, text):
                return []

        class PhoneticGenerator:  # type: ignore[no-redef]
            def __init__(self, vocab_csv_path=None):
                self.enabled = False

            def get_candidates(self, word):
                return []

        class BertReranker:  # type: ignore[no-redef]
            def __init__(self):
                self.enabled = False

            def rank_candidates(self, ctx, token, cands):
                return cands


class IntelligentChecker:
    def __init__(self):
        print("Initializing Intelligent Checker...")

        self.sym_spell = SymSpell(max_dictionary_edit_distance=2, prefix_length=7)
        self.ner = NERProtector()

        # Data paths via config
        csv_path = get_data_path("oewn_vocab_with_freq.csv")
        self.phonetic = PhoneticGenerator(csv_path)

        self.reranker = BertReranker()

        self._load_symspell_dicts()
        print("Initialization Complete.")

    def _load_symspell_dicts(self):
        unigram_path = get_data_path("improved_symspell_dict.txt")
        bigram_path = get_data_path("improved_bigram_dict.txt")

        if os.path.exists(unigram_path):
            if not self.sym_spell.load_dictionary(
                unigram_path, term_index=0, count_index=1, separator="|"
            ):
                print("Error: Unigram dictionary failed to load (format error)")
            else:
                print(f"Loaded unigram dictionary from {unigram_path}")
        else:
            print(
                f"Unigram dictionary not found at {unigram_path}. "
                "IntelligentChecker may be limited."
            )

        if os.path.exists(bigram_path):
            if not self.sym_spell.load_bigram_dictionary(
                bigram_path, term_index=0, count_index=1, separator="|"
            ):
                print("Error: Bigram dictionary failed to load (format error).")
            else:
                print(f"Loaded bigram dictionary from {bigram_path}")
        else:
            print(
                f"Bigram dictionary not found at {bigram_path}. "
                "Continuing without bigrams."
            )

    def correct_text(self, text):
        print(f"\nProcessing: '{text}'")

        entities = (
            self.ner.find_entities(text) if getattr(self.ner, "enabled", False) else []
        )
        protected_texts = set([e[3] for e in entities])
        if entities:
            print(f"  [NER] Protected entities: {list(protected_texts)}")

        tokens = re.findall(r"[\w']+|[.,!?;]", text)
        corrected_tokens = []

        for i, token in enumerate(tokens):
            if not token[0].isalnum():
                corrected_tokens.append(token)
                continue

            if token in protected_texts:
                corrected_tokens.append(token)
                continue

            candidates = set()
            sym_suggestions = self.sym_spell.lookup(
                token, Verbosity.TOP, max_edit_distance=2, include_unknown=True
            )
            sym_suggestions = sym_suggestions[:5]

            for s in sym_suggestions:
                candidates.add(s.term)

            phon_suggestions = []
            if getattr(self.phonetic, "enabled", False):
                phon_suggestions = self.phonetic.get_candidates(token)
                candidates.update(phon_suggestions)

            candidates.add(token)

            candidates = [c for c in candidates if abs(len(c) - len(token)) <= 3]
            candidates = list(set(candidates))

            if len(candidates) > 1 and getattr(self.reranker, "enabled", False):
                left_ctx = " ".join(corrected_tokens)
                right_ctx = " ".join(tokens[i + 1 :])
                context_sent = f"{left_ctx} * {right_ctx}".strip()

                ranked = self.reranker.rank_candidates(context_sent, "*", candidates)
                best_word = ranked[0]

                if token[0].isupper():
                    best_word = best_word.capitalize()

                corrected_tokens.append(best_word)

                if best_word.lower() != token.lower():
                    print(
                        f"  [Correction] '{token}' -> '{best_word}' "
                        f"(Top 3: {ranked[:3]})"
                    )
            else:
                best_word = token
                if sym_suggestions:
                    top_s = sym_suggestions[0]
                    if top_s.distance < 2 and top_s.count > 0:
                        best_word = top_s.term

                if token[0].isupper():
                    best_word = best_word.capitalize()
                corrected_tokens.append(best_word)

        result = " ".join(corrected_tokens)
        result = re.sub(r"\s+([.,!?;])", r"\1", result)
        print(f"  Result: {result}")
        return result


if __name__ == "__main__":
    checker = IntelligentChecker()

    test_sentences = [
        "Biden met with Trump in the United Stats.",
        "The statue of liberty.",
        "The state of liberty.",
        "I have a Phtisie.",
    ]

    for sent in test_sentences:
        checker.correct_text(sent)
