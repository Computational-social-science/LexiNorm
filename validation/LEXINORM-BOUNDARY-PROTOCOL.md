# LexiNorm independent boundary protocol

Frozen 2026-12-01 before collecting predictions. Determine whether conservative splitting restores combined word-boundary correction on a fresh fixed set while preserving the clean-input behavior of the lightweight checker.

## Four arms and gates

Use the historical basic adapter (`82b19164cb46319cd559e672eb17677282016b98`), the lightweight checker (`aa84bf138a90720c8c63ebf38948022f2e161f51`), the join-only checker (`31099af1a12a5bfb45105687fb14ac27616c4e98`) and the candidate with both flags (`cf2e7b3f29185cfad7087571ea2e69057ad801a4`). Each arm receives the same typo window and its upstream-corrected reference window. Freeze Python 3.14.2, SymSpell 6.9.0, editdistpy 0.1.6, `PYTHONHASHSEED=0` and the three original dictionary hashes recorded in the prior protocol. [Dictionary hashes](PROTOCOL.md)

Require all five gates for migration.

| Measure | Required comparison |
| --- | --- |
| Total exact correction | Candidate at least historical |
| Combined join and split exact correction | Candidate at least historical |
| Changes to reference-corrected windows | Candidate at most lightweight |
| Split exact correction | Candidate at least historical and strictly above join-only |
| Join exact correction | Candidate at least join-only |

Record pairwise discordance, including corrected windows altered only by the candidate. Report exact and single-proposal-reachable counts for joins and splits separately. A candidate reference is reachable when one legal original-coordinate edit alone produces the entire reference window, before ambiguity and overlap arbitration. An exact boundary output outside that measured proposal set or a missing arm yields INDETERMINATE. Otherwise any unmet gate yields FAIL. Stop at the first complete sealed replay. The three prior splits are development regressions. They establish that the rule can address the known misses, with no evidential weight in the new gate.

## References and controls

Use the archived GitHub Typo Corpus v1 gzip with SHA-256 `98219d275a49ad28fca832891876c255581b890d893b6d9c974ceb454ba2909d`. Reproduce the previous 144-window shortlist and exclude its repositories and normalized edit families. Also exclude the previously exposed Holbrook edit and the three inverse-family collisions found by the pre-run audit. Across the retained windows, repositories and unsigned edit families must be unique and disjoint from prior exposure. A blinded inspection of the upstream human-authored revisions reserved 24 joins, 24 splits and 24 ordinary spelling changes. The inspection excluded ambiguous, semantic, code and style changes. It used agent reviewers and upstream references. The fixed spellings are annotation-corrected proxies for clean text. No population-level estimate is implied. [Corpus provenance](https://github.com/mhagiwara/github-typo-corpus) · [Reservation IDs](lexinorm-boundary-reservation.json)

The private reference seal is `dddbe8c30fc7c249448c68b2bc0b82a5f10d1a06018073613bfc40a3db49ea02`. No raw source windows are exported. Before execution, Lean 4.8.0 compiled the paired-count identity, exact selection implies reachability, and character preservation under single-space insertion. Synthetic controls exercised a valid exact result, reachable miss, unreachable miss, exact result without a matching proposal, false edit and missing arm. The three actual development misses and their corrected counterparts were exercised separately. Both experimental flags remain explicit.

## Replay

Set `old_repo` to a checkout containing all four commits, `dictionaries` to the frozen dictionary directory, `corpus` to the pinned gzip and `seal` to a new private output path. Set `PYTHONHASHSEED=0` before running.

```bash
lean validation/SpellingMigration.lean
lean validation/JoinReachability.lean
lean validation/BoundaryReachability.lean
python validation/lexinorm_boundary.py controls
review=validation/lexinorm-boundary-reservation.json
python validation/lexinorm_boundary.py seal --corpus "$corpus" --review "$review" --output "$seal"
python validation/lexinorm_boundary.py run --corpus "$corpus" --review "$review" \
  --seal "$seal" --seal-sha256 dddbe8c30fc7c249448c68b2bc0b82a5f10d1a06018073613bfc40a3db49ea02 \
  --candidate-commit cf2e7b3f29185cfad7087571ea2e69057ad801a4 \
  --historical-repo "$old_repo" --data-dir "$dictionaries" --output "$results"
```
