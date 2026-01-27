import logging
import os

from symspellpy import SymSpell, Verbosity

logger = logging.getLogger(__name__)

# Config helper: try package import then relative
try:
    from src.spelling_checker.config import get_data_path
except Exception:
    from .config import get_data_path


def load_whitelist(path):
    whitelist = set()
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                word = line.strip()
                if word:
                    whitelist.add(word)
    return whitelist


def check_spelling():
    # Initialize SymSpell
    sym_spell = SymSpell(max_dictionary_edit_distance=2, prefix_length=7)

    # Data files (use configurable data dir)
    unigram_path = get_data_path("improved_symspell_dict.txt")
    bigram_path = get_data_path("improved_bigram_dict.txt")
    whitelist_path = get_data_path("whitelist.txt")

    # 1. Load Unigram Dictionary
    if not os.path.exists(unigram_path):
        logger.error(
            "Unigram dictionary not found at %s. "
            "Please generate or place the file there.",
            unigram_path,
        )
        return

    if not sym_spell.load_dictionary(
        unigram_path, term_index=0, count_index=1, separator="|"
    ):
        print("Unigram dictionary failed to load (format error). Check file format.")
        return
    else:
        logger.info("Unigram dictionary loaded from %s", unigram_path)

    # 2. Load Bigram Dictionary (optional)
    if os.path.exists(bigram_path):
        if not sym_spell.load_bigram_dictionary(
            bigram_path, term_index=0, count_index=1, separator="|"
        ):
            print("Bigram dictionary failed to load (format error).")
        else:
            logger.info("Bigram dictionary loaded from %s", bigram_path)
    else:
        logger.info(
            "Bigram dictionary not found at %s. Continuing without bigrams.",
            bigram_path,
        )

    # 3. Load Whitelist & Add to SymSpell
    whitelist = load_whitelist(whitelist_path)
    logger.info(
        "Loaded %d words from whitelist (from %s).", len(whitelist), whitelist_path
    )

    # We give them a very high count to ensure they are preserved
    WHITELIST_COUNT = 100_000_000_000

    for word in whitelist:
        try:
            sym_spell.create_dictionary_entry(word, WHITELIST_COUNT)
        except Exception:
            # Some words may be malformed for symspell; skip
            pass

    logger.info("Whitelist words added to runtime dictionary.")

    logger.info("--- Testing Spelling Correction ---")

    test_inputs = [
        "Goverment",
        "offical",
        "The",
        "the",
        "thw",
        "United Stats",
        "High Scool",
        "in for",
        "Biden met with Trump",
        "Gaza situation",
        "using iPhone",
    ]

    for input_term in test_inputs:
        logger.info("Input: '%s'", input_term)

        compound_suggestions = sym_spell.lookup_compound(
            input_term, max_edit_distance=2, transfer_casing=True
        )

        best_compound = compound_suggestions[0] if compound_suggestions else None

        phrase_suggestions = sym_spell.lookup(
            input_term, Verbosity.TOP, max_edit_distance=2
        )
        best_phrase = phrase_suggestions[0] if phrase_suggestions else None

        final_suggestion = best_compound
        source = "Compound"

        if best_phrase:
            compound_count = best_compound.count if best_compound else 0
            if best_phrase.count > compound_count:
                final_suggestion = best_phrase
                source = "Lookup"

        if final_suggestion:
            logger.info(
                "  [%s] %s (dist=%s, count=%s)",
                source,
                final_suggestion.term,
                final_suggestion.distance,
                final_suggestion.count,
            )
        else:
            logger.info("  [No Suggestion]")

        logger.info("%s", "-" * 30)


if __name__ == "__main__":
    check_spelling()
