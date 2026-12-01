# LexiNorm independent boundary result

2026-12-01. **The full migration gate failed on changes to reference-corrected windows.** The combined candidate repaired more boundaries than the historical checker and preserved the join-only count. It also introduced two additional edits to reference-corrected windows relative to the lightweight checker.

| Measure | Historical | Lightweight | Join-only | Join and split | Gate |
| --- | ---: | ---: | ---: | ---: | --- |
| Exact correction | 15/72 | 16/72 | 17/72 | 23/72 | PASS |
| Exact word-boundary correction | 4/48 | 0/48 | 1/48 | 8/48 | PASS |
| Changes to reference-corrected windows | 38/72 | 16/72 | 16/72 | 18/72 | FAIL |
| Exact splits | 3/24 | 0/24 | 0/24 | 7/24 | PASS |
| Exact joins | 1/24 | 0/24 | 1/24 | 1/24 | PASS |

All four arms completed on 72 windows from 72 distinct repositories. The candidate found a single-operation path to eight of 24 split references and two of 24 join references. It exactly corrected seven splits and one join. The ordinary spelling count was 15/24 for the candidate and 16/24 for the lightweight checker. All three exposed development misses were recovered and their paired corrected windows were preserved. Those cases were excluded from the held-out gate.

Two reference-corrected windows were changed only by the candidate and none only by the lightweight checker. Post-run inspection traced both to splitting valid closed compounds whose components appeared individually in the word list. The proposed component pairs had no positive historical phrase count. Those observations can inform development. Use a fresh reservation to assess any revised rule, because these two windows and the rest of this run are now exposed.

The historical adapter reproduced 11 demo cases. Three Lean properties compiled, all six planted controls produced the declared outcomes, and the scientific replay returned exit code 1. Keep both boundary switches opt-in. [Frozen protocol](LEXINORM-BOUNDARY-PROTOCOL.md) · [Paired case record](lexinorm-boundary-results.json)

Test a no-edit decision for domain-specific closed compounds and compare it with requiring positive phrasing evidence. Keep the current analysis of joins and splits separate and pair every false-alteration measurement with its reference window. This result describes the fixed normalized windows and the recorded dictionaries. [Source corpus](https://github.com/mhagiwara/github-typo-corpus)
