# A matching line can still give the wrong name boundary

In the previously unscored AjMC development page, all nine annotated person mentions agreed with print. The original locator returned three of their exact physical intervals. Searching with right context at the start of a numbered crop raised that count to four. Requiring a match to the preceding numbered crop returned it to three. None of the three arms issued a wrong person interval on this page. No damaged person name was present in this independent reading, so noisy-name recall has a zero denominator. A separate training regression recovered the exact boundaries of two exposed OCR errors. [Frozen page reference](lexinorm-ajmc-dev-person-reference.json) · [Coordinate check](lexinorm-ajmc-dev-coordinate-check.json)

## Which evidence survives a change of page?

The acquisition frame contained all 14 English development pages. Campbell 0083 was the only page absent from the entire 59-page training set that also had manual image/transcription pairs. It contributed 57 numbered crops. Its wrong-page control was Campbell 0063. The study retained the seven earlier training pages and their pre-existing within-book controls for a separate regression. The page-disjoint comparison shares a book and annotation pipeline with training. [Inventory](lexinorm-ajmc-dev-pages.json) · [Protocol](LEXINORM-ENTITY-CONTEXT-PROTOCOL.md)

| Frame and count | Same-line baseline | Add preceding numbered crop and right context | Add right context alone |
| --- | ---: | ---: | ---: |
| Training, unique on correct page (231 mentions) | 70 | 73 | 106 |
| Training, unique on wrong page | 0 | 0 | 0 |
| Training, provisional readings differing from OCR | 5 | 7 | 39 |
| Development, unique on correct page (29 mentions) | 5 | 5 | 7 |
| Development, unique on wrong page | 0 | 0 | 0 |
| Development, exact person interval by independent reading (9 people mentions) | 3 | 3 | 4 |

For the last row, two readers using the same string can still point to different occurrences. The independent comparison required the exact line identifier and both half-open character offsets. All nine person mentions, including repeated *Ajax* and *Tecmessa*, were read from print before scoring. The remaining six, six and five decisions respectively were abstentions. On the new page no method acquired a new erroneous person interval. The prespecified acquisition gate failed, and an incremental benefit from the preceding crop was unsupported. The observed absence of wrong-page hits supplies no estimate of exact-boundary precision. [All mention outcomes](lexinorm-ajmc-context.json) · [Registered decisions](lexinorm-ajmc-context-review.json)

## Why does a unique match overstate usable evidence?

All nine originally selected training review intervals from the two extensions matched the correct right edge and included unrelated words to the left. The preceding-crop arm selected *the Eumenides*. The annotated mention occupies only *Eumenides*. Similarly, the right-only arm located *of Ajax* for *Ajax*. The first review covered one of one discrepant person interval from the preceding-crop arm and the first eight of twelve from the right-only arm. Separately, the right-only arm returned the correct intervals for the two known training errors, *Pinder* → *Pindar* and *Fer.* → *Ter.*. These exposed regressions were beyond that arm's capped review. [Reviewed intervals and source bindings](lexinorm-ajmc-context-review.json) · [Original printed line for Eumenides](https://github.com/AjaxMultiCommentary/GT-commentaries-OCR/blob/d2c4b09d12c2f73f804860938a7259317dca603c/data/sophoclesplaysa05campgoog/GT-pairs/sophoclesplaysa05campgoog_0050_19.png)

Exact pixel alignment of the numbered training crops against the originals showed why the additional left-context test missed both previously verified line-initial errors. Nine printed lines intervene between consecutive numbered crops immediately before *Pindar*, and one before *Ter.*. Thus a previous crop can omit precisely the context that would identify the span. Some development crops also contain two columns of text. [Geometry with page and crop witnesses](LEXINORM-ENTITY-LINE-ORDER.md)

## Is left context needed to recover the start?

After the initial review we registered a secondary analysis. It covered all 15 newly issued right-only training person records, including initially matching readings, across 13 distinct printed occurrences. Eleven yielded a clean OCR name and two a damaged one. Every printed person interval in this selection contains just one text-bearing token, sometimes followed by a period. The three policies receive identical proposed intervals and can change only their starts. The context rule removes the longest prefix exactly repeated at the end of the OCR text preceding the hidden mention. The last-word control retains the final text-bearing token and any trailing period. [Registration](LEXINORM-ENTITY-BOUNDARY-PROTOCOL.md) · [Complete training reference](lexinorm-ajmc-right-person-reference.json)

| Correct physical interval | Preserve original boundary | Trim using left context | Take last word |
| --- | ---: | ---: | ---: |
| Training, correct OCR spelling (11) | 1 | 6 | 11 |
| Training, genuinely damaged OCR spelling (2) | 2 | 2 | 2 |
| Training, combined (13) | 3 | 8 | 13 |
| Development, all nine independent person witnesses | 4 | 4 | 4 |

Left-context trimming retained the three already correct training intervals and fixed five starts. Its two natural spelling discrepancies were already localized exactly before trimming. Its regression gate passed. The specific claim that left context improved upon the last-word control failed. Five starts remained incorrect under the context rule, including *Odysseus* and *Hesychius*. Both refinements kept the same four correct developmental intervals and abstained on five. The single-token reference set gives the last-word control a structural advantage. A multiword name with an earlier true start cannot be fully recovered by retaining its last token alone. These experiments measure acquisition of printed reference spans. They do not evaluate an operational corrector or authority linker. [Paired coordinates and gates](lexinorm-ajmc-boundary-results.json) · [Formal endpoint conditions](EntityLocation.lean)

## A multiword check in another source

A subsequent historical newspaper comparison tested the single-token shortcut in a different setting. The 31 March Gazette contains one multiword signature sequence tagged as a person. When given those annotation boundaries, taking the final token reduced the print-matching OCR to `Rebian`. The original checker also damaged the sequence. Because boundaries were supplied, this establishes the cost of applying the shortcut to this span and leaves document-level detection and individual identity unmeasured. [Paired outputs and original print](LEXINORM-HIPE-ISSUE-LINK.md#what-did-the-press-actually-print)

## Replay

The initial design was frozen at `e193ef8`, its instruments and page-reading plan at `b9eaab5`, and the blind development reference at `c2ceaa7`. The secondary regression was registered at `c79a105` and its complete training reference and instruments frozen at `301a8ca`. Place the earlier training file, tree and lines in the [registered source layout](LEXINORM-ENTITY-SPAN-RESULTS.md#replay), together with the [fixed development file](https://github.com/AjaxMultiCommentary/AjMC-NE-corpus/blob/c78ba8f8efe0ebf4656cdd98505477d392951c3d/data/release/v0.4/ajmc-v0.4-dev-en.tsv). Run from the repository root with a fresh output directory named `OUT`. The raw text ledger is local. All reported decisions can be recomputed from it and the public print judgments.

```text
python -B validation/ajmc_context_sources.py --fetch-lines
python -B validation/ajmc_context_study.py --output OUT/context.json --private-output OUT/ledger.json
python -B validation/ajmc_context_review.py --report OUT/context.json --private OUT/ledger.json --reviews validation/lexinorm-ajmc-context-review.json --output OUT/review.json
python -B validation/ajmc_dev_coordinate_check.py --report OUT/context.json --private OUT/ledger.json --reference validation/lexinorm-ajmc-dev-person-reference.json --output OUT/coordinates.json
python -B validation/ajmc_boundary_study.py --context OUT/context.json --private OUT/ledger.json --train-reference validation/lexinorm-ajmc-right-person-reference.json --dev-reference validation/lexinorm-ajmc-dev-person-reference.json --data-dir .local-data/ajmc-source --output OUT/boundaries.json
```
