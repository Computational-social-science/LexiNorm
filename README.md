Spelling Checker
================

This project implements a hybrid spelling correction system built around SymSpell, with optional modules for NER protection (spaCy), phonetic candidate generation (Metaphone), and contextual reranking (DistilBERT).

Quickstart
----------

1. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

2. Download spaCy model (for intelligent mode):

   ```bash
   python -m spacy download en_core_web_sm
   ```

Development tools
-----------------

**Python Version Requirements:**
- Basic mode: Python 3.10+
- Intelligent mode (spaCy/transformers): Python 3.10-3.12 (spaCy not yet compatible with 3.14)
- Recommended: Use Docker or devcontainer for full functionality

Install development tools (formatter, linters, type checker):

```bash
pip install -r requirements-dev.txt
pre-commit install
```

3. Run basic demo:

   ```bash
   python -u src/spelling_checker/main.py --mode basic
   ```

4. Run intelligent demo (interactive):

   ```bash
   python -u src/spelling_checker/main.py --mode intelligent
   ```

Configuration
-------------

- Data directory: by default `src/data/`. Override by setting `SPELLING_DATA_DIR` environment variable.

Files expected in data directory (for full functionality):

- `improved_symspell_dict.txt` (unigram, `term|count`)
- `improved_bigram_dict.txt` (bigram, `term|count`)
- `whitelist.txt`
- `oewn_vocab_with_freq.csv`

Ralphy Integration
------------------

An optional adapter `tools/ralphy_adapter.py` is provided to integrate an external automation agent named Ralphy. To enable, set environment variable `RALPHY_ENABLED=1` and ensure a `ralphy` CLI is available in PATH or configure `RALPHY_CMD`.

Testing & Development
---------------------

- `src/spelling_checker/sample_data.py` can generate minimal sample data for quick tests.
- `build_dictionary.py` and `improve_dictionary.py` support CLI arguments and write to the configured data directory.

Contributing
------------

I can help add unit tests, CI configuration, and further automation for dictionary building. Contact me with tasks to prioritize.
