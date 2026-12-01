# LexiNorm

LexiNorm is a local tool for conservative English spelling correction built on this repository's SymSpell checker. Its opt-in join rule repaired two merges in an independent comparison. Word splitting remains the blocker for full migration. [Independent evaluation](validation/LEXINORM-JOIN-RESULTS.md)

Read the [LexiNorm Research Plan](LexiNorm-Research-Plan.md) for the question, evidence, scope, and next milestone.

For existing installations and repository history, see the [SpellingChecker migration guide](MIGRATION.md).

## Install and run

Python 3.10 or newer is required.

```bash
python -m pip install .
lexinorm 'Goverment'
lexinorm --mode intelligent 'Goverment'
```

The core installation uses SymSpell's bundled English frequency dictionary and the package whitelist. It works without separately downloaded project dictionaries. Intelligent mode activates optional features only when their dependencies and local resources are available.

For custom dictionaries, `--data-dir PATH` takes precedence, followed by `LEXINORM_DATA_DIR`, then the legacy `SPELLING_DATA_DIR`. If none is set, the bundled dictionary is used. A custom data directory requires `improved_symspell_dict.txt` in `term|count` format. `improved_bigram_dict.txt` and `whitelist.txt` are optional. The command reports an error if the required custom unigram is missing. Correction preserves existing token boundaries and whitespace.

The historical `spelling-checker` command and module remain available for compatibility.

```bash
spelling-checker 'Goverment'
python -m spelling_checker 'Goverment'
```

Use `lexinorm --experimental-join --data-dir PATH 'text'` to try the opt-in English join rule in basic mode. It requires a custom unigram and a usable custom bigram dictionary.

Optional features can be installed separately.

```bash
python -m pip install '.[phonetic]'
python -m pip install '.[ner]'
python -m pip install '.[context]'
```

Install spaCy model data locally and set `SPACY_MODEL` to the installed model name or directory. Set `SPELLING_BERT_MODEL` to a local masked-language-model directory to enable contextual reranking. Add `oewn_vocab_with_freq.csv` to the custom data directory to let Metaphone supply additional reranker candidates. Models are not downloaded automatically.

## Existing scripts

The prior source-tree CLI continues to work:

```bash
python src/spelling_checker/main.py --mode intelligent 'Goverment'
```

The dictionary builders remain available as direct scripts. Point `LEXINORM_DATA_DIR` or `SPELLING_DATA_DIR` to the directory containing the inputs, or pass explicit paths:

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

Run `pre-commit install` from the active development environment to enable local Git checks. The core Docker image installs only runtime dependencies. Mount custom dictionaries at `/data` and set `SPELLING_DATA_DIR=/data` when running it.

## Local research site

Build the static site from the repository root with:

```bash
python scripts/build_site.py
```

Open `dist/lexinorm-site/index.html` for the research homepage or `dist/lexinorm-site/dashboard.html` for the recorded acceptance gates. Both pages work offline. Run `python scripts/build_site.py --check` to verify that the generated pages match their sources.
