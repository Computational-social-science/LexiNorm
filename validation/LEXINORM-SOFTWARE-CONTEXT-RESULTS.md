# Software terminology coverage and OCR transfer

Both guards met the predeclared threshold on the exposed technical windows. Each prevented one of two known false splits and kept all seven prior exact split repairs. Both produced the same outputs as unique cut on the separate ACL OCR assessment, where the unchanged input was exact more often than any checker arm. The prospective human-adjudicated study retains its separate acceptance criteria. [Preregistered protocol](LEXINORM-SOFTWARE-CONTEXT-PROTOCOL.md) · [Prospective study](LEXINORM-PAIRED-PROTOCOL.md)

## Exposed technical windows

The two known errors motivated the choice of release-engineering and compiler documentation. Three fixed tags yielded 642 eligible files and 615 nonempty extracts, of which 508 had distinct normalized text. Git contributed 491 extracts, Clang 101 and CPython 23. Two offline builds with different Python hash seeds, one using ZIP inputs throughout and one using a Git object store for Git's release notes, reproduced the corpus and provenance bytes. The overlap screen found zero full-window matches for the 144 historical input and reference sides. Shorter shared phrases remain possible. [Source manifest](lexinorm-software-source-manifest.json) · [Corpus and index digests](lexinorm-software-context-freeze.json)

| Outcome | Unique cut | Anchored guard | Whole-term guard |
| --- | ---: | ---: | ---: |
| Known closed windows preserved | 0/2 | 1/2 | 1/2 |
| Prior exact split repairs retained | 7/7 | 7/7 | 7/7 |
| Vetoes on eligible proposals | 0/20 | 1/20 | 2/20 |
| Exact whole-window repairs | 23/72 | 23/72 | 23/72 |
| Reference-corrected windows altered | 18/72 | 17/72 | 17/72 |
| Developmental decision | Baseline | PASS | PASS |

The independent verifier matched all 20 eligible proposals in order and rescored the 72 pairs. It counted `backported` in 19 distinct documents. Two supported the same left neighbor and none supported the corresponding open phrase there. Both guards protected that window. `transcompiler` occurred in zero documents and both guards left its split in place. The whole-term guard also vetoed a split of `wildcards`; this produced no additional gain on either whole-window outcome. Across the full set, each guard preserved exactly one corrected window that unique cut altered, with no paired discordance in exact repairs. The wider guard has one more observed veto and the same measured repair and preservation counts. [Verified technical results](lexinorm-software-context-results.json)

## Separate ACL OCR assessment

All 500 aligned rows from 478 source files were evaluated on the released corrupt input and the corresponding spacing reference. The source authors corrected OCR-derived material and used this partition in their development. The pre-run screen found 48 of 1,000 ACL sides from 27 rows in the extracted software corpus. Of those sides, 39 were one word and nine were two words. The two-way screen against the exposed GitHub windows found two one-word sides from one ACL row. All rows remained in the assessment. The screen documents short shared strings and cannot establish full lineage independence. [Author reservation](lexinorm-acl-development-reservation.json) · [Verified ACL results](lexinorm-acl-software-results.json)

| Corrupt-side outcome | Unchanged input | Each of the three checker arms |
| --- | ---: | ---: |
| Exact match to spacing reference | 297/500 | 180/500 |
| Initially incorrect rows becoming exact | 0/203 | 1/203 |
| Initially exact rows losing exactness | 0/297 | 118/297 |
| Rows with changes to non-space characters | 0/500 | 283/500 |

Outputs agreed byte-for-byte across the three checker arms on both sides of all 500 rows. On the spacing-reference side, each arm changed 260/500 rows, including 252 with changes to the non-space character sequence. Among the 217 corrupt-side outputs whose non-space sequence still matched the reference, 360 ASCII-space errors remained, measured by the sum of absolute differences in the count of spaces at each non-space offset. This subset metric omits the 283 outputs whose characters changed. Under these historical dictionaries and flags, the losses in exactness already occur in the common correction path. Switching the veto evidence did not change them. The assessment describes this fixed OCR partition with a spacing-only target. It does not estimate accuracy on natural word-boundary errors in software documentation. [Independent scoring and transition recount](verify_acl_assessment.py)

## Replay

The protocol was committed at `bdebd1b`. The corpus, SQLite index and replay programs were frozen at `d42e619` before outcomes. Run from the project root with Python 3.14.2, SymSpellPy 6.9.0 and editdistpy 0.1.6. The final independent ACL verifier in the reporting revision adds a paired input-to-output recount to the frozen scoring definitions. [Frozen inputs](lexinorm-software-context-freeze.json) · [First replay and historical prerequisites](LEXINORM-CONTEXT-DEVELOPMENT.md)

Set `SOFTWARE_SOURCES` to the directory holding the three verified ZIPs and their adjacent Git Trees API JSON inventories. Checked-out or bare repositories containing the fixed objects are also accepted by the source builder. Set `DICTIONARIES` to the directory containing the three historical dictionaries, `REFERENCE` to the private 72-window historical reference and `FIRST_TRACE` to the pinned trace from the first context experiment. Set `ACL` to the four files in the ACL reservation and `WORK` to a new private directory. The traces contain source text.

```bash
set -eu
export PYTHONPATH=src PYTHONHASHSEED=0
mkdir -p "$WORK"
freeze=validation/lexinorm-software-context-freeze.json
plan=validation/LEXINORM-SOFTWARE-CONTEXT-PROTOCOL.md

python validation/lexinorm_software_corpus.py --git "$SOFTWARE_SOURCES/git.zip" \
  --llvm "$SOFTWARE_SOURCES/llvm.zip" --cpython "$SOFTWARE_SOURCES/cpython.zip" --output-dir "$WORK"
python scripts/build_boundary_context.py --corpus "$WORK/corpus.jsonl" --output "$WORK/context.sqlite3"

python validation/verify_software_context.py overlap --freeze "$freeze" --reference "$REFERENCE" \
  --corpus "$WORK/corpus.jsonl" > "$WORK/historical-overlap.json"
python validation/lexinorm_acl_assessment.py screen --acl-dir "$ACL" --freeze "$freeze" \
  --reference "$REFERENCE" --corpus "$WORK/corpus.jsonl" > "$WORK/acl-overlap.json"

status=0
python validation/lexinorm_software_context.py --freeze "$freeze" --plan "$plan" \
  --corpus "$WORK/corpus.jsonl" --corpus-provenance "$WORK/provenance.json" \
  --context-index "$WORK/context.sqlite3" --data-dir "$DICTIONARIES" --reference "$REFERENCE" \
  --trace "$WORK/technical-trace.json" > "$WORK/technical-raw.json" || status=$?
test "$status" -le 1 || exit "$status"
python validation/verify_software_context.py verify --freeze "$freeze" --reference "$REFERENCE" \
  --corpus "$WORK/corpus.jsonl" --prior-trace "$FIRST_TRACE" --trace "$WORK/technical-trace.json" \
  --result "$WORK/technical-raw.json" --overlap "$WORK/historical-overlap.json"

python validation/lexinorm_acl_assessment.py run --acl-dir "$ACL" --freeze "$freeze" \
  --reference "$REFERENCE" --corpus "$WORK/corpus.jsonl" --overlap "$WORK/acl-overlap.json" \
  --context-index "$WORK/context.sqlite3" --data-dir "$DICTIONARIES" \
  --trace "$WORK/acl-trace.json" > "$WORK/acl-raw.json"
python validation/verify_acl_assessment.py --acl-dir "$ACL" --freeze "$freeze" \
  --screen "$WORK/acl-overlap.json" --trace "$WORK/acl-trace.json" --result "$WORK/acl-raw.json"
```
