# Spelling Checker

Local English spelling correction built around SymSpell. The core install is small. Phonetic matching, spaCy named entity recognition and transformer reranking are optional.

## Install and run

Python 3.10 or newer is required.

```bash
python -m pip install .
spelling-checker 'Goverment'
spelling-checker --mode intelligent 'Goverment'
```

The default run uses SymSpell's bundled English frequency dictionary and the package's small whitelist. It works without downloaded project data. Intelligent mode uses the same correction engine and enables optional features only when their dependencies and local resources are available.

To use project dictionaries, set `SPELLING_DATA_DIR` or pass `--data-dir PATH`. A custom data directory must contain `improved_symspell_dict.txt` with `term|count` entries. `improved_bigram_dict.txt` and `whitelist.txt` are optional. The CLI reports a clear error when the required unigram file is absent. Corrections operate within existing word boundaries and preserve whitespace.

Optional features can be installed separately.

```bash
python -m pip install '.[phonetic]'
python -m pip install '.[ner]'
python -m pip install '.[context]'
```

Install spaCy model data locally, then set `SPACY_MODEL` to its installed model name or directory. Set `SPELLING_BERT_MODEL` to a local masked-language model directory to enable contextual reranking. Add `oewn_vocab_with_freq.csv` to your custom data directory to let Metaphone supply additional candidates to the reranker.

## Existing scripts

The prior source-tree CLI entry point continues to work:

```bash
python src/spelling_checker/main.py 'Goverment'
python src/spelling_checker/main.py --mode intelligent 'Goverment'
```

The dictionary builders remain available as direct scripts. Point `SPELLING_DATA_DIR` to a directory containing the input files or pass their explicit options:

```bash
python src/spelling_checker/build_dictionary.py --csv oewn_vocab_with_freq.csv --out my_symspell_dict.txt
python src/spelling_checker/improve_dictionary.py --csv oewn_vocab_with_freq.csv --existing symspell_freq_dict.txt --out-unigram improved_symspell_dict.txt --out-bigram improved_bigram_dict.txt
```

## Development

```bash
python -m pip install -e '.[dev]'
python -m pytest
python -m black --check src tests
python -m isort --check-only src tests
python -m flake8 src tests
```

Run `pre-commit install` from the active development environment to enable the local Git checks.

The Docker image installs only the core package. Mount a custom dictionary directory at `/data` and set `SPELLING_DATA_DIR=/data` to use it.
