# RFC context improved spacing repair and missed the clean-text gate

In 500 exposed ACL OCR development lines from 478 source identifiers, RFC document frequencies increased whole-line repairs from three to six at 136 edits. The gain remained against a control that matched how many edits RFC assigned to lines with one or several eligible gaps. On the 500 clean counterparts, RFC altered 38 lines and each control altered 37 at 43 edits. The registered development decision is **FAIL**. Retain the incumbent. [Protocol](LEXINORM-RFC-GAP-PROTOCOL.md) · [Verified aggregates](lexinorm-rfc-gap-selection-results.json)

## Registered fixed-budget comparison

All arms used the same strong ASCII space-toggle pool. The local arm ranked by frozen opposite-state odds. The RFC arm first ranked by whether the edited or original form was better attested with a common neighboring word in the frozen 990-document collection, then applied local ranks within each tier. The allocation control retained local ranking within the one-candidate and multiple-candidate line groups and matched RFC's issuance counts across those groups. The selector saw each input independently. Aligned reference widths entered scoring only.

| Arm | OCR gaps restored | Correct OCR gaps damaged | OCR exact lines gained / lost vs copy | Exact OCR lines / 500 | Clean lines altered / 500 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local odds | 121 | 15 | 3 / 3 | 297 | 37 |
| Allocation control | 122 | 14 | 3 / 2 | 298 | 37 |
| RFC context | 134 | 2 | 6 / 0 | 303 | 38 |

All complete repairs were among the 77 lines needing one edit. None of the 126 multiple-error lines became exact. Against local odds, RFC gained nine exact OCR lines and lost three. Against allocation, it gained eight and lost three. In each contrast, all six RFC repairs were new and all three control repairs were lost. On the clean side, RFC preserved one line the comparator changed and changed two the comparator preserved in each contrast. All 43 clean-side edits per arm caused gap errors. RFC passed the three OCR criteria and failed the clean-line criterion.

## Coverage and source checks

The registered promoted-only diagnostic issued 132 OCR edits, restored 130 gaps, damaged two, repaired six whole lines and spoiled none. On clean input it issued two harmful edits on two lines. Issuing the full admitted pool gave identical outputs for all arms, with 1,581 OCR edits and 781 clean-side edits.

The secondary comparison was registered after observing the diagnostic and before scoring either matched control at these lower budgets. At 132 OCR edits, endorsement, local and allocation respectively restored 130, 117 and 118 gaps, damaged 2, 15 and 14 correct gaps, and fully repaired 6, 3 and 3 lines. Endorsement retained all six earlier RFC repairs and lost all three earlier repairs of each control. At two edits per arm on the 500 clean inputs, each arm changed two lines. The two harmed by endorsement differed from those harmed by either control. With only two edits, two lines is the maximum any arm can damage. Both controls reached that maximum, so the secondary clean-line criterion could not discriminate at this budget on these data. The three secondary criteria passed on the reused development cohort. The primary fixed-budget decision remains **FAIL**. A prospective assessment requires independently sourced cases and a policy, risk margin and minimum useful coverage specified in advance. [Secondary protocol](LEXINORM-RFC-ABSTENTION-PROTOCOL.md) · [Matched lower-budget results](lexinorm-rfc-abstention-results.json)

The exact-token overlap screen found ten shared eight-token passages between the RFC and software-training corpora and zero shared complete documents. ACL and RFC shared no eight-token match and had 35 shorter full-window matches across 35 ACL source identifiers. Source-level exclusion would flag 37 lines. Without re-ranking, all six added repairs occurred outside those groups. Two of three lost repairs per contrast occurred inside the flagged groups. The exact screen cannot resolve broader provenance or establish independent transfer. These are fixed-cohort counts. [Overlap aggregates](lexinorm-rfc-gap-overlap.json)

## Exploratory mechanism

Literal replay found that all six RFC-only one-edit repairs were promoted and the local arm omitted their required edits. All three local-only repairs were neutral and RFC omitted their required edits. The losing arm never issued the required edit along with a collateral change in these nine cases. A reference-aware chooser taking the best per-row local, RFC or unchanged output would reach 306 exact OCR lines and 500 clean lines. These are ceilings for that output menu with unrestricted row-by-row choice. They impose no cohort edit budget and require knowledge withheld from the live selector. [Diagnostic aggregate](lexinorm-rfc-discordance.json) · [Replay instrument](diagnose_rfc_discordance.py)

## Replay

Commits `242f658` and `8c1f5ab` froze the registration, quota proof, selector, verifier and controls before the real replay. The verifier recounted 4,148 distinct queried bigrams and trigrams directly from the original RFC documents and reconstructed the decisions. The public records contain aggregate counts and digests. Text and selection coordinates stay in the local workspace. [Quota proof](RfcGapAllocation.lean) · [Ranked trace provenance](LEXINORM-RANKED-GAPS-RESULTS.md#replay) · [RFC source acquisition](LEXINORM-RFC-CONTEXT-RESULTS.md#replay)

```bash
set -eu
export PYTHONPATH=src:validation PYTHONHASHSEED=0
DEV=.local-data/acl-development
RANKED=.local-data/ranked-gaps/development.json
RFC=.local-data/rfc-context/corpus.jsonl
INDEX=.local-data/rfc-context/context.sqlite3
SOFTWARE=.local-data/software-context/corpus.jsonl
WORK=$(mktemp -d .local-data/rfc-gap-replay.XXXXXX)
lean validation/RfcGapAllocation.lean
python -m pytest -q tests/test_rfc_gap_selection.py tests/test_screen_rfc_gap_overlap.py tests/test_verify_rfc_gap_selection.py
python validation/lexinorm_rfc_gap_selection.py --acl-dir "$DEV" --ranked-trace "$RANKED" --rfc-index "$INDEX" --output "$WORK/selection.json"
python validation/screen_rfc_gap_overlap.py --acl-dir "$DEV" --rfc-corpus "$RFC" --software-corpus "$SOFTWARE" --summary "$WORK/overlap-summary.json" --private "$WORK/overlap-rows.json"
python validation/verify_rfc_gap_selection.py --acl-dir "$DEV" --ranked-trace "$RANKED" --rfc-corpus "$RFC" --selections "$WORK/selection.json" --overlap-rows "$WORK/overlap-rows.json" --overlap-summary "$WORK/overlap-summary.json" --output "$WORK/scores.json"
python validation/diagnose_rfc_discordance.py --self-test
python validation/diagnose_rfc_discordance.py --acl-dir "$DEV" --ranked-trace "$RANKED" --selections "$WORK/selection.json" --scores "$WORK/scores.json" --output "$WORK/discordance.json"
python -m pytest -q tests/test_rfc_abstention.py
python validation/lexinorm_rfc_abstention.py --acl-dir "$DEV" --ranked-trace "$RANKED" --selections "$WORK/selection.json" --output "$WORK/abstention.json"
```
