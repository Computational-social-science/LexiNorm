# Spelling checker migration protocol

Frozen 2026-11-30 before evaluating the reserved inputs. This is a local migration gate for historical English dictionaries. The conclusion applies to this fixed set of annotated text windows.

## Comparison

Compare the basic algorithm from `82b19164cb46319cd559e672eb17677282016b98` with the basic API from `6c92593cc540a9984c238cabfe4903a4d973f9e4`. The old command only evaluates built-in demo inputs. The adapter extracts the unigram, bigram, whitelist and candidate-selection logic and checks its selected text against all 11 demo outputs from the unmodified historical checker before scoring. Both arms receive identical strings and the same dictionary files. Run with Python 3.14.2, SymSpell 6.9.0 and editdistpy 0.1.6.

| Input | SHA-256 |
| --- | --- |
| `improved_symspell_dict.txt` | `82b313f28d10abc16d456df0354f55e02692768e287242b469463fa02105cbd4` |
| `improved_bigram_dict.txt` | `04d3c4d773f7125847065be3b8308e94278c9c389c74a642c7973d02e447b3ed` |
| `whitelist.txt` | `8409a37d8f81785592e70da1169e2687a1421336fdf79adaf2beae8e5356f70c` |

## Reserved reference

Roger Mitton's published Holbrook tags supply the reference corrections for natural student writing. The unit is one unique annotated text window paired with its annotation-corrected version. The extractor keeps isolated, unambiguous edits with up to three adjacent words per side and normalizes separator whitespace before either arm sees the inputs. The corrected window serves as the clean-input control for that row. It inherits unmarked text from the source. Punctuation fidelity is covered by separate project regression tests. [Source and annotation method](https://titan.dcs.bbk.ac.uk/~roger/corpora.html#holbrook)

The v2 reservation covers 18 passages. Hash ranking selected 80 of 283 eligible single-word edits and all 28 eligible changes in word count, within the 120-unit budget. Each window has a passage, source line and column locator. The raw corpus and manifest stay local. The v1 reservation used unnormalized segments and was retired before any candidate outputs were collected. The published tags were created independently of both engines. The engines share SymSpell and historical dictionaries, whose lexical overlap with the source is unmeasured. No held-out outputs informed implementation or the gate.

- [Tagged source](https://titan.dcs.bbk.ac.uk/~roger/holbrook-tagged.dat), SHA-256 `5d926496834461b15294181cefaa859444c85e19c65f4ba009374d28cbcfc37c`.
- v2 private manifest SHA-256 `afe1cd48ab99b416624e8e89d1a2b9722f0b0050e0cf151c367244f5ddef4f38`.
- Harness file SHA-256 `4e85d2d03c139931669d8ef3b6349d514f0cb443501a9a3a4b566db891488bbc`.

## Acceptance and controls

Require complete per-arm output, historical demo parity and successful controls. Apply all three finite-corpus conditions with zero tolerance for regressions.

1. New exact typo-window matches must be at least the old count.
2. New changes to reference-corrected windows must be at most the old count.
3. New exact matches in the word-boundary subset must be at least the old count in that subset.

Count discordant pairs for every metric. Lean verifies that the difference in marginal counts equals new-only minus old-only on any aligned list of Boolean outcomes. The bundled proof compiled in Lean 4.8.0, commit `df668f00e6c0`, under Ubuntu 24.04. The official Linux archive SHA-256 was `c1c6b8c431e0358de4ee75be3a1ced682fb6cedcef63c153adf268d267711a20`. The synthetic scorer controls require PASS for equality; FAIL for ordinary, clean, named-token, and isolated word-boundary regressions; INDETERMINATE for a missing arm. The old demo and artificial controls are development checks. [Lean release](https://github.com/leanprover/lean4/releases/tag/v4.8.0)

Count preservation of designated proper-name tokens in the corrected windows as a descriptive check. The fixed subset has seven occurrences across six names. Report the fixed-set counts without population confidence intervals. The sample is stratified, with correlated windows from some passages. Commit a replay record with scores and locators, use no additional held-out cases in this run, and stop at PASS, FAIL, or an incomplete-evidence result. A failed gate keeps `master` separate and a changed engine requires a new independent reference before a second migration decision.

## Replay

Run the proof first. Make the candidate source package importable using its normal installation or `PYTHONPATH=src`. Download the pinned source and reserve the manifest outside the checkout. Use `--historical-repo` for a repo containing the old commit and `--data-dir` for the three hashed local data files.

```bash
lean validation/SpellingMigration.lean
python validation/spelling_migration.py controls
python validation/spelling_migration.py reserve --source "$corpus" --manifest "$manifest"
python validation/spelling_migration.py run --source "$corpus" --manifest "$manifest" \
  --manifest-sha256 afe1cd48ab99b416624e8e89d1a2b9722f0b0050e0cf151c367244f5ddef4f38 \
  --historical-repo "$original_checkout" --data-dir "$original_dictionaries"
```
