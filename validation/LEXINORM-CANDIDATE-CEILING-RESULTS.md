# The original candidates can completely repair only three of 203 inexact ACL development lines

All three attainable repairs were realized. On each of the remaining 200 lines at least one necessary space edit was absent before overlap arbitration. Selecting edits with full knowledge of the reference could preserve ten additional initially correct lines, giving a ceiling of 300 exact lines out of 500 against 290 actual. This is a limit on the frozen candidate generator and its edit interface on exposed development text. [Preregistered question](LEXINORM-CANDIDATE-CEILING-PROTOCOL.md) · [Machine-readable results](lexinorm-candidate-ceiling-results.json)

## Where exact lines were lost

The primary denominator contains only the 203 initially inexact lines. Each row belongs to exactly one of the following outcomes.

| First point at which exact repair became unattainable | Lines |
| --- | ---: |
| Full pre-arbitration pool could not emit the reference | 200 |
| Full pool could emit it, but the accepted pool could not | 0 |
| A subset of accepted edits could emit it, but applying all of them missed it | 0 |
| Actual boundary output exactly matched the reference | 3 |

On the 297 initially exact lines an oracle can always choose no edits. Production preserved 287 and damaged 10. A separate pass over all 500 reference-corrected inputs preserved 466 and changed 34. These two preservation denominators answer different questions. Across the 500 corrupt and 500 reference inputs, 136 and 43 raw proposals respectively entered production arbitration. Every one survived. Both the unrestricted ceiling and the ceiling constrained to each line's actual edit count were 3/203 for repair and 300/500 for overall exactness. The ability to reject harmful moves can therefore improve preservation even when switching selectors cannot recover another erroneous line.

## Which necessary operations existed?

| Required gap operation on erroneous inputs | Required units | Covered by compatible raw proposals | Missing |
| --- | ---: | ---: | ---: |
| Delete an excess ASCII space | 1,274 | 51 | 1,223 |
| Insert a missing ASCII space | 286 | 42 | 244 |
| Total | 1,560 | 93 | 1,467 |

Coverage was 5.96% of required operations. Compatibility introduced no additional loss on these rows. Keeping only accepted joins repaired zero entire lines and damaged zero initially exact lines, despite correctly deleting 51 excess spaces. Keeping only accepted splits repaired three lines and damaged ten. These two ablations are executable without labels. The ceiling uses labels to find an optimal subset. [Earlier four-arm results](LEXINORM-SPACING-FACTORIAL-RESULTS.md)

## Verification and replay

Protocol `429fadb` preceded the freeze of the runner, two oracle calculations, candidate-stream audit, and controls at `61f7b78`. Inputs were the 500 development rows from 478 source identifiers and the earlier SHA-256-pinned factorial trace. The first calculation follows literal source-to-target emissions. The second uses the required changes in ASCII-space counts and finds compatible intervals. Exhaustive literal subset enumeration was feasible on every side of every real row and confirmed both calculations. Lean proves that the reference recurrence accepts exactly the legal left-to-right emissions, that adding proposals preserves reachability, and that copying the original always remains possible. The implementation-specific budget counts and extraction completeness were checked separately. [Lean proof](CandidateCeiling.lean) · [Trace generator](lexinorm_candidate_ceiling.py) · [Independent scorer](verify_candidate_ceiling.py)

An instrumented normal production call observed all 179 proposals on the 1,000 sides, including their spans, space offsets and multiplicity. It reproduced every prior combined output. An independent reader of the private traces re-enumerated every legal subset and recovered the four stage counts, the 93 covered operations and the two ceilings. Candidate trace SHA-256 was `d699dccd785ad5bbbf5a1175bbbc89823e5308cb9bb7a5f04cb9f531ac94e414`. The source-file histograms in the public results retain counts without redistributing text. [Production stream audit](audit_candidate_stream.py)

With the same environment, dictionaries and development reservation as the earlier factorial replay, set `PRIOR` to its private **development** trace and `WORK` to a new private output directory. Use the production runtime specified in the factorial report.

```bash
set -eu
export PYTHONPATH=src PYTHONHASHSEED=0
lean validation/CandidateCeiling.lean
python -m pytest -q tests/test_candidate_ceiling.py tests/test_candidate_stream_audit.py
python validation/verify_candidate_ceiling.py --self-test
python validation/lexinorm_candidate_ceiling.py --acl-dir "$DEV" --data-dir "$DICTIONARIES" \
  --prior-trace "$PRIOR" --trace "$WORK/candidates.json"
python validation/verify_candidate_ceiling.py --acl-dir "$DEV" --prior-trace "$PRIOR" \
  --trace "$WORK/candidates.json" --output "$WORK/verified.json"
python validation/audit_candidate_stream.py --acl-dir "$DEV" --data-dir "$DICTIONARIES" \
  --prior-trace "$PRIOR" --trace "$WORK/candidates.json"
```

## Consequence for development

The next design needs new candidate locations, especially for excess spaces. Test whether expanding the original token-level spans to independent neighbouring-character gaps raises the exact-repair ceiling at a comparable proposal budget. Then evaluate a selector blind to the reference on the added locations, recording both new repairs and newly damaged exact lines. Neither the existing ACL test results nor this ceiling validate a redesigned checker. We reserved the 48 English evaluation members in the ICDAR 2019 archive from directory metadata alone. All 48 relative names recur in its training split; document lineage and reference eligibility need checking before transfer scoring. The 2026 HIPE-OCRepair result also motivates tracking low-noise and initially exact text separately. [Metadata reservation](lexinorm-icdar-english-reservation.json) · [HIPE source assessment](LEXINORM-HIPE-2026-SOURCE.md) · [Technical-prose reference protocol](LEXINORM-PAIRED-PROTOCOL.md)
