# LexiNorm

LexiNorm is a local tool for conservative English spelling correction built on SymSpell. Its opt-in boundary rules improved exact correction in the frozen migration benchmark. Two additional edits to reference-corrected windows keep the migration gate open. [Independent evaluation](validation/LEXINORM-BOUNDARY-RESULTS.md)

A software-document experiment prevented one of two known false splits and retained all seven previously exact repairs. On 446 OCR test lines from documents absent in development, disabling ordinary spelling preserved 116 more exact lines than the combined checker. Boundary edits alone repaired three lines and damaged four compared with leaving the input unchanged. [Software terminology](validation/LEXINORM-SOFTWARE-CONTEXT-RESULTS.md) · [Four-arm OCR study](validation/LEXINORM-SPACING-FACTORIAL-RESULTS.md)

On the exposed ACL development set, even a selector given the reference could repair only 3 of 203 inexact lines with the existing proposals. All three were already repaired. At least one necessary edit was absent on every other inexact line. [Candidate ceiling and replay](validation/LEXINORM-CANDIDATE-CEILING-RESULTS.md)

A developer used the recorded failure to test character-level spacing candidates. Under the same pooled budget the new model gained three exact lines and lost three against unchanged, so the incumbent was retained. Its unrestricted decoder subsequently repaired 60 historical OCR gaps and damaged 550. This is one memory-assisted development decision. The causal benefit of giving the developer memory remains unmeasured. [Candidate results](validation/LEXINORM-RANKED-GAPS-RESULTS.md) · [Replay the memory handoff](validation/LEXINORM-SIM-FEASIBILITY.md#what-has-actually-run)

On 500 exposed ACL development lines, requiring two anomalies on the same line lost two of three complete repairs. Reranking the same candidates with usage evidence from 990 RFCs repaired six one-edit lines at a budget of 136 OCR edits. At 43 clean-input edits it altered 38 lines against 37 for both controls, so the registered preservation gate failed. [Same-line comparison](validation/LEXINORM-LINE-EVIDENCE-RESULTS.md) · [RFC selection and paired outcomes](validation/LEXINORM-RFC-GAP-RESULTS.md)

All 72 planned windows for the prospective technical-prose study have source and notice records. The current packet includes 24 matched pairs and 24 natural extra-space candidates, with zero adjudications. The research plan specifies the candidate-generation and selection questions, the four DECISION v3 gaps and a separate machine-assisted silver reference. [Problem setup](validation/LEXINORM-PROBLEM-SETUP.md) · [Version 5 intake](validation/LEXINORM-INTAKE-V5.md) · [Research plan](LexiNorm-Research-Plan.md)

In a census of 99 fixed Standard Ebooks editions, 96 had a qualifying publisher passage. The frozen RFC policy altered one original, fully repaired 6/96 planted missing spaces and 28/96 planted extra spaces. The observed alteration refutes the 0.2% passage-fidelity target for that frame. [Edition census and matched controls](validation/LEXINORM-CLEAN-CENSUS-RESULTS.md)

To try the CRSI/SIM paper agent with the question below, give a file-reading LLM access to the [agent folder](research/agents/yu-2026-sim-paper/) and ask it to start at [SKILL.md](research/agents/yu-2026-sim-paper/SKILL.md).

> When does an edit enter memory if it fails to fix the predicted case? Cite the update rule and a worked example. Then use Table 3 to identify one run where transferring memory lowered the score.

The [paper text](research/agents/yu-2026-sim-paper/references/paper.md) includes appendices A–F. The [LexiNorm pilot design](validation/LEXINORM-SIM-FEASIBILITY.md) records which findings might transfer to spelling correction and how to test them on separate development data.

For existing installations and repository history, see the [SpellingChecker migration guide](MIGRATION.md).

```bash
git clone https://github.com/Computational-social-science/LexiNorm.git
cd LexiNorm
```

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

Use `--experimental-split` in basic mode to try unique exact two-part splits with a custom unigram. It can be combined with `--experimental-join`. Both options preserve protected spans and abstain when their proposals overlap.

With `--experimental-split`, `--split-policy compound-guard` vetoes a proposed split if the bundled English dictionary contains the whole word. `--split-policy positive-phrase` requires a positive exact count for the proposed pair in the custom phrase data. The default `unique` retains the original opt-in behavior. [Closed-compound results](validation/LEXINORM-COMPOUND-RESULTS.md)

The experimental `context-guard` compares the closed and open spellings next to the same neighboring words. Build its index from a UTF-8 JSONL file with a unique `id` and a `text` string on each line. The index records document frequencies and the corpus fingerprint. The guard keeps the baseline decision when the surrounding words provide insufficient evidence. [Policy and development comparison](validation/LEXINORM-CONTEXT-DEVELOPMENT.md)

```bash
python scripts/build_boundary_context.py --corpus corpus.jsonl --output context.sqlite3
lexinorm --experimental-split --split-policy context-guard --context-index context.sqlite3 --data-dir PATH 'text to check'
```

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

Open `dist/lexinorm-site/index.html` for the research overview or `dist/lexinorm-site/dashboard.html` to compare paired outcomes and inspect the evidence gaps. The result explorer and recorded gates work offline. Run `python scripts/build_site.py --check` to verify that the generated pages match their sources.

## Live pipeline monitor

Run the local monitor from the project root after installing the core package.

```bash
python scripts/monitor_site.py --port 8783 --interval 8 --data-dir PATH
```

Open the live dashboard while the process runs. The monitor records detection, recovery, and verification as separate events. It rebuilds generated site files only when the scorer controls pass and the scientific evidence validates. It leaves the evidence and runtime inputs for human review if they require repair. Use `--once --no-heal` to collect a single read-only status snapshot. [Live dashboard](http://127.0.0.1:8783/dashboard.html) · [End-to-end verification](validation/PIPELINE-E2E.md)
