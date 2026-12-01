# RFC standards prose did not cover either known erroneous split

**Development result, 1 December 2026: FAIL.** Replacing the Django and Kubernetes documentation with the published RFCs in a fixed number range prevented 0 of 2 known erroneous splits while retaining all 7 previously exact splits. The predeclared threshold required at least one prevented error. Both procedures ran to completion. The separate prospective boundary study remains indeterminate. [Preregistered comparison](LEXINORM-RFC-CONTEXT-PROTOCOL.md) · [Verified result](lexinorm-rfc-context-results.json) · [Prospective intake](lexinorm-paired-intake-status.json)

| Exposed development measure | Django and Kubernetes | RFC Editor |
| --- | ---: | ---: |
| Distinct normalized documents | 164 | 990 |
| Known false splits prevented | 0/2 | 0/2 |
| Previous exact splits retained | 7/7 | 7/7 |
| Eligible proposals vetoed, across both input sides | 0/20 | 0/20 |
| Exact whole-window repairs | 23/72 | 23/72 |
| Reference-corrected windows altered | 18/72 | 18/72 |

Both corpus-conditioned arms produced the same exactness and clean-change flags as the unique-cut baseline on every pair. The independent check matched the identity, source side, span and proposed words for all 20 eligible proposals in order. It verified 64 document-frequency cells across 52 distinct anchored sequences and independently rescored the 72 reference pairs. All seven previously exact repairs yielded a structural proposal on their erroneous input. None was vetoed. When the veto never fires, retaining seven repairs provides no evidence about its safety when active. [First comparison](LEXINORM-CONTEXT-DEVELOPMENT.md) · [Independent check](verify_rfc_comparison.py)

## Where evidence ran out

The two exposed closed forms were `backported` and `transcompiler`. The first had a usable left neighbor and the second had both neighbors. Each closed word occurred in 0/990 extracted documents. Every available anchored count was zero for both the closed and open spellings. The frozen document-frequency rule therefore had no opportunity to protect either term. As a post hoc extraction check, a case-insensitive whole-word search also found 0/990 for each term in the complete UTF-8 RFC originals, including lines discarded by the extractor. The result identifies a coverage failure on these forms. It leaves the discrimination between attested competing spellings untested. [Per-case counts](lexinorm-rfc-context-results.json) · [Document-frequency bounds](CompoundProtection.lean)

Two external usage checks after scoring locate the closed spellings in software-release and programming-language prose. These targeted lookups identify relevant genres for a future collection; using their hits as independent test evidence would select on the desired answer. [Linux Backports documentation](https://www.kernel.org/doc/projects/backports/documentation/backports/hacking.html) · [Rozière et al., *Unsupervised Translation of Programming Languages*](https://ai.meta.com/research/publications/unsupervised-translation-of-programming-languages/)

## Source integrity and scope

Of 1,000 consecutive RFC numbers, ten were explicitly unissued. All 990 published texts were retrieved and all yielded prose. The raw inputs totalled 57,699,076 bytes. The extracted JSONL was 22,357,363 bytes. Its 990 normalized documents were distinct. Two offline extractions and two SQLite builds with different Python hash seeds reproduced the corresponding bytes. The per-RFC manifest contains the authoritative URL, size and SHA-256. It fingerprints the relevant index range so later RFC publications outside the range leave the study reproducible. [Frozen inputs](lexinorm-rfc-context-freeze.json) · [Public source manifest](lexinorm-rfc-source-manifest.json)

Before scoring, a scan of all 144 erroneous and corrected historical sides found no whole-window match in the extracted RFCs after punctuation removal and across physical line wraps. It cannot detect all shorter quotations, paraphrases or material shared with other sources. The smaller documentation corpus and the RFC collection differ in genre, scale and extraction. All reported case contrasts are descriptive for fixed, previously exposed windows.

The separately reserved ACL OCR development partition contains 500 aligned sequences from 478 source files. The authors manually corrected material from scanned scientific publications. The released spacing reference preserves all non-space characters of its paired OCR input on all 500 rows. Future outcomes should retain the source-file groups. This assessment has not been scored with LexiNorm and has a different error source from the prospective GitHub study. [Reservation and file digests](lexinorm-acl-development-reservation.json) · [Authors’ methods, §4.1](https://aclanthology.org/2021.conll-1.22/)

## Replay

The plan was committed at `28c3646`. The inputs, scorer and extractor were frozen before scoring at `f0f28f5`. Use Python 3.14.2 with SymSpellPy 6.9.0 and editdistpy 0.1.6. Start from the repository root. Supply the historical dictionaries and previously exposed boundary reference, plus the first corpus's trace with SHA-256 `9a783bb82a40cfc46494f8b6fa5c672420a6692e67fe102886a03534c9cde8e4` as recorded in the first report. Use fresh private output paths. [First replay commands](LEXINORM-CONTEXT-DEVELOPMENT.md) · [RFC distribution](https://www.rfc-editor.org/series/rfc-download/)

```bash
set -eu
export PYTHONPATH=src PYTHONHASHSEED=0
mkdir -p "$WORK/texts"
curl -fLo "$WORK/rfc-index.xml" https://www.rfc-editor.org/rfc-index.xml
python validation/lexinorm_rfc_corpus.py --index "$WORK/rfc-index.xml" inventory --output "$WORK/selected-files.txt"
rsync --files-from="$WORK/selected-files.txt" rsync.rfc-editor.org::rfcs-text-only/ "$WORK/texts/"
python validation/lexinorm_rfc_corpus.py --index "$WORK/rfc-index.xml" build --texts "$WORK/texts" --output-dir "$WORK"
python scripts/build_boundary_context.py --corpus "$WORK/corpus.jsonl" --output "$WORK/context.sqlite3"
freeze=validation/lexinorm-rfc-context-freeze.json
python validation/verify_rfc_comparison.py overlap --freeze "$freeze" --reference "$REFERENCE" --corpus "$WORK/corpus.jsonl" > "$WORK/overlap.json"
status=0
python validation/lexinorm_rfc_context.py --freeze "$freeze" --plan validation/LEXINORM-RFC-CONTEXT-PROTOCOL.md --corpus "$WORK/corpus.jsonl" --corpus-provenance "$WORK/provenance.json" --context-index "$WORK/context.sqlite3" --data-dir "$DICTIONARIES" --reference "$REFERENCE" --trace "$WORK/trace.json" > "$WORK/raw.json" || status=$?
test "$status" -le 1 || exit "$status"
python validation/verify_rfc_comparison.py verify --freeze "$freeze" --reference "$REFERENCE" --corpus "$WORK/corpus.jsonl" --prior-trace "$FIRST_TRACE" --trace "$WORK/trace.json" --result "$WORK/raw.json" --overlap "$WORK/overlap.json"
```

The replay returns 1 for this developmental failure. The independent verification returns 0. The public result omits the historical text; recreating the replay requires access to the pinned historical references and dictionary inputs.
