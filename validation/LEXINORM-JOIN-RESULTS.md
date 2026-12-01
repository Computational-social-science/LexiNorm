# LexiNorm independent English join result

2026-12-01. **The full migration gate failed.** The opt-in rule corrected two independently reserved merges. The historical checker corrected three splits and the candidate corrected none. The candidate's combined boundary count was below the historical count.

| Frozen measure | Historical | Lightweight incumbent | Opt-in join | Gate |
| --- | ---: | ---: | ---: | --- |
| Exact correction | 18/72 | 17/72 | 19/72 | PASS vs historical |
| Alteration of a corrected reference window | 31/72 | 14/72 | 14/72 | PASS vs incumbent |
| Exact boundary correction | 3/48 | 0/48 | 2/48 | FAIL vs historical |

The 72 pairs come from 72 repositories. The candidate's exact counts were 2/24 for merges, 0/24 for splits and 17/24 for ordinary spelling. Two of 24 gold merge windows were reachable by an eligible single proposal, and both were selected exactly. The other 22 gold merge windows were unreachable under this proposal set. Independent recount agreed with the recorded marginal counts and paired differences. The two previously exposed Holbrook contexts were recovered in development and were excluded from this acceptance set by edit family.

The historical adapter reproduced all 11 baselines. The two Lean proofs compiled and all five planted controls produced the intended outcomes. The formal replay returned 1 for the scientific FAIL. It emitted complete outputs for every arm. The rule stays opt-in for basic mode. [Frozen protocol](LEXINORM-JOIN-PROTOCOL.md) · [Paired case outcomes](lexinorm-join-results.json)

Next test a conservative 1→2 proposal for concatenated input tokens and record candidate reachability before ranking. Use these split misses as development, then reserve fresh independent references for a combined boundary gate. Reuse the clean-input constraints. This result applies to the fixed normalized English windows under the recorded custom dictionaries and versions. The upstream revisions were human-authored and selection involved blinded agent inspection. [Reference corpus](https://github.com/mhagiwara/github-typo-corpus)
