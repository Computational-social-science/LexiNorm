# Lexical endorsement on 24 independently drawn edition passages

All 24 publisher passages remained exact. Of 24 planted missing spaces the frozen policy restored one. Of 24 planted extra spaces it restored six. The seven accepted edits were at their planted positions and produced seven exact references. The copy comparator preserved all clean passages and repaired zero planted errors. The minimal registered usefulness condition passed. At this sample size the 0.2% preservation-risk criterion remains unresolved. [Registration](LEXINORM-CLEAN-PASSAGE-PROTOCOL.md) · [Machine counts and source locators](lexinorm-clean-passage-results.json)

| Input to the frozen policy | Works | Gaps evaluated | Edits issued | Output exactly matches edition | Registered outcome |
| --- | ---: | ---: | ---: | ---: | --- |
| Publisher text | 24 | 7,274 | 0 | 24 | 0 passages altered |
| One missing space (needs SPLIT) | 24 | 7,274 | 1 | 1 | 23 errors left in place |
| One extra space (needs MERGE) | 24 | 7,274 | 6 | 6 | 18 errors left in place |

Each work contributes one predetermined passage in each condition. The input is the first qualifying paragraph in reading order from the pinned EPUB body matter. Both perturbations use separately hashed positions chosen from the unmodified text. All 24 selected editions had an eligible passage. The reference is fidelity to the publisher's wording under the specified whitespace normalization. The inserted errors measure controlled repair at those positions. Natural OCR error rates, full-book preservation and performance across languages require different evidence.

## What the draw can establish

The 24 works were sampled without replacement from 99 eligible repositories among the first 100 public Standard Ebooks repositories sorted by creation time. The work identities, uniform pseudorandom draw and edition revisions were frozen before any passages were scored. For this fixed population, 0.2% permits zero altered canonical passages. Even if exactly one of the 99 changes, the chance this draw misses it is 75/99, or 25/33. Inverting the exact lower-tail tests gives a one-sided 95% upper limit of 10/99, or 10.1%. A fixed draw of at least 95 of the 99 with zero alterations would support the target at this level. Under a separate independent Bernoulli design the zero-alteration minimum would be 1,497 independent units. This comparison measures sampling precision for a fixed policy. No conformal threshold was fitted. [Frame and seed](lexinorm-standardebooks-frame.json) · [Exact calculation](lexinorm_clean_risk.py) · [Tail-event proof](CleanRiskResolution.lean)

## Where the repair opportunity was lost

The native candidate pool included all 48 planted positions. For SPLIT the local confidence filter admitted 10/24. RFC evidence promoted one and was neutral on nine. For MERGE, 15/24 passed the local filter. RFC evidence promoted six and was neutral on nine. No strong target was demoted and no accepted target acquired a collateral edit. The two losses of coverage therefore occur at different stages. A change to the local filter and a change to the lexical corroboration rule make distinguishable predictions on future sources. The present passages are now exposed. [Stage counts](lexinorm-clean-passage-ceiling.json)

A separate verifier reconstructed EPUB order, whitespace-normalized passages, deterministic perturbations and all 72 literal policy outputs. It also matched the 154 cached objects to their pinned Git trees. No eight-token passage or complete normalized passage matched the screened RFC, software or previously exposed ACL development corpora. The check covers exact overlap under the declared ASCII tokenization. Both verification paths share the selected editions and the blind policy's coordinates. [Independent verification](lexinorm-clean-passage-verification.json)

## Replay

Use the frozen Python environment and dictionary inputs documented in the [earlier RFC experiment](LEXINORM-RFC-GAP-RESULTS.md#replay). Pass fresh output paths and retain the local cache when replaying source acquisition. The scoring process receives opaque IDs and observed text. Its input excludes the publisher references and planted labels. Set `RUN` and `CACHE` to directories on local storage.

```bash
set -eu
export PYTHONPATH=src:validation PYTHONHASHSEED=0
FRAME=validation/lexinorm-standardebooks-frame.json
RUN=.local-data/clean-passage-replay/run
CACHE=.local-data/clean-passage-replay/cache
python validation/clean_passage_challenge.py prepare --frame "$FRAME" --directory "$RUN" --cache "$CACHE"
SHA=$(python -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$RUN/input.jsonl")
python validation/lexinorm_clean_work_probe.py score --input "$RUN/input.jsonl" --input-sha256 "$SHA" --corpus .local-data/software-context/corpus.jsonl --data-dir .local-data --rfc-index .local-data/rfc-context/context.sqlite3 --output "$RUN/issuance.json" --private-output "$RUN/prediction.json"
python validation/clean_passage_challenge.py summarize --frame "$FRAME" --directory "$RUN" --output "$RUN/result.json"
python validation/verify_clean_passage.py verify --frame "$FRAME" --directory "$RUN" --cache "$CACHE" --summary "$RUN/result.json" --output "$RUN/verification.json" --verify-git-blobs
```

The finite-population decision led to a separately registered [census of the same 99 editions](LEXINORM-CLEAN-CENSUS-PROTOCOL.md). The original sample result remains available for comparison with the remaining works.
