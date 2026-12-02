# A second anomaly spared two correct gaps and lost two complete repairs

On 500 previously examined ACL OCR development inputs, requiring a second high-scoring location on the same line reduced damage to initially correct gaps from 15 to 13 at 136 edits. It also discarded two of three complete repairs and added none. Both policies produced 297 exact lines, the count already exact in the original input. The four-part advance criterion **failed**. [Frozen protocol](LEXINORM-LINE-EVIDENCE-PROTOCOL.md) · [Verified counts and strata](lexinorm-line-evidence-results.json)

| Input and issuance rule | Policy | Edits | Lines touched | Wrong gaps fully repaired | Correct gaps damaged | Whole lines repaired / spoiled | Exact lines / 500 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| OCR, 136 edits | Local odds | 136 | 41 | 121 | 15 | 3 / 3 | 297 |
| OCR, 136 edits | Second anomaly required | 136 | 37 | 123 | 13 | 1 / 1 | 297 |
| OCR, all qualifying | Local odds | 1,581 | 295 | 810 | 771 | 18 / 126 | 189 |
| OCR, all qualifying | Second anomaly required | 1,479 | 193 | 790 | 689 | 5 / 60 | 242 |
| Reference, 43 edits | Local odds | 43 | 37 | 0 | 43 | 0 / 37 | 463 |
| Reference, 43 edits | Second anomaly required | 43 | 36 | 0 | 43 | 0 / 36 | 464 |
| Reference, all qualifying | Local odds | 781 | 263 | 0 | 781 | 0 / 263 | 237 |
| Reference, all qualifying | Second anomaly required | 678 | 160 | 0 | 678 | 0 / 160 | 340 |

The two passing criteria were fewer damaged correct gaps on the OCR inputs and no increase in damaged lines on the reference inputs. Both policies tied unchanged input in exact-line count, and the challenger lost two previously successful repairs. Across the 478 OCR source identifiers, two had fewer newly damaged gaps and 476 tied. On clean input, the same 43 harmful edits touched one fewer line overall. Of the clean lines preserved by exactly one policy, eight were preserved by the second-anomaly rule and seven by local odds alone.

## Where the budget went

| Initial spacing errors, in unit edits | Lines | Edits issued, local → second anomaly | Wrong gaps repaired | Correct gaps damaged | Complete repairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Zero | 297 | 3 → 1 | 0 → 0 | 3 → 1 | 0 → 0 |
| One | 77 | 9 → 7 | 3 → 1 | 6 → 6 | 3 → 1 |
| Two or more | 126 | 124 → 128 | 118 → 122 | 6 → 6 | 0 → 0 |

The four additional edits on lines with multiple errors repaired four additional gaps, yet completed no additional line. On lines needing one edit, the gate lost two complete repairs. On initially exact lines, it prevented two damaging edits. This accounts for the tie without treating the 136 edits as independent samples. A second unusually scored location can share character context, dictionary evidence and model error with the first. This experiment measures the effect of that specific batch rule on these inputs. It does not estimate the effect of an independently trained sequence detector or bound future harm.

## Research decision

Schaefer and Neudecker studied a separately trained error detector on four-token German OCR windows. Their two-stage system forwarded 19,800 of 83,600 reported test sequences to a translator. Mean character error rate was 1.1% for unchanged input, 0.9% after two-stage correction and 2.1% after one-stage correction. The authors reported erroneous changes to correct characters of 0.3% and 6%, respectively. Their translators had different training samples and the experiment did not match edit budgets. The component test sizes reported separately (56,800 and 22,000) do not recover the reported combined size. These results motivate measuring an independent detection signal and reporting how frequently a system acts. [Original study, §§3–5, pp. 53–55](https://aclanthology.org/2020.latechclfl-1.6.pdf#page=3)

Retain the incumbent. For the next development comparison, use a signal that can identify a **single** required correction and that has a distinct evidence source, such as the relative support of the intact and edited text in held-out-domain text. Compare against the same score ranking with an equal edit budget, and report single-error repairs and multi-error completion separately. Freeze training sources and candidate permissions before scoring. Reserve an external source family before making any transfer claim. The 2026 HIPE-OCRepair benchmark also reports degradation on low-noise inputs under other OCR systems and evaluation conditions. [HIPE source assessment](LEXINORM-HIPE-2026-SOURCE.md)

## Replay

Commit `53a180b` froze the protocol, Lean proof, selector, independently implemented verifier and planted controls before selection. The selector consumes only the five recorded score fields per eligible offset, ranked separately on the two input sides. The verifier checks the ACL file hashes and row identity, reconstructs eligible offsets and both rankings, applies each edit to the input, checks the nonspace sequence and counts the changes in each gap width. It checks that the number of edits equals the number of unit increases plus decreases in absolute spacing error. Code and tests include references with width above one. The public JSON contains aggregates only. The private selection witness has SHA-256 `374c4ed2e95ab9b53554808c835872e6a6a45d0a16388e1d30ce5d14cac37ba5`. [Selector](lexinorm_line_evidence.py) · [Verifier](verify_line_evidence.py) · [Lean property](LineEvidence.lean) · [Ranked trace production and source files](LEXINORM-RANKED-GAPS-RESULTS.md#replay)

Use the previous development rank trace as `RANKED`, the frozen ACL development inputs as `DEV`, and a fresh private output directory as `WORK`.

A separate direct reconstruction from the source strings and recorded offsets, without either experiment program, recovered the matched gap and line counts, the two lost repairs, the clean-side discordance and the four-part verdict. This checks scoring conditional on the frozen candidate trace. Generating new rank scores or estimating prospective error would require other evidence.

```bash
set -eu
export PYTHONPATH=src PYTHONHASHSEED=0
lean validation/LineEvidence.lean
python -m pytest -q tests/test_line_evidence.py tests/test_verify_line_evidence.py
python validation/lexinorm_line_evidence.py --ranked-trace "$RANKED" --output "$WORK/selection.json"
python validation/verify_line_evidence.py --acl-dir "$DEV" --ranked-trace "$RANKED" --selections "$WORK/selection.json" --output "$WORK/scores.json"
```
