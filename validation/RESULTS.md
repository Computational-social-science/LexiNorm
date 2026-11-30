# Holbrook migration result

2026-11-30. **FAIL for an unrestricted replacement of the historical checker.** The boundary condition failed. The total correction count and clean-input preservation passed. Keep the candidate on `refactor/spelling-checker-lite` until a new candidate passes a fresh reservation.

| Frozen measure | Historical | Refactor | Old only | New only | Gate |
| --- | ---: | ---: | ---: | ---: | --- |
| Exact correction of a tagged window | 14/108 | 14/108 | 2 | 2 | PASS |
| Changed annotation-corrected window | 7/108 | 3/108 | 4 | 0 | PASS |
| Exact correction of a boundary window | 2/28 | 0/28 | 2 | 0 | FAIL |

All 108 pairs had outputs from both arms. On the 80 single-word windows, old and new matched 12 and 14 respectively. Both lost exact matches shortened the annotated text by one token, at `p6-l613-c85` and `p13-l1073-c35`. The sample contained seven designated proper-name occurrences in corrected windows. Both arms preserved six by exact token spelling. This count measures preservation of named tokens present in the window, irrespective of their location.

The paired counts were independently recomputed from the [recorded row outcomes](holbrook-v2-results.json). All three marginal differences equal new-only minus old-only. Lean 4.8.0 accepted the [proof](SpellingMigration.lean). The old adapter reproduced 11 historical demo predictions. All six scorer controls gave their predeclared statuses. The formal replay finished in 6.675 seconds and returned exit code 1 for the gate failure. The harness ran from the candidate source tree with `PYTHONHASHSEED=0` and the local packages and dictionary hashes recorded in [the frozen protocol](PROTOCOL.md).

Use the two lost joins as development regressions when prototyping a conservative adjacent-token join. Reserve an independent batch for acceptance and retain the requirement that boundary gains preserve clean-input performance. This replay covers the historical custom-dictionary mode, normalized short windows from one corpus and its supplied annotations. The bundled default dictionary, punctuation preservation and enabled NLP models need separate evidence for their own claims. [Holbrook source](https://titan.dcs.bbk.ac.uk/~roger/corpora.html#holbrook)
