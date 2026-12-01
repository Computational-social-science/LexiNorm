# Removing spelling edits preserved exact lines. Boundary edits alone still lost one line against unchanged input.

On the 446 ACL test lines from source files absent in development, boundary-only correction restored 286 lines exactly. Combined spelling and boundary correction restored 170. Leaving the inputs unchanged preserved 287 exact lines. The frozen comparison supports the prediction that disabling ordinary spelling helps on a spacing reference. The proposed boundary policy failed the separate net-benefit test against unchanged input on these same lines. [Preregistered comparisons](LEXINORM-SPACING-FACTORIAL-PROTOCOL.md) · [External test aggregates](lexinorm-acl-spacing-factorial-test.json)

## Two denominators answer different questions

| Exact restoration of corrupt input | Unchanged | Ordinary spelling | Boundary only | Combined | Boundary gains / losses vs combined | Boundary gains / losses vs unchanged |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Exposed development, 500 lines | 297 | 180 | 290 | 180 | 110 / 0 | 3 / 10 |
| All external test, 500 lines | 310 | 181 | 307 | 183 | 124 / 0 | 3 / 6 |
| **Primary source-disjoint test, 446 lines** | **287** | **168** | **286** | **170** | **116 / 0** | **3 / 4** |
| Source- and text-disjoint sensitivity, 440 lines | 285 | 166 | 284 | 168 | 116 / 0 | 3 / 4 |

The development rows came from 478 source files. All 1,000 combined outputs there matched the private trace behind the previous report. The external split came from the same authors and annotation process. Its 500 rows represent 471 source files. Excluding 47 source identifiers shared with development removed 54 rows, leaving 424 files in the primary analysis. The text sensitivity screen removed another six rows. The two test subsets are nested. The reader can reproduce the source and text exclusions before inspecting checker outputs. [Development aggregates](lexinorm-acl-spacing-factorial-development.json) · [Author dataset and paper](https://aclanthology.org/2021.conll-1.22/)

**Published benchmark comparison.** On the complete 500-line test, the unchanged input reproduced the authors' 190 erroneous lines, 297 missing spaces and 1,160 excess spaces in Table 1. Their sequence accuracy is exact equality of prediction and reference. On this denominator the paper reports 62.0% for unchanged input and 79.8% for its BID+ model. Our boundary-only run achieved 61.4% (307/500), 18.4 percentage points below that published model. This is a comparison with the authors' reported aggregate. We have no paired BID+ predictions from a local model replay. [Benchmark counts and metric, Table 1 and §5.2.1](https://aclanthology.org/2021.conll-1.22.pdf#page=7) · [Published model results, Table 3](https://aclanthology.org/2021.conll-1.22.pdf#page=8)

On the primary subset, the 116 exactness gains over combined occurred in 115 files. With unchanged input as the comparator, the boundary rule repaired 3 of 159 initially inexact lines and damaged 4 of 287 initially exact lines. Each of these three gains and four losses came from a distinct file within its group. On a separate pass using the 446 reference-corrected lines as input, unchanged, spelling, boundary and combined preserved 446, 218, 427 and 217 references respectively. Combined changed non-space characters on 235 of the 446 corrupt inputs. Boundary changed none. These scores evaluate the authors' spacing reference, which retains other OCR errors. They do not measure ordinary spelling accuracy. [Test scores and paired discordances](lexinorm-acl-spacing-factorial-test.json)

## Fewer space errors can coexist with fewer exact lines

The primary corrupt inputs had 254 missing and 939 excess U+0020 spaces. Boundary-only made 55 insertions and 45 deletions. Of the insertions, 35 repaired missing spaces and 20 added new errors. Of the deletions, 44 removed excess spaces and one introduced a missing space. Across all 446 rows, the residual fell from **1,193 to 1,135** space errors. A line with several erroneous gaps receives credit for each repaired space but reaches exactness only when its last error is repaired. The independent count included leading and trailing gaps and repeated spaces. [Metric definition and proof](CompoundProtection.lean) · [Independent gap and paired scoring](verify_spacing_factorial.py)

The next development question is how many inexact lines the existing candidate generator could possibly restore. Retain original candidate offsets before arbitration, compare their coverage with reference gap operations on exposed development text, and compute a per-line upper bound under a compatible set of edits. Contrast that upper bound with the outputs actually selected. This distinguishes missing repair proposals from losses introduced in selecting them. Obtain a new independent reference before testing a redesigned selection rule. The ACL test has now been scored. The human-adjudicated technical-prose study and a matched comparison of SIM conditions remain open. [Technical-text protocol](LEXINORM-PAIRED-PROTOCOL.md) · [Memory study](LEXINORM-SIM-FEASIBILITY.md)

## Replay and verification

Commit `7a3180d` registered the design and the external source blobs. Commit `2e68067` froze both runners, scoring code and adverse controls before any external test bytes were downloaded. The experiment used Python 3.14.2, SymSpellPy 6.9.0, editdistpy 0.1.6, the recorded historical dictionaries and the unchanged production checker. Each of 1,000 lines was evaluated on its corrupt and reference side under four arms. The scorer reconstructed every boundary output from offsets, verified its non-space sequence and tested both directions of paired discordance. A second reading of the raw files and private traces independently reproduced the 446-line membership, exact counts and gap balance. No training or parameter search was performed. [Boundary runner](lexinorm_spacing_factorial.py) · [Sealed test runner](lexinorm_acl_test_factorial.py) · [Historical dictionary provenance](LEXINORM-CONTEXT-DEVELOPMENT.md)

From the repository root, supply the four pinned files for each ACL partition in separate directories, the three historical dictionaries, the earlier ACL private trace, and a fresh private output directory. The previous study includes the instructions to reconstruct the prior trace. Publication requires only the aggregate JSON. [Earlier trace replay](LEXINORM-SOFTWARE-CONTEXT-RESULTS.md#replay)

```bash
set -eu
export PYTHONPATH=src PYTHONHASHSEED=0
lean validation/PairedBoundaryGate.lean
lean validation/CompoundProtection.lean
python -m pytest -q tests/test_spacing_factorial.py tests/test_acl_factorial_partition.py
python validation/verify_spacing_factorial.py --self-test
python validation/lexinorm_spacing_factorial.py --acl-dir "$DEV" --data-dir "$DICTIONARIES" \
  --prior-trace "$PRIOR" --trace "$WORK/development.json"
python validation/verify_spacing_factorial.py --acl-dir "$DEV" --prior-trace "$PRIOR" \
  --trace "$WORK/development.json" --output "$WORK/development-results.json"
python validation/lexinorm_acl_test_factorial.py run --test-dir "$TEST" \
  --data-dir "$DICTIONARIES" --trace "$WORK/test.json"
python validation/lexinorm_acl_test_factorial.py verify --test-dir "$TEST" \
  --development-dir "$DEV" --trace "$WORK/test.json" --output "$WORK/test-results.json"
```
