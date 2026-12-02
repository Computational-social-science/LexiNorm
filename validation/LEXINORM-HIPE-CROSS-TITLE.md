# Can the default checker repair a printed name on a new newspaper title?

The first two Gazette articles supplied one correctly transcribed signature sequence and no erroneous person spans. The checker altered that clean sequence. This prospective study reserves two other publication titles in the frozen English HIPE development release. Its purpose is to obtain a denominator for natural errors and to compare preservation with repair on the same supplied spans. English-language newspaper development items are the sampling frame. The result applies to the reserved occurrences; neither titles nor mentions are a random sample. [Gazette baseline](LEXINORM-HIPE-ISSUE-LINK.md) · [HIPE release](https://github.com/hipe-eval/HIPE-2022-data/blob/147f5bc3c7fb7e5c6b024a9ffd6503cd019fb9ea/data/v2.1/hipe2020/en/HIPE-2022-v2.1-hipe2020-dev-en.tsv)

## Selection before reading names

Use pinned Git blob `374234193af3e4583c1ad18ed25c52dfbd07633a`. In release order, reserve the first two distinct Library of Congress newspaper title identifiers other than `sn83030483`. Within each reserved title take its first item with at least three literal coarse person annotations. Retain an empty title if none qualifies. Keep the first eight annotated person occurrences per selected item, or all if fewer. Include partials, repeated persons and single-token names in intake. Identify the source row range by ordinal. Only the document identifier and coarse BIO labels enter this selection. Publish the title and item census and the count omitted by the cap. No substitutions are allowed if a scan or reading proves difficult.

Acquire edition 1 for a date/edition-a item and all scans and OCR texts in its archival issue manifest. A different edition code requires its own evidenced mapping. Link each item against **all** issue pages using the five-token fingerprint rule from the Gazette experiment. A unique page needs at least three blocks exclusive to it and zero exclusive blocks on every other page. Preserve missing, conflicting and insufficient page results. No article-level page match gives permission to infer the reading of an individual name. Freeze the selected items and linked page hashes before reading the marked spans. Keep the original issue URL, physical page, native image digest and coordinates.

## Print, measurement and controls

Two computational readers work separately with the original image, OCR article context and supplied annotation boundaries. Keep system predictions, pooled name variants, authority IDs and the other reading hidden. For each occurrence record a native bounding region and visible print characters. Preserve case and internal punctuation; map long s to s. Exclude punctuation outside the annotated span. Record a partial, illegible or ambiguous boundary explicitly. Bind two matching readings to the same image and occurrence, with intersecting boxes covering at least half the smaller box. Repeated nearby names require checking the surrounding words. An annotation that could comprise several signatories can support a surface comparison if boundaries are clear, while individual identity stays unresolved. Record zero rows as an empty stratum. A page with no verified link contributes its entire capped sample to missingness. Count occurrences per title and distinguish repeated observations when examining spread.

The **acquisition** prediction is that the capped frame yields at least one independently agreed person span with naturally incorrect OCR, and at least one agreed clean span. Report observed clean, noisy and unscored counts by title. **Checker** success requires at least one exact repair and zero changes to clean spans, across the capped frame with all readings resolved. Any observed clean harm falsifies the preservation criterion. With complete evidence and at least one noisy span, zero repairs falsifies the repair criterion. Otherwise an empty noisy denominator or unresolved opportunity leaves a positive claim indeterminate. Publish results for a protected supplied span and exact copying alongside the default checker with the frozen historical dictionaries. Perfect protection on a supplied span returns the input. This control quantifies the price of that choice on genuinely incorrect OCR. End-to-end detection and authority identity require separate references.

Report the paired change in exact spans over copying as repairs minus clean harms. With *u* unscored mentions, the total paired change lies between the observed difference minus *u* and the observed difference plus *u*. An unscored span can add at most one gain or loss; no independence assumption is needed for this finite-sample bound. Report conditional repair and harm as undefined when their denominators are zero. Controls for the instruments include wrong pages, missing scans, a repeated name at a different occurrence, a deliberately wrong reader and a clean-plus-noisy pair where protection and editing differ. The stopping point is the two reserved titles and their capped person spans, including failures. Any enrichment based on the readings would be a new development comparison. [Formal bounds and page uniqueness](EntityLocation.lean)

## Reserved pages

The release contains 80 items. Five have the baseline Gazette identifier and the remaining records represent 13 serial identifiers. An independent selection by document headers and begin-person counts reproduced the two registered items. Each person count was below or equal to the cap. The earlier *Gazette of the United-States* had LCCN `sn83030483`. The Philadelphia title below has a distinct LCCN but a similar title. Catalogue history must be checked before treating these as independent publication lineages. Preserve the selected article regardless. Against all four OCR pages in each issue, an independent exact-block census produced the following sealed inputs for the two readers.

| HIPE article | Source page | Capped persons | Exclusive blocks on this page / eligible | Source image SHA-256 |
| --- | --- | ---: | ---: | --- |
| `sn84026272-1800-07-26-a-i0003` | [Philadelphia, 26 July 1800, p. 3](https://www.loc.gov/resource/sn84026272/1800-07-26/ed-1/?sp=3) | 4 | 12/24 | `d307a3b8ef2bbd6660a53146b5678d83dc8ff076b4f108733e46d74fe5fae9e0` |
| `sn82014385-1810-01-17-a-i0004` | [Wilmington, 17 January 1810, p. 4](https://www.loc.gov/resource/sn82014385/1810-01-17/ed-1/?sp=4) | 8 | 16/31 | `164497d826904c4fdbc056f4aee3e5676e52c47dcd9b0eec65092409590a3b9a` |

The remaining blocks in each issue were absent from all four page OCRs. No block matched multiple pages or any other page. Page-OCR SHA-256 values were `3e2984ff665ba55a41dcbfe5c4dd596c87113ed089a1d0f79e82dcd1fcdb0726` and `257d500385ca10725848af2fe06d7be9b8214be9a8791a375642a82261131a2b` respectively. Positive linkage only identifies the page on which to read.


### Which publication is genuinely new?

The Library of Congress records five successive title changes between the 1790 and 1800 Gazettes. Every transition appears in the earlier record's successor field and the later record's predecessor field. The Philadelphia case is a new issue of a continuing serial lineage. The Wilmington *Delaware Gazette* lists a different predecessor, the *Museum of Delaware & General Advertiser*. Only Wilmington adds a publication lineage beyond the earlier pilot. The study retains both selections and reports outcomes by title. Both use the same HIPE annotation pipeline and archival provider. [Catalogue chain and individual record URLs](hipe-cross-title/lineage.json) · [Delaware catalogue](https://www.loc.gov/item/sn82014385/)

The newer CLEF HIPE 2026 person–place release documents its derivation of Domain A from HIPE-2022 newspaper entities and links. Reuse of those links could support candidate retrieval but would duplicate annotation evidence if used to validate an identity on the same article. The 2026 OCR competition instead evaluates correction on longer text units. It can support evaluation of text fidelity; it supplies a different unit from a verified person occurrence. [CLEF release and lineage](https://github.com/hipe-eval/HIPE-2026-data#data) · [ICDAR task and data](https://hipe-eval.github.io/HIPE-OCRepair-2026/tasks)

## Secondary test of reading at a supplied location

After both full-page packets were sealed, inspection found an occurrence where the two readers reported the same surname at disjoint coordinates. The second reader also recorded unread locations. Before scoring the checker or obtaining any third reading, register the following diagnostic on **all twelve** frozen reader-A rectangles. A new reader will receive only the twelve native pixel crops, in opaque randomized order, plus two planted controls. No article OCR, names, previous readings, source identities, coordinates or policy predictions are provided. Ask for the complete visible surface, including visible internal punctuation and case. A blank or clipped/illegible string is explicitly unscored. The two controls require exact transcription of a clean planted string and abstention on a blank. Fix the crops and their list before transcription. Count exact agreement with A at the supplied rectangle. For any new agreements, use the same surface outcomes as above and publish differences from the full-page comparison. Any mismatch, failed control or unclear boundary precludes a new confirmed reading for that occurrence. This post hoc diagnostic can qualify legibility at an A-selected location. It cannot validate A's original localization independently, supersede the two-reader primary result, or estimate locator performance on unseen pages.

## Full-page results

The two computational readers agreed on both text and location for four of the twelve marked occurrences. Each agreed reading was already correct in the HIPE input. Three other transcriptions disagreed about case, spacing or the end of the supplied span. In one further case both readers transcribed *Berthier* but their rectangles did not overlap. Four Wilmington signatures were located by only one reader. The eight unscored cases remain in the denominator. Reader B submitted a zero rectangle for each of its four unresolved records; the scorer input encodes each such rectangle as null. Both the submitted and normalized packet are preserved, with identical readings and statuses. These readers worked separately on shared images and used archival OCR to navigate. The print interpretation can therefore have shared errors. [Frozen frame and item counts](hipe-cross-title/frame.json) · [Wilmington submitted packet](hipe-cross-title/sn82014385-1810-01-17-a-i0004-reader-B-submitted.json) · [Paired outputs and eligibility](lexinorm-hipe-cross-title-results.json)

| Publication and issue | Presented | Agreed clean | Agreed noisy | Unscored | Clean readings changed by default |
| --- | ---: | ---: | ---: | ---: | ---: |
| Philadelphia, July 1800 | 4 | 1 | 0 | 3 | 1 |
| Wilmington, January 1810 | 8 | 3 | 0 | 5 | 1 |

The default checker changed *Melas* to *Meals* in the military dispatch and the first *Mr. Bigelow* to *Mr. Below* in the school notice. The two other resolved occurrences were retained. Copying and protecting the supplied span retained all four. The clean-preservation criterion **failed**. The acquisition gate was **indeterminate** because the full-page protocol established no erroneous reading, leaving repair recall undefined. The observed paired change was −2 exact spans. The registered full-frame bound is [−10, +6]. The checker copied four of the eight unscored spans exactly, so their paired contribution is zero whatever the print says. Restricting possible gains or losses to the four changed, unscored inputs narrows the bound to [−6, +2]. These are bounds over the twelve selected occurrences, not uncertainty intervals for future newspapers.

An independent archival search into the Philadelphia dispatch points to Louis-Alexandre Berthier. The April 1800 correspondence, the Dijon command and the BnF identity record help distinguish him from another officer with the same surname. This evidence supports a contextual referent on one selected case; it does not settle the reported May engagement. The default spelling output for the OCR input `Berthicr` was `Benthic`. It carried no authority identifier. [Original correspondence and namesake check](LEXINORM-HIPE-AUTHORITY-LEAD.md)

## What changes when the location is supplied?

A third computational reader received fourteen opaque images without OCR, article text, coordinates or other readings. It transcribed the planted text exactly and abstained on the blank. Its transcriptions matched the first reader on all twelve original crops, including case, spacing and punctuation. The twelve decoded pixel arrays were independently compared with the registered rectangles extracted from the original issue images. All matched. This isolates character recognition conditional on the supplied rectangles. Their selection and boundaries still come from reader A. [Blinded crops](hipe-cross-title/crops.zip) · [Crop-to-original map](hipe-cross-title/crop-frame.json) · [Third reader](hipe-cross-title/reader-C.json)

| Given the frozen location | Clean OCR | Naturally wrong OCR | Exact repairs by default | Clean spans changed by default |
| --- | ---: | ---: | ---: | ---: |
| Philadelphia | 3 | 1 | 0 | 2 |
| Wilmington | 6 | 2 | 0 | 3 |
| Both selected items | 9 | 3 | 0 | 5 |

The three naturally incorrect OCR strings were `Berthicr` for the printed *Berthier*, `EBENK 7 AK A. SMITH` for *EBENEZER A. SMITH*, and `WILLIAM rUTCE` for *WILLIAM PRYCE*. The checker changed the first to `Benthic` and copied the other two. On the same printed board list it changed the already correct *JOHN RUMSEY* to *JOHN RAMSEY*. Across the twelve supplied locations, the default checker consequently retained four exact spans, compared with nine for copying or protecting the supplied spans. The repeated *Mr. Bigelow* accounts for two separate harmed occurrences of one person spelling. Reported harm of 5/9 is descriptive of these nine clean occurrences. [Paired primary and secondary results](lexinorm-hipe-crop-results.json) · [Original Wilmington page](https://www.loc.gov/resource/sn82014385/1810-01-17/ed-1/?sp=4)

![Four printed signatures in the Wilmington notice](figures/gazette/1810-01-17-board.png)

The design isolates two decisions for the next experiment. A document-level system must first find the right occurrence and its boundaries. Given a location, a repair system must distinguish a valid unfamiliar name from a corrupted one, and must abstain if support for an identity or spelling is insufficient. Compare retrieval, protection and copying on sealed source families using both document-level and supplied-location inputs. Count candidates rejected for ambiguity and every issued authority ID. The three exposed damaged strings can serve as regression cases. Confirmation requires fresh persons and publication lineages.

## Replay

The experiment was registered at `4727eb5`, the original scans were frozen at `3bdabb1`, and the blind crop frame and two full-page readings were sealed at `e14f3e6`. Use the pinned English TSV linked above and the historical dictionary inputs described in the [software replay](LEXINORM-SOFTWARE-CONTEXT-RESULTS.md). The [archived issue manifests](hipe-cross-title/issue-manifests.zip) preserve the exact JSON bytes used for the linkage digests. Extract them into a local directory with one subdirectory per item. For each page recorded in its published link file, download its `ocr_url` JSON to `<page>.json` in that item's directory. Download the selected `image_url` to `native-<page>.jp2`. The following PowerShell commands use the study's default local paths and an existing empty output directory `OUT`.

```powershell
$records = 'validation/hipe-cross-title'
$source = '.local-data/hipe-cross-title'
$tsv = '.local-data/hipe-1790-03-03/hipe-dev.tsv'
$items = @('sn84026272-1800-07-26-a-i0003', 'sn82014385-1810-01-17-a-i0004')
python -B validation/hipe_title_frame.py --tsv $tsv --frame --output OUT/frame.json
$evidence = @()
foreach ($item in $items) {
    python -B validation/hipe_title_frame.py --tsv $tsv --item $item --page-dir "$source/$item" --output "OUT/$item-link.json"
    $page = (Get-Content -Raw "OUT/$item-link.json" | ConvertFrom-Json).candidate_page
    $evidence += @('--link', "OUT/$item-link.json", '--reference', "$records/$item-reader-A.json", '--reference', "$records/$item-reader-B.json", '--image', "$item=$source/$item/native-$page.jp2")
}
uv run --python 3.14.2 --no-project --with . --with symspellpy==6.9.0 --with editdistpy==0.1.6 python -B validation/hipe_cross_title_surface.py --tsv $tsv --frame OUT/frame.json @evidence --data-dir .local-data --output OUT/primary.json
python -B validation/hipe_blind_crops.py --directory $records --predictions OUT/primary.json --reader "$records/reader-C.json" --pack "$records/crops.zip" --output OUT/crops.json
```
