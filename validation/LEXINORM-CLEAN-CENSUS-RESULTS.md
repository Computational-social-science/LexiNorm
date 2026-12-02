# One publisher passage changed in the frozen 99-edition frame

The original random draw preserved 24/24 passages. Exhaustive inspection of the remaining 75 pinned repositories found 72 eligible passages and one alteration. Thus the frozen RFC endorsement policy preserved **95/96** observed passages. Three editions had no eligible paragraph within the registered search. Even counting every unavailable edition as preserved gives **1/99 (1.01%)** altered, above the **0.2%** target. The proportion on the 96 eligible passages is exactly **1/96**. If a binary outcome is assigned to every unavailable edition, its range across all completions is **1/99 to 4/99**. These are finite counts of designated passages under frozen normalization. The target for this policy on those editions is refuted. New documents and full-book alteration risk remain open. [Protocol](LEXINORM-CLEAN-CENSUS-PROTOCOL.md) · [Pinned source witnesses and results](lexinorm-clean-passage-census.json)

| Cohort | Eligible / pinned | Unchanged publisher passages | Exact repairs of missing spaces (SPLIT) | Exact repairs of extra spaces (MERGE) |
| --- | ---: | ---: | ---: | ---: |
| Original random sample | 24/24 | 24/24 | 1/24 | 6/24 |
| Remaining editions | 72/75 | 71/72 | 5/72 | 22/72 |
| Complete frame | 96/99 | 95/96 | 6/96 | 28/96 |

Each observed work contributes one source paragraph and two independently constructed versions of that same paragraph. The native model evaluated 29,794 letter gaps in each condition. In the SPLIT condition it made seven edits, six at planted positions. In the MERGE condition it made 30 edits, 29 at planted positions. One correct MERGE was accompanied by an unrelated edit and left the full passage inexact. The minimal requirement of at least one exact repair in each direction passed. The fractions are exact-restoration rates for artificial errors chosen by the registered offset rule. They do not estimate recall for naturally occurring OCR errors. An exploratory comparison of private coordinates located the same unwanted insertion of a space in all three versions of the affected publisher passage.

## What RFC evidence added at equal editing cost

All selectors received the same candidate positions. Local odds selected the strongest positions at the observed RFC edit count K. The allocation control also matched the numbers of edits placed on passages with one and with multiple locally strong candidates. Each condition had its own K. For clean text K was one, so the matched control can only change one passage. [Machine comparison and paired counts](lexinorm-clean-census-matched.json)

| Input and K | Endorsement | Local odds | Allocation control |
| --- | ---: | ---: | ---: |
| Publisher input, K=1 · passages altered | 1 | 1 | 1 |
| Missing space, K=7 · passages restored | 6 | 1 | 2 |
| Extra space, K=30 · passages restored | 28 | 8 | 12 |

Endorsement and both controls altered different publisher passages in their pairwise comparisons. For SPLIT, endorsement gained six complete repairs against either comparator and lost one local-only or two allocation-only repairs. For MERGE it gained 21 and lost one versus local odds, and gained 20 and lost four versus the allocation control. The edit-count comparison supports a contribution of RFC evidence to choosing artificial repairs in this frame. Higher aggregate repair counts coexist with complete repairs lost by the new selector. Relative to unchanged input, its clean alteration violates the absolute safety target. Retain the incumbent.

## Verification and next decision

The [initial sample report](LEXINORM-CLEAN-PASSAGE-RESULTS.md) preserves the development-independent draw as it was scored. The census was registered after those outcomes were known. Independent DOM parsing recovered the 96 passages from the cached source objects, replayed the three structural exclusions, recreated the 192 planted errors and verified all 288 blind outputs and 96 per-work outcome hashes. No normalized eight-token window or complete paragraph matched any screened RFC, software or previously exposed ACL development text. The original 24-work verification additionally checked 154 cached objects against GitHub tree metadata. The complete census reuses the pinned source objects and saved policy decisions. Exact overlap screening cannot detect paraphrases, short expressions or common editorial ancestry. [Independent census replay](lexinorm-clean-census-verification.json) · [Proof of missing-data bounds](CleanRiskResolution.lean)

Use the exposed clean failure and the control-only repairs as separate development regressions. Test whether independent evidence about the original unbroken form can protect it while retaining the six exact SPLIT and 28 exact MERGE repairs. For any candidate built after this census, prespecify minimum repair coverage and use new source lineages, naturally occurring errors and independently attested valid forms before estimating transfer.

## Replay

Start from the [initial sample replay](LEXINORM-CLEAN-PASSAGE-RESULTS.md#replay). Use its directory for the original 24 and reuse its immutable source cache. Use the same frozen Python environment, dictionaries, software corpus and RFC index. All commands below accept local data and produce new output files.

```bash
set -eu
export PYTHONPATH=src:validation PYTHONHASHSEED=0
FRAME=validation/lexinorm-standardebooks-frame.json
SAMPLE=validation/lexinorm-clean-passage-results.json
RUN=.local-data/clean-passage-replay/run
COMP=.local-data/clean-passage-replay/complement
CACHE=.local-data/clean-passage-replay/cache
RFC=.local-data/rfc-context/context.sqlite3
SOFT=.local-data/software-context/corpus.jsonl
python validation/clean_passage_census.py prepare --frame "$FRAME" --directory "$COMP" --cache "$CACHE"
SHA=$(python -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$COMP/input.jsonl")
python validation/lexinorm_clean_work_probe.py score --input "$COMP/input.jsonl" --input-sha256 "$SHA" --corpus "$SOFT" --data-dir .local-data --rfc-index "$RFC" --output "$COMP/issuance.json" --private-output "$COMP/prediction.json"
python validation/clean_passage_census.py summarize --frame "$FRAME" --directory "$COMP" --cache "$CACHE" --sample-directory "$RUN" --sample-result "$SAMPLE" --output "$COMP/census.json"
python validation/verify_clean_passage.py census --frame "$FRAME" --directory "$RUN" --cache "$CACHE" --summary "$SAMPLE" --complement-directory "$COMP" --census-summary "$COMP/census.json" --output "$COMP/verification.json" --overlap .local-data/rfc-context/corpus.jsonl "$SOFT" .local-data/acl-development
python validation/clean_census_matched.py --frame "$FRAME" --sample-directory "$RUN" --complement-directory "$COMP" --census "$COMP/census.json" --corpus "$SOFT" --data-dir .local-data --rfc-index "$RFC" --output "$COMP/matched.json"
```
