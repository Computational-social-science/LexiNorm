# When the spelling is right and the person is wrong

On seven AjMC English training scans, a locator given only the two tokens on each side of an annotated entity found a unique interval for **70 of 231** mention records. It found no unique intervals on the assigned wrong pages. One wrong page admitted multiple intervals. The generic spelling checker repaired **0 of the 5** discrepancies among the localized readings and damaged **12 of the 65** readings that already matched. Printed evidence and a separate catalogue check also identify a namesake error in one of the source identity labels. These are three distinct results about location, surface fidelity and identity. [Registration](LEXINORM-ENTITY-SPAN-PROTOCOL.md) · [Locator counts](lexinorm-ajmc-span-location.json) · [Independent recount](lexinorm-ajmc-span-verification.json)

## Coverage and harm

The 231 records come from two books. Seventy-two had insufficient surrounding evidence under the registered tokenizer. Of the remaining 159, the correct page produced 70 unique intervals and 89 misses. The within-book wrong page produced one ambiguity and 158 misses. No occurrence was unique on both assignments. The same-page feasibility gate passed. A different wrong page or a larger search collection could produce additional coincidences. This experiment does not estimate the precision of all 70 locations.

| Annotated type | Mention records | Unique on correct page | Equal to manual reading | Different |
| --- | ---: | ---: | ---: | ---: |
| Person | 94 | 43 | 43 | 0 |
| Work | 61 | 14 | 10 | 4 |
| Citation scope | 67 | 10 | 9 | 1 |
| Location | 8 | 3 | 3 | 0 |
| Date | 1 | 0 | 0 | 0 |

For this diagnostic the checker received only the observed mention string and the historical dictionaries. Copying matched 65/70 references. The checker matched 53/70, with 12 exact surfaces damaged, four discrepancies left untouched and one changed to a third spelling. Nine damaged occurrences were person names. For example, it changed the already matching `Aeacus` to `Abacus`. Person-name repair recall is undefined on this located subset. The registered surface-benefit gate failed. Segmentation was supplied by the annotations, and none of these counts measures end-to-end entity detection or linking. [Checker counts and engine bindings](lexinorm-ajmc-entity-checker.json)

A sensitivity analysis collapsed records with the same scan, line and half-open character interval. The 70 records occupied 65 different intervals. All five repeated intervals agreed on OCR, manual reading and checker output. The checker damaged 10 of 61 initially matching intervals, repaired none of the four differing intervals, left three untouched and changed one to another incorrect string. Among person names, it damaged seven of 40 distinct correct intervals. Repeated annotations change the denominators and the estimated harm fraction. Neither unit provides independent draws from a population of works. [Physical-interval accounting](lexinorm-ajmc-physical-intervals.json)

## Four checks against print

These are the first changed and first matching provisional readings by the registered within-work ordering. The scans were checked with the readings visible. The table records the character offsets into each manual line (zero-based, half-open). A scan can support a printed spelling. A claim about the intended person requires additional contextual evidence.

| Scan and line | Interval | Observed → manual | Inspection |
| --- | --- | --- | --- |
| [Campbell 0035, line 8](https://github.com/AjaxMultiCommentary/GT-commentaries-OCR/blob/d2c4b09d12c2f73f804860938a7259317dca603c/data/cu31924087948174/GT-pairs/cu31924087948174_0035_8.png) | [10, 18) | Achilles → Achilles | The name is legible in a sentence also naming Hector. |
| [Campbell 0040, line 8](https://github.com/AjaxMultiCommentary/GT-commentaries-OCR/blob/d2c4b09d12c2f73f804860938a7259317dca603c/data/cu31924087948174/GT-pairs/cu31924087948174_0040_8.png) | [40, 52) | Opening quotation mark before Ὅπλων κρίσις → title without that mark | The Greek title and a mark at the initial capital are visible. The crop alone leaves the exact digital encoding of the mark uncertain. |
| [Jebb 0014, line 25](https://github.com/AjaxMultiCommentary/GT-commentaries-OCR/blob/d2c4b09d12c2f73f804860938a7259317dca603c/data/sophoclesplaysa05campgoog/GT-pairs/sophoclesplaysa05campgoog_0014_25.png) | [24, 33) | Sophocles → Sophocles | The name is legible. The training QID identifies a different tragic poet. |
| [Jebb 0014, line 13](https://github.com/AjaxMultiCommentary/GT-commentaries-OCR/blob/d2c4b09d12c2f73f804860938a7259317dca603c/data/sophoclesplaysa05campgoog/GT-pairs/sophoclesplaysa05campgoog_0014_13.png) | [15, 20) | //iad → Iliad | The print reads *Iliad*. The checker emitted `//had`. The released mapping also records the OCR form, the manual spelling and Q8275. |

In §1 of his introduction, Jebb discusses plays by the author of *Ajax*. The publisher's text contains the passage matching the printed line. The Perseus catalogue locates the play under author `tlg0011`. Wikidata Q7235 lists that author identifier and the work. The AjMC occurrence carries Q11950683, whose record identifies a later Hellenistic namesake. The spelling is correct and the supplied link is contradicted for this occurrence. Keep the original label in the historical record and use the two IDs as a documented case for checking wrong-person substitutions. A single detected conflict supplies no corpus-wide error rate. The publisher record is another representation of the same work; the catalogue identifies the work and author. [Jebb's introduction](https://doi.org/10.1017/CBO9780511696008.004) · [Perseus catalogue](https://atlas.perseus.tufts.edu/library/urn:cts:greekLit:tlg0011.tlg003/) · [Author record, frozen revision](https://www.wikidata.org/w/index.php?title=Q7235&oldid=2576377686) · [Annotated namesake, frozen revision](https://www.wikidata.org/w/index.php?title=Q11950683&oldid=2505064055)

## What the other reference establishes

AjMC-NE was annotated on Tesseract OCR in INCEpTION. Romanello and Najem-Meyer report manual transcriptions for OCR-affected entity mentions, a qualified linking protocol, and double annotation of a 22-page subset. GT4HistComment began from Kraken-based OCR, then used manual correction in Lace and a further image check of the transcribed lines. The pipelines differ, but share source volumes and scans. Annotator independence for these occurrences is unknown. The directed Paper2Skill check covered the relevant passages on printed pp. 2–5 and publication metadata on p. 7; this was a source review, with no reproduction of the paper's experiments. [Data paper](https://doi.org/10.5334/johd.150) · [Line-transcription method](https://github.com/AjaxMultiCommentary/GT-commentaries-OCR/blob/d2c4b09d12c2f73f804860938a7259317dca603c/README.md)

The separate 118-row correction table had 117 distinct observed strings. Among the five discrepant mention records, one matched both strings and one explicit QID. Two had no observed key and two had a key with a different target. Among the 65 matching records, 64 had no observed key and one had another target. This table pools train and development; the single agreement corroborates a reading within the source family. Printed occurrence and identity evidence are still needed. [Cross-source table check](lexinorm-ajmc-mapping.json)

## Where person-name references are lost

A follow-up registered after the primary analysis examined all 94 person mentions. Four records had an exact observed key and an unambiguous, changed target with the same explicit identity in the pooled table. Of the other 90, 89 lacked an observed key and one lacked a single source ID. Only one of the four leads had a unique interval under the registered locator. Its manual reading disagreed with the proposed expansion. One lead had insufficient context, and the two remaining leads came from different annotations of the same page. This is a diagnostic of how the evaluation sample was selected. [Registration](LEXINORM-ENTITY-SPAN-PROTOCOL.md#follow-up-on-missing-person-name-positives) · [Counts and occurrence locators](lexinorm-ajmc-person-attrition.json)

### Printed checks of all four leads

We inspected the OCR context, manual line and original scan for each pooled lead after seeing its proposed target. All four records were accounted for across three printed occurrences. The table uses zero-based, half-open offsets into the manual lines. These case checks explain how names went missing from the registered sample. They provide no blind estimate of repair performance.

| Training document / mention | Exact manual interval | Printed evidence and consequence |
| --- | --- | --- |
| 6 / 8 | [cu31924087948174_0035_2](https://github.com/AjaxMultiCommentary/GT-commentaries-OCR/blob/d2c4b09d12c2f73f804860938a7259317dca603c/data/cu31924087948174/GT-pairs/cu31924087948174_0035_2.png), [20,25) | OCR and print agree on `Pind.` before `Isthm. 3. 59`. The pooled target `Pind. Ol. 10. 99` identifies another ode and introduces text outside the observed author span. Both records name Q134929. |
| 19 / 6 | [sophoclesplaysa05campgoog_0050_30](https://github.com/AjaxMultiCommentary/GT-commentaries-OCR/blob/d2c4b09d12c2f73f804860938a7259317dca603c/data/sophoclesplaysa05campgoog/GT-pairs/sophoclesplaysa05campgoog_0050_30.png), [0,6) | OCR reads `Pinder`. Print reads `Pindar`, followed by a description of the poet. Adjacent OCR punctuation left too little qualifying context. |
| 54 / 19 and 55 / 19 | [sophoclesplaysa05campgoog_0146_50](https://github.com/AjaxMultiCommentary/GT-commentaries-OCR/blob/d2c4b09d12c2f73f804860938a7259317dca603c/data/sophoclesplaysa05campgoog/GT-pairs/sophoclesplaysa05campgoog_0146_50.png), [0,4) | OCR reads `Fer.` where the print reads `Ter.` before `Adelph.`. The left anchor lies outside the printed line. Two training records repeat this occurrence. |

Both confirmed spelling errors are at line starts. They support testing a locator that can use context across printed lines, with wrong-page and ambiguous-match controls. The valid Pindar abbreviation supplies a counterexample to turning a pooled spelling and an agreeing authority ID into an occurrence-specific repair. Hold all three examples out of any new claim of blind positive performance.

## Replay

The study design was committed at `d222e7c` and its first instruments at `f0de275`. The mapping parser stopped before scoring when it encountered Wikidata URLs; the documented format amendment was frozen at `6230b4e`. The person-name diagnosis and its constructed controls were frozen at `b819de8`. Public evidence includes counts, occurrence locators and digests, selected readings and two attributed line images. To replay, use the pinned training TSV and tree from the [source inventory](LEXINORM-ENTITY-REFERENCE-SOURCE.md), the historical dictionaries in `.local-data/` and a new writable `OUT` directory. Save the pinned training TSV, recursive tree and correction table in `.local-data/ajmc-source/` as `ajmc-v0.4-train-en.tsv`, `gt-tree.json` and `correction-en.tsv`. For the commands below, install the repository and its frozen dependencies in Python 3.14.2, or replace `python` with `uv run --python 3.14.2 --no-project --with . --with symspellpy==6.9.0 --with editdistpy==0.1.6 python`. [Released correction table](https://github.com/AjaxMultiCommentary/AjMC-NE-corpus/blob/c78ba8f8efe0ebf4656cdd98505477d392951c3d/data/release/v0.4/ajmc-entity-ocr-correction-en.tsv)

```text
python -B validation/fetch_ajmc_lines.py
python -B validation/ajmc_span_locator.py --output OUT/location.json --private-output OUT/ledger.json
python -B validation/verify_ajmc_span_locator.py --data-dir .local-data/ajmc-source --report OUT/location.json --output OUT/verification.json
python -B validation/ajmc_entity_checker.py --locator OUT/location.json --verification OUT/verification.json --private OUT/ledger.json --output OUT/checker.json
python -B validation/ajmc_mapping_check.py --mapping .local-data/ajmc-source/correction-en.tsv --private OUT/ledger.json --report OUT/location.json --verification OUT/verification.json --output OUT/mapping.json
python -B validation/ajmc_person_attrition.py --mapping .local-data/ajmc-source/correction-en.tsv --private OUT/ledger.json --report OUT/location.json --verification OUT/verification.json --output OUT/person-attrition.json
python -B validation/ajmc_physical_intervals.py --locator OUT/location.json --verification OUT/verification.json --private OUT/ledger.json --output OUT/intervals.json
```
