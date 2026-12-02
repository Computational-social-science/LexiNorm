# Natural commit-verified oracle acquisition

In the frozen repository cohort, **one natural SPLIT survived** to the pinned tip. None met the joint gate for source evidence and a named test step at the exact correcting push. The masking and instruction-model panel remains unrun. This pilot measures evidence availability for a technical-prose benchmark. [Acquisition protocol](LEXINORM-COMMIT-ORACLE-PROTOCOL.md) · [Machine-readable results](lexinorm-commit-oracle-results.json)

| Frozen source cohort stage | Initial | Contingent | Total |
| --- | ---: | ---: | ---: |
| Repositories retrieved | 12 | 7 | 19 |
| First-parent records | 23,110 | 8,333 | 31,443 |
| Single-parent records | 15,961 | 6,069 | 22,030 |
| One changed line in one file | 2,357 | 842 | 3,199 |
| Screened source extension | 1,821 | 431 | 2,252 |
| Exact single internal ASCII space change in the whole commit | 2 | 1 | 3 |
| Surviving source repair | 0 | 1 | 1 |
| Surviving repair with named exact-push test evidence | 0 | 0 | 0 |

One further reserved repository was unavailable. The three atomic changes comprised two SPLIT and one MERGE. An independent native Git replay enumerated the possible deletion positions against the complete files and matched all six original and revised digests. The surviving SPLIT line appeared once in each of 55 distinct file versions across 296 subsequent first-parent commits. This verifies a stable line under the registered rule. The location of an identical line may shift. The Actions, classic status and Checks API queries at each of the three correcting SHAs returned zero records. A workflow configured to run on pushes at the surviving revision corroborates the intended trigger. Past execution is unknown.

## Enriched commit-message searches

The first enriched search returned 160 results in eight queries. After removing one known exposure and one fork, 152 patches were fetched, three exceeded the byte bound and three were unavailable. Four passed the single-space patch filter. Two changed command argument syntax. The third had zero recorded exact-push runs. The fourth was a wording change in a two-parent commit. An exact-SHA push workflow for that commit recorded successful unit, browser and contract test steps, so it provides a real counterexample to accepting a correction from CI alone.

The recent enriched search retrieved 100 records from 10 of 12 planned queries. GitHub rate-limited the other two, and the search response marked the ten successful queries incomplete. Five patches exceeded the byte bound. Two reached the mechanical patch gate, both MERGE, and each had zero exact-push runs returned. No case in either enriched search reached the joint source and CI gate. These are purposive discovery counts under two search recipes. The counts do not estimate the incidence of errors or CI retention.

## Closed form controls and candidate observations

The first bounded KEEP screen considered 75 occurrences and retained none. A separately frozen supplementary screen examined 45 paths and 79 line-form observations in three repositories containing candidate repairs. Three novel windows reached the directed history audit. Two had no observed closed-to-open change, and one had a possible change. One of the two negatives passed despite seven isolated open-form additions across nine examined parent edges. Both candidates came from one repository and were independently matched to pinned source and license bytes. Four exact-tip push runs recorded successful named test or compilation steps in 55 jobs. That repository had no qualified repair, so the strict matched KEEP count remains zero. The named steps record CI metadata. Actual execution at the intended checkout and sensitivity to spelling require separate verification.

## Reproduction and decision

The supplied Git auditor checks original parentage, full-tree and whole-file atomicity, parsed context, and line persistence. The KEEP history auditor handles merged ancestry and records missing objects or exhausted budgets. The CI verifier binds captured repositories, pushes, revisions and jobs and distinguishes named test-step evidence from a boundary-sensitive result. The planted controls include a harmless comment spacing change whose two variants compile, and an exception-message assertion that distinguishes the two forms. No natural case had a measured counterfactual boundary-sensitive test. [Git and CI auditor](commit_oracle.py) · [KEEP history auditor](commit_keep_history.py) · [Lean properties](CommitOracle.lean)

The automated pilot is **INDETERMINATE** for benchmark construction and leaves all three silver quotas open. A source pool with valid historical and CI evidence is needed before real votes should enter the auditor. Report natural and enriched acquisition separately. The pilot runs no LexiNorm scoring and claims no human adjudications or model consensus. [Silver protocol](LEXINORM-SILVER-PROTOCOL.md)
