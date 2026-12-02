# When does external spelling evidence repair an OCR boundary?

## Where the same-edition evidence ran out

The frozen vote diagnosis reconstructed all 96 publisher passages and their two planted variants. Every focal position was present in the high-confidence candidate pool. The known clean mis-split had no occurrence of either spelling in eligible paragraphs of the same XHTML resource. Among the six repairs achieved by an earlier control and missed by Combined, four had neither spelling and two had a single paragraph supporting the desired form. None was lost to an additional edit elsewhere in the passage. The registered prediction of zero observations for the clean failure and for a majority of the six missed repairs held on these outcome-selected positions. [Protocol](LEXINORM-VOTE-DIAGNOSIS-PROTOCOL.md) · [Counts](lexinorm-edition-votes.json) · [Independent reconstruction](lexinorm-edition-votes-verification.json)

| Focal group | Positions | Neither spelling present | Only one paragraph favoured the desired form | Desired form met the frozen two-paragraph rule |
| --- | ---: | ---: | ---: | ---: |
| Original clean form that RFC and Combined changed | 1 | 1 | 0 | 0 |
| Missed control-only SPLIT | 2 | 2 | 0 | 0 |
| Missed control-only MERGE | 4 | 2 | 2 | 0 |
| Newly exact SPLIT under Combined | 3 | 0 | 0 | 3 |
| Newly exact MERGE under Combined | 6 | 0 | 0 | 6 |

Lowering the repetition requirement to one could make evidence available at two missed MERGEs. It leaves the clean failure and both missed SPLITs without a vote. All nine newly repaired targets met the rule by construction. Their counts check the implementation and cannot identify whether the same edition has a specific advantage over another edition. [Original donor comparison](LEXINORM-EDITION-CONTEXT-RESULTS.md)

## Natural English OCR at the same total issuance

The 48 ICDAR English files contain 44,550 eligible gaps. The organizer alignment permits the registered two-letter test on 35,261, including 129 initially erroneous gaps. We issued the frozen software/RFC rule's edits from OCR alone, and reconstructed scores independently from the aligned columns. Each unrestricted local coordinate also matched the previously sealed trace. The earlier unrestricted result was known before this comparison. [Registration](LEXINORM-ICDAR-ENDORSEMENT-PROTOCOL.md) · [Member and directional counts](lexinorm-icdar-endorsement.json) · [Verification](lexinorm-icdar-endorsement-verification.json)

| Policy | Issued | Scorable gains | Scorable losses | Issued outside the anchor test | Scorable net | Members improved / tied / worsened |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Copy | 0 | 0 | 0 | 0 | 0 | 0 / 48 / 0 |
| Unrestricted high-confidence local | 1,017 | 60 | 550 | 407 | −490 | 0 / 5 / 43 |
| Frozen RFC endorsement | 24 | 3 | 0 | 21 | +3 | 3 / 45 / 0 |
| Local ranking at 24 | 24 | 2 | 13 | 9 | −11 | 0 / 38 / 10 |
| Allocation-matched local ranking at 24 | 24 | 2 | 13 | 9 | −11 | 0 / 38 / 10 |

RFC repaired one missing and two superfluous spaces at scorable coordinates. Scorable errors fell from 129 to 126. The two matched controls chose exactly the same coordinates, with no overlap with RFC's 24. The conditional net difference was +14. Only 3/24 RFC edits and 15/24 control edits were scorable. Giving each unscorable toggle a hypothetical binary outcome yields an RFC net of −18 to +24 versus copying and a paired difference of −16 to +44 versus either matched control. The conditional gate passed. Both full-edit intervals include a detrimental outcome. The 48 members share a historical source family, and these finite comparisons supply no multilingual or clean-document risk guarantee. [Net-count identity and bounds](AlignedGapNet.lean)

## What happened to the 21 edits without an anchor verdict?

We then froze a second endpoint on the same outputs, before computing their distances. Within each contiguous group of readable aligned columns, it measures ordinary unit-cost Levenshtein distance from the OCR output to the human transcription. A disagreement on a neighbouring letter no longer excludes a proposed space edit. Every one of the 24 RFC edits fell within a readable segment. The comparison covers 63,072 reference characters across the 48 files. [Registered endpoint](LEXINORM-READABLE-DISTANCE-PROTOCOL.md) · [Counts](lexinorm-icdar-readable-distance.json) · [Independent distance and segment recount](lexinorm-icdar-readable-distance-verification.json)

| Frozen policy | Distance to readable transcription (lower is better) | Reduction relative to copying | Members improved / tied / worsened |
| --- | ---: | ---: | --- |
| Copy | 13,351 | 0 | 0 / 48 / 0 |
| RFC, 24 edits | 13,360 | −9 | 4 / 35 / 9 |
| Either matched local control, 24 edits | 13,361 | −10 | 2 / 34 / 12 |
| Unrestricted local, 1,017 edits | 13,965 | −614 | 4 / 1 / 43 |

The 3 edits accepted as gains by the original anchor test each reduced distance by one when applied alone. Among the 21 outside that test, **3 reduced distance, 3 had no effect and 15 increased it**. In this replay the isolated net of −9 equalled the joint reduction computed from the actual edited strings. Equality need not hold when edits change the optimal alignment. Restricting the calculation to the 47 files without any unreadable gold marker also favoured copying: distances were 13,259 for copy, 13,269 for RFC and 13,268 for each matched local control. [Single-toggle proof](ReadableEditDistance.lean)

The readable-transcription gate **failed**. RFC beat either equal-issuance control by one distance unit overall, but copying beat RFC by nine. A one-character change in distance measures proximity to this transcription. It does not uniquely adjudicate the linguistically intended spacing in a passage with other OCR errors. The discrepancy between the two registered endpoints is large enough to change the deployment decision. Retain the incumbent. For the next policy comparison, predeclare a reference-blind way of identifying mixed-character corruption using the observed text, compare it at positive matched issuance, and retain a whole-readable-text endpoint alongside anchor accuracy.

## Can the words around a proposal identify safe edits?

We tested the input-only lexical check on the same 24 RFC proposals. All had two neighbouring fields on either side. The rule accepted 21 edits in 14 of the 48 members (two insertions and 19 deletions). All 21 were readable. It retained five of the six individually helpful edits, all three neutral edits and 13 of the 15 detrimental edits. Of the seven proposals with a letter disagreement at either original flank, only one was rejected. The other two rejections had matching flanks. This signal had limited discrimination among these proposed boundaries. [Frozen rule and comparator definitions](LEXINORM-CONTEXT-GUARD-PROTOCOL.md) · [Member counts](lexinorm-icdar-context-guard.json) · [Independent reconstruction](lexinorm-icdar-context-guard-verification.json)

| Policy | Edits | Joint character distance | Members improved / tied / worsened against copy |
| --- | ---: | ---: | --- |
| Copy | 0 | 13,351 | 0 / 48 / 0 |
| All RFC proposals | 24 | 13,360 | 4 / 35 / 9 |
| Four-neighbour lexical check | 21 | 13,359 | 3 / 38 / 7 |
| Native confidence at the same directional counts | 21 | 13,358 | 5 / 35 / 8 |
| Frozen hash ordering at the same directional counts | 21 | 13,361 | 3 / 36 / 9 |

The registered development gate **failed** on both the comparison with copy and the comparison with native confidence. The original anchor test still showed three gains and no losses, with 18 of the accepted edits outside its scope. Holding the two insertions and 19 deletions fixed gives exactly 1,540 possible subsets of the 24 proposals. The best distance was **13,357**, six above copying, and the worst was 13,363. Of these subsets, 665 had a smaller distance than the lexical check, 540 tied it and 335 had a larger distance. No choice at that directional budget improves this transcription. This is an exhaustive finite comparison on an exposed frame. [Exact distribution](lexinorm-context-frontier.json) · [Independent verification](lexinorm-context-frontier-verification.json)

**How much editing could this pool support?** This post hoc calculation allows either edit direction. Starting from all 24 edits, reversing one toggle can reduce the summed distance by at most one. The full policy was nine units worse than copying. Any strictly beneficial subset therefore had to omit at least ten edits and could issue at most **14**. The independent recount scored every one of the 84 within-file subsets and found that the joint effect equalled the sum of the isolated effects in every case. On these data the bound is attained: take all six helpful edits, the three neutral ones and any five of the 15 detrimental ones. Exactly **3,003** subsets of size 14 improve on copy, each by one unit. The largest feasible number of edits depends on this pool and the hidden references. A selector must still identify useful proposals from the observed input. [Single-step bound](ReadableEditDistance.lean) · [Budget corollary](ContextGuard.lean)

The registered rule was frozen at `9de8b5d` and both measurement routes at `4d2ba18`. With the environment and original artifacts specified below, replay the four commands into fresh files. Each independent verifier rejects a changed report. The direct calculation combines within-file joint costs. The second calculation tests additivity on all local subsets before using it to reconstruct the distribution. Its planted interaction requires a different counting route.

```text
python -B validation/icdar_context_guard.py --output OUT/guard.json
python -B validation/verify_icdar_context_guard.py --report OUT/guard.json --output OUT/guard-check.json
python -B validation/context_budget_frontier.py --guard OUT/guard.json --output OUT/frontier.json
python -B validation/verify_context_frontier.py --guard OUT/guard.json --frontier OUT/frontier.json --output OUT/frontier-check.json
```

## What a new source can establish

The BLN600 v2 archive checksum and a one-to-one metadata join establish 600 candidate OCR/transcription pairs. The prospective split reserves three newspaper families comprising 580 excerpts and 271 title/date groups. The other three families comprise 20 excerpts. Seven source labels reduce to six families after grouping a documented newspaper title change. The holdout has eight excerpts from one title and 360 from another. Report each family's result and define the weighting before evaluation. Opaque ICDAR filenames leave possible overlap of British Library issues and digitization ancestry unresolved. The OCR, human transcriptions and images within the BLN600 archive have remained sealed during this intake. [Frame, rights and lineage](LEXINORM-BLN600-FRAME.md)

Dong and Smith obtained additional OCR evidence by aligning reprinted passages across pages. They reported witnesses for 43% of transcribed Richmond newspaper lines and 64% of Text Creation Partnership book lines. On lines with multiple witnesses, their supervised model's RDD character error rate fell from 0.07199 with one input to 0.04210 with attention averaging. In the TCP comparison it fell from 0.04508 to 0.04072. The authors also describe a systematic long-s error shared across witnesses. A future LexiNorm test can distinguish the effects of retrieving the *same passage* from those of encountering a word elsewhere. It must measure witness availability before judging corrections and keep repeated editions in the same evaluation group. The cited results concern CER on those authors' corpora. Paper2Skill extracted the ten-page article, and this assessment checked printed pp. 2365, 2368 and 2369 against the original. The method has not been reproduced in LexiNorm. [Source and Table 2](https://aclanthology.org/P18-1220.pdf#page=3) · [Table 4 and shared error](https://aclanthology.org/P18-1220.pdf#page=7)

## Replay

The [publisher and anchor protocols](LEXINORM-VOTE-DIAGNOSIS-PROTOCOL.md) were frozen at `6bb954b`. The vote instrument was frozen at `c6099b3` and the natural OCR instruments at `e541922`. After the anchor recount, the [distance protocol](LEXINORM-READABLE-DISTANCE-PROTOCOL.md) was frozen at `7e88f48`, with its two distance implementations sealed at `03d2be1`. The distance implementations use bit-vector search and an independent banded dynamic program. A constructed example gives two individually neutral edits that jointly worsen distance.

With the previous dictionaries, source files, indexes and coordinate witnesses in their registered local paths, set `PYTHONPATH` to `src;validation` on Windows or `src:validation` on Unix and `PYTHONHASHSEED=0`. Use a fresh output directory. The readable-distance scripts accept the regenerated witness via `--private-witness`. They check its SHA-256 and the published prior report.

```text
python -B validation/diagnose_edition_votes.py --output OUT/votes.json
python -B validation/verify_edition_votes.py --diagnosis OUT/votes.json --output OUT/votes-check.json
python -B validation/icdar_endorsement.py --output OUT/anchors.json --private-output OUT/coordinates.json
python -B validation/verify_icdar_endorsement.py --report OUT/anchors.json --private-witness OUT/coordinates.json --output OUT/anchors-check.json
python -B validation/icdar_readable_distance.py --report OUT/anchors.json --verification OUT/anchors-check.json --private-witness OUT/coordinates.json --output OUT/distance.json
python -B validation/verify_icdar_readable_distance.py --report OUT/anchors.json --verification OUT/anchors-check.json --private-witness OUT/coordinates.json --readable OUT/distance.json --output OUT/distance-check.json
```
