# Ranking more spacing edits did not improve whole-line restoration at the original budget

On the 500 exposed ACL development lines, a new character-gap model had enough proposals to repair 79 of the 203 initially incorrect lines if a selector could see the answer and use every eligible gap. Among the 136 proposals retained by the local ranking across those inputs, three incorrect lines were reachable, equal to the old ceiling. The blind decoder repaired three lines and damaged three others. Both strict development predictions failed. The developer retained the incumbent before scoring the external OCR files. [Registration](LEXINORM-RANKED-GAPS-PROTOCOL.md) · [Frozen developer decision](lexinorm-sim-ranked-gap-selection.json)

## Candidate coverage, blind decoding and clean preservation

| Policy | Proposed / applied on corrupt inputs | Incorrect lines reachable / 203 | Actual gains / losses vs unchanged | Exact lines / 500 | Exact on reference-side inputs / 500 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Unchanged | 0 / 0 | 0 | 0 / 0 | 297 | 500 |
| Previous boundary policy | 136 raw proposals | 3 | 3 / 10 | 290 | 466 |
| New, old budget on each line | 136 / 130 | 2 | 1 / 10 | 288 | 473 |
| New, pooled budget | 136 / 136 | 3 | 3 / 3 | 297 | 463 |
| New, unrestricted pool and fixed odds threshold | 76,550 / 1,581 | 79 | 18 / 126 | 189 | 237 |

The pooled decoder delivered seven more exact lines than the previous boundary policy in their paired comparison (13 gains, six losses). Relative to unchanged input its net gain was zero. Reusing the 43 historical clean-side slots under the new pooled policy damaged 37 of 500 clean inputs. Filling the 136 corrupt-side slots by position alone admitted zero full repairs under either budget allocation. The ranked pooled allocation removed 121 spacing errors and introduced 15 across the corrupt inputs. An improvement in space counts can therefore coexist with equal whole-line accuracy. All comparisons use the same 478 development source identifiers. [Development scores and source histograms](lexinorm-ranked-gaps-development.json)

## Transfer to historical English OCR

All 48 reserved ICDAR English members passed the byte and alignment checks. Of 44,550 eligible adjacent-letter gaps, 35,261 could be scored against aligned gold anchors. Unchanged input had 129 errors at these positions. The preregistered unrestricted decoder repaired 60 and introduced 550, leaving 619 errors. Its conditional error rate rose from 0.37% to 1.76%. Of the 1,017 edits it issued, 407 fell outside the scorable subset. [Source reservation](lexinorm-icdar-english-reservation.json) · [External per-member scores](lexinorm-icdar-ranked-gaps.json)

| Predicted change | Scorable original gaps | Initially wrong | Repaired | Newly broken | Unscorable edits |
| --- | ---: | ---: | ---: | ---: | ---: |
| Insert a space | 28,837 | 47 | 21 | 262 | 140 |
| Delete a space | 6,424 | 82 | 39 | 288 | 267 |

No file showed a net improvement, five tied, and 43 worsened. The negative direction refutes the registered external prediction on scorable English anchors. Nonmatching flanking letters and ambiguous interior alignments are excluded. These files come from the same British Library/IMPACT source family and share filenames with the competition training split. They cannot support an inference based on 48 independent book samples. Only the reserved evaluation payloads entered this study. The model was fitted on software documentation. [Dataset and alignment specification](https://zenodo.org/records/3515403)

## What the development memory contributed

The earlier diagnosis identified missing proposals on 200 lines, which motivated expanding the proposal interface. The new experiment separates representational capacity (79 potentially repairable lines with all gaps), the locally ranked top 136 proposals (three reachable) and collateral damage (three pooled losses on the corrupt inputs). A supervised-by-the-developer continuation read the full development packet, bound a prediction to it and recorded the decision to retain the incumbent. The proposal arose from the previously documented research history. There was one continuation and no matched ordinary-history or diagnosis-only continuation. The effect of giving an optimizer the memory remains unestimated. [Memory design and handoff](LEXINORM-SIM-FEASIBILITY.md) · [Pre-evaluation plan](lexinorm-sim-ranked-gap-plan.json)

For the next development experiment, distinguish isolated corrupt gaps from lines requiring several coordinated changes. Test whether explicit evidence that a line needs correction can reduce harmful edits under a matched positive issuance budget. Measure correct-gap damage, complete line repairs and lost opportunities separately. The ACL development set and the scored ICDAR members are now exposed. A new external claim needs a fresh assessment.

## Replay

The protocol and Lean property were committed at `3cb8e2d`; the implementation, controls and bound memory plan at `b362c04`; the development result and selection at `23041a4` before external scoring. Use Python 3.14.2, the historical dictionary bytes and runtime from the previous replay. The registry identifies the ACL inputs and frozen software corpus. Use fresh output paths. Only aggregates belong in the public repository. [Prior inputs and replay](LEXINORM-CANDIDATE-CEILING-RESULTS.md) · [Software corpus](LEXINORM-SOFTWARE-CONTEXT-RESULTS.md)

```bash
set -eu
export PYTHONPATH=src PYTHONHASHSEED=0
lean validation/IndependentGapCoverage.lean
python -m pytest -q tests/test_gap_model.py tests/test_ranked_gap_runner.py tests/test_fetch_icdar_english.py tests/test_icdar_gaps.py tests/test_sim_handoff.py
python validation/verify_ranked_gaps.py --self-test
python validation/lexinorm_ranked_gaps.py --acl-dir "$DEV" --corpus "$CORPUS" --data-dir "$DICTIONARIES" --prior-trace "$CANDIDATES" --trace "$WORK/development.json"
python validation/verify_ranked_gaps.py --acl-dir "$DEV" --prior-trace "$CANDIDATES" --trace "$WORK/development.json" --output "$WORK/verified.json"
python validation/lexinorm_sim.py select --plan validation/lexinorm-sim-ranked-gap-plan.json --outcome validation/lexinorm-sim-ranked-gap-selection.json --output "$WORK/continued-memory.json"
python validation/fetch_icdar_english.py --central-directory "$CENTRAL" --listing "$WORK/members.json" --output-root "$WORK/icdar"
python validation/lexinorm_icdar_gaps.py --data-root "$WORK/icdar" --listing "$WORK/members.json" --corpus "$CORPUS" --data-dir "$DICTIONARIES" --trace "$WORK/icdar-trace.json" > "$WORK/external.json"
```

The independent ACL scorer replayed ranked outputs and coverage from the trace. A separate scan of the 508 canonical training documents confirmed all 153,015 recorded radius/count tuples on both input sides. An independent external scorer reproduced every member's gap counts and all 48 output hashes from the original alignment columns and recorded offsets. That check verifies scoring conditional on the selected edits. It does not independently reconstruct the protection or ranking decisions on ICDAR. Trace SHA-256 values are in both public aggregates. [ACL scorer](verify_ranked_gaps.py) · [External evaluator](lexinorm_icdar_gaps.py)
