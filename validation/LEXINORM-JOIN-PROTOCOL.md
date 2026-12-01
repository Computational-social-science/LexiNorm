# LexiNorm independent English join protocol

Frozen 2026-12-01 before collecting held-out predictions. This fixed-set migration gate compares exact spelling corrections and false edits for normalized English documentation windows using the same historical dictionaries in each arm.

## Comparison and decision

Use the historical basic adapter from `82b19164cb46319cd559e672eb17677282016b98`, the lightweight incumbent from `aa84bf138a90720c8c63ebf38948022f2e161f51`, and the opt-in basic join candidate from `31099af1a12a5bfb45105687fb14ac27616c4e98`. Freeze Python 3.14.2, SymSpell 6.9.0, editdistpy 0.1.6, `PYTHONHASHSEED=0` and the three data hashes in [the historical protocol](PROTOCOL.md). Run all three arms on identical input and exact references, both misspelled and corrected. For full migration, require the new total exact counts and new combined boundary exact counts to be at least the historical counts. Also require the new count of edits to corrected windows to be at most the incumbent count. Treat any unmet threshold as FAIL and missing required evidence or material scoring inconsistency as INDETERMINATE. Report each edit shape and discordant pair count. This deterministic reservation assesses the fixed cases and supports no population inference.

For each reference 2→1 edit, report whether applying one eligible original-coordinate join alone can exactly yield the gold window. This checks proposal reachability before overlap arbitration and final correction. Report the final exact count alongside it. Any final exact 2→1 output outside the measured eligible set invalidates the diagnostic pending investigation. The Lean proofs for paired differences and exact-selection reachability compiled under Lean 4.8.0 on Ubuntu before the replay. The scorer detects planted correct, reachable-but-missed, unreachable, false-edit and missing-arm cases. Historical demo parity requires all 11 cases. [Paired proof](SpellingMigration.lean) · [Reachability proof](JoinReachability.lean)

## Independent reservation

Use natural GitHub Typo Corpus v1 English documentation revisions. The original publisher URL now returns HTTP 404. The archived gzip matches SHA-256 `98219d275a49ad28fca832891876c255581b890d893b6d9c974ceb454ba2909d`. Source repositories supply the original human-authored edits. Upstream language and typo flags filter the pool. Two model-routed reviewers inspected source and target windows for unambiguous orthographic edits before seeing any system outcomes. The reviewers excluded semantic substitutions, acceptable variants and ambiguous or code-like contexts. This inspection did not collect new human ratings. [Dataset provenance and terms](https://github.com/mhagiwara/github-typo-corpus) · [Archived v1 artifact](https://web.archive.org/web/20260217103607id_/https://github-typo-corpus.s3.amazonaws.com/data/github-typo-corpus.v1.0.0.jsonl.gz)

The fixed budget is 72 pairs across 72 repositories, with 24 items each for merge, split and ordinary spelling. The generator limits differences to one token edit or one change to an internal word boundary, takes up to three surrounding tokens on each side and uses the same whitespace normalization in both arms. The shortlist is hash-ranked within edit shape, excludes the exposed Holbrook family, and uses each repository and edit family at most once. The review IDs and opaque exclusion hash are in [the reservation index](lexinorm-join-reservation.json). The private regenerated manifest SHA-256 is `dcc2772e49a080c9678a26f0017dcbdfcff82b88d26146ff53c351daa86a7e76`. The approved reference serves as the clean-input proxy and can retain incidental errors beyond the edited span. Raw windows stay private and absent from site downloads. Exact lexical overlap with the common dictionaries is unmeasured.

## Replay

Run the proofs first, then compile the reservation outside the checkout using the archived corpus. Import the frozen candidate source or install its wheel. Set `PYTHONHASHSEED=0` before executing the runner. Set `old_repo` to a checkout containing both commits and `dictionaries` to the three unchanged custom files. The run writes locators, input hashes and scores.

```bash
lean validation/SpellingMigration.lean
lean validation/JoinReachability.lean
python validation/lexinorm_join.py controls
review=validation/lexinorm-join-reservation.json
python validation/lexinorm_join.py seal --corpus "$corpus" --review "$review" \
  --exclusions "$review" --output "$private_seal"
python validation/lexinorm_join.py run --corpus "$corpus" --review "$review" \
  --exclusions "$review" --seal "$private_seal" \
  --seal-sha256 dcc2772e49a080c9678a26f0017dcbdfcff82b88d26146ff53c351daa86a7e76 \
  --historical-repo "$old_repo" --data-dir "$dictionaries" --output "$results"
```
