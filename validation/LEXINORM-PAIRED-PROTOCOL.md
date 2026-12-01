# LexiNorm matched technical boundary protocol

Prospective design, 1 December 2026. The protocol, software and synthetic controls can be exercised before natural cases are reserved. Freeze a versioned manifest with the complete independent reference and run settings before collecting model outcomes. [Global research plan](../LexiNorm-Research-Plan.md)

## Question and comparisons

Can a context-conditioned veto prevent false splits of correct technical terms while retaining each exact repair made by the unique-cut checker? The primary comparator is the frozen LexiNorm basic checker with joins and unique-cut splits explicitly enabled. Evaluate the same input window with the baseline and one frozen alternative. Keep ordinary correction, dictionaries, normalization and structural eligibility fixed. Apply the veto after structural and overlap arbitration to avoid enabling previously blocked boundary edits. If the lexical or contextual evidence is insufficient, the experimental veto abstains and the baseline decision stands.

Develop the veto using a separate, documented corpus. Compare closed and open forms within the same context support, with predeclared normalization, deduplication, smoothing and the scope of each count. Base both counts on the same collection rather than comparing raw unigram and phrase counts with different opportunity denominators. Any external lexical source, weights, feature or threshold belongs to the frozen candidate configuration. Separate the word-list and exact-phrase policy comparisons from the one primary contrast if both are run. Report the candidate ceiling, overlaps and veto decisions separately so a failure can be located between generation and selection.

## Sampling and reference

Target 24 matched KEEP/SPLIT blocks and 24 separate MERGE blocks, for 72 cases. An independent block contains one matched KEEP and SPLIT case or one MERGE case. Match on technical prose genre, normalized span length and the observable length of the possible split halves. Record any additional matching decisions before outcomes. Each block carries source and unsigned edit-family identifiers. Keep a repository, shared upstream document lineage and unsigned edit family wholly within one block or development partition. Exclude all previously exposed shortlist families and sources from test. Treat near-duplicates and mirrored documents as one lineage.

KEEP requires an attested correctly closed technical term in natural context, independently acceptable as written. SPLIT and MERGE require traceable natural missing-space and extra-space errors with an unambiguous corrected form. Preserve immutable source locators, revision or release identifiers, typed character offsets, context hashes and applicable reuse terms. Use natural edits for SPLIT and MERGE. Use verified correctly written passages for KEEP. Artificial edits and source-feasibility examples remain development controls. Reserve prospective test cases with no access to checker decisions or candidate dictionaries. Two human reviewers independently judge the intended boundary and record every disagreement before adjudication. Keep disagreement records and do not force an answer when style or semantics permits multiple readings.

Stratification and matching define a challenge set. They do not specify the frequency of errors or valid compounds in deployed text. Before scoring, seal the target sizes, reference eligibility and coverage, approved labels, order, source identities, exposures, exact reference normalization, candidate and baseline revisions, dictionary hashes and environment. Record a source-search budget at reservation time and close it before opening outcomes. If full coverage cannot be reached within budget, report it as incomplete. Stop after the first complete sealed replay. Revisions following analysis use a new reservation.

### Development source feasibility

Two immutable technical prose sources attest lowercase closed forms with plausible split points, `middleware` and `namespaces`. Their source line ranges and license texts were checked at the pinned commits. Neither passage has a paired, source-attested boundary error. These exposed examples are for annotation feasibility only. Neither has been adjudicated or scored. [Django documentation](https://github.com/django/django/blob/fe7b7dc8b47937e6e4e7979a8b2ec1ba0fa122b2/docs/topics/http/middleware.txt#L9-L16) · [Django BSD license](https://github.com/django/django/blob/fe7b7dc8b47937e6e4e7979a8b2ec1ba0fa122b2/LICENSE) · [Kubernetes documentation](https://github.com/kubernetes/website/blob/0458d998eb8dec8fccfdf60f993cf87803504d05/content/en/docs/concepts/overview/working-with-objects/namespaces.md#L24-L33) · [Kubernetes documentation license](https://github.com/kubernetes/website/blob/0458d998eb8dec8fccfdf60f993cf87803504d05/LICENSE)

### Candidate intake, 1 December 2026

Source screening identified 16 provisional KEEP/SPLIT blocks across 23 distinct repository identifiers. Nine blocks match within a repository and seven match across repositories by genre and span length. Eleven split candidates have at least four letters in both parts. Raw parent and correcting revisions were checked, with no exact source group, symmetric family or window hash reused across the selected blocks. Canonical lineage, near-duplicate contexts, meaning and access conditions remain to be reviewed. Two locally staged review sheets contain 32 independently ordered observations with blank judgments. There have been zero human adjudications and zero model runs on this intake.

The two bounded MERGE searches retrieved 444 patches, with possible overlap between passes, and yielded zero eligible natural MERGE cases. A technical standards erratum confirms an internal gap using a non-breaking space in an added erratum entry. It is supplemental provenance outside the ASCII revision benchmark. The registered 72-case sample requirement remains in force. [Erratum witness](https://github.com/pdf-association/pdf-issues/blob/1f3c4ae7e3b7e32fa4676bea8f2544bbeb3ba9e7/docs/32000-2-2020/clause07.md#L965-L966)

An additional source-only search inspected 6,084 non-merge commits touching candidate documentation paths in three shallow histories. The pinned tips were [Pro Git](https://github.com/progit/progit2/commit/a013e3230a1207cfa5ae94d28ba7d2021063c337) (1,565), [Rust Reference](https://github.com/rust-lang/reference/commit/b122dbbf524f95f75fd2cc2966fe26bd37aa8b04) (2,500), and [Python Developer’s Guide](https://github.com/python/devguide/commit/e5f231709599ca5e35aea234ec7d959153082edd) (2,019). The search paired deleted and inserted lines in one hunk and required a single internal ASCII-space deletion, unchanged prose context, and no recorded source or edit-family reuse. One mechanically matching edit regularized a compound in the Python documentation. The parent and child blobs confirm the change, while the revision leaves open whether the original spacing was an accidental error. It adds zero eligible MERGE cases. This bounded search covers same-line edits in the selected histories. [Parent revision](https://github.com/python/devguide/blob/a112f9b252c66cf49adaf57297056006082dfd6d/testing/buildbots.rst#L66) · [Correcting revision](https://github.com/python/devguide/blob/a1740a10322edf4018f61c7b77f39f768a4cf238/testing/buildbots.rst#L70)

## Estimands and decision rule

### Independent review intake

Each reviewer receives one independently ordered sheet containing the input window and its original source. Reviewers record KEEP, SPLIT, MERGE, AMBIGUOUS or EXCLUDE before seeing the other sheet, correcting revision or checker output. The custodian keeps the two original returns, the separate source witness and a record of reviewer identity, independence and access. A source correction with a legitimate stylistic alternative can remain ambiguous. An identical normalized input presented twice within a block cannot support contradictory reference labels for this task.

```bash
python validation/lexinorm_review.py --witness custodian-key.json \
  --sheet-a reviewer-A.csv --sheet-b reviewer-B.csv \
  --private-receipt review-receipt.json
```

The command joins by case identifier, verifies the original source and exact input bytes against the witness, and reports by screened stratum how many cases were presented, returned by both readers, disputed, pending, unresolved, compatible or excluded. Disagreements remain in the count after resolution. The private receipt retains the original decisions and reasons. For a case with two returned, unresolved judgments, the custodian can submit `--adjudication resolutions.json` with the receipt's exact `inputs` hashes and a `cases` array. Each resolution names its `id`, a reason, and one of `CONFIRM_WITNESS`, `AMBIGUOUS` or `EXCLUDE`. Keep prior receipts and write each subsequent receipt to a new path. An alternative repair that changes the reference requires a new version of the witness.

Exit code 2 means reference coverage is incomplete. Exit code 1 indicates malformed or unreadable artifacts. Exit code 0 means the compatible judgments cover 24 complete matched pairs and 24 MERGE blocks. Reviewer independence, source lineage and scientific acceptance each require their own evidence. The human-adjudicated count advances only after the custodian confirms the independent human records. [Review intake validator](lexinorm_review.py)

### Paired comparison

For case $i$, let $B_i,C_i\in\{0,1\}$ indicate a successful baseline or candidate output. Success on KEEP requires byte equality with the input window. In SPLIT and MERGE it requires exact equality with the independently adjudicated reference window after frozen normalization. For stratum $s$, count improvements $g_s=\#\{i:B_i=0,C_i=1\}$ and regressions $r_s=\#\{i:B_i=1,C_i=0\}$. Report both counts, arm marginals, and the change in success rate $(g_s-r_s)/n_s$. Each stratum has at most one case per block. Compute summaries by stratum to respect dependence within a matched KEEP/SPLIT block.

On the complete fixed set, require $g_{\mathrm{KEEP}}>0$, $r_{\mathrm{KEEP}}=0$, $r_{\mathrm{SPLIT}}=0$ and $r_{\mathrm{MERGE}}=0$. Require at least one baseline-exact repair in each repair stratum so retention is observable. A complete run with a new KEEP alteration or loss of a baseline exact repair fails. Missing output, incomplete reference coverage, or an otherwise non-failing comparison without an opportunity to demonstrate improved KEEP safety or positive baseline repairs is `INDETERMINATE`. The gate requires case-level retention regardless of the marginal change in accuracy.

If the baseline alters at least one KEEP window and the candidate preserves none of those windows, a complete run fails the improvement condition. In an incomplete run, retain any known adverse flips in the per-stratum record alongside the overall `INDETERMINATE` status.

The gate evaluates the observed test set. If zero adverse events occur in 24 independent, identically distributed units, even the idealized one-sided 95% binomial upper bound is about 11.7%. In a matched purposive challenge set, exchangeability with real deployment inputs is unestablished. For a later population claim, freeze a sampling frame, the practically meaningful difference, a source-cluster inference procedure and a supported sample size before data collection. Report assumption-dependent uncertainty separately from the finite gate.

## Verification before natural replay

Check the paired-count identity and the implication from zero candidate regressions to retaining every baseline success in Lean. Compare the production tally with a row-wise reference calculation. Exercise the configured scorer through planted retention and one prevention, a new false alteration, a lost split despite aggregate gains, a lost merge, an always-KEEP engine, missing outputs and short reference coverage. A validated counts file or a compiled proof does not by itself validate the language references.

The scorer binds each outcome to the sealed reference. The materialization command recomputes exact matches from UTF-8 output hashes and checks each recorded input hash against the reserved input hash. Keep input text, predictions and the execution log under the appropriate data-access terms. Record both engine revisions and actual input and output artifacts in the execution log so the recorded hashes can be checked against the run. The scorer verifies alignment and arithmetic on supplied artifacts. Independent review establishes the semantic reference and run provenance. [Scorer](lexinorm_paired.py) · [Lean proof](PairedBoundaryGate.lean)

```bash
lean validation/PairedBoundaryGate.lean
python validation/lexinorm_paired.py controls
python validation/lexinorm_paired.py materialize --reference "$reference" \
  --reference-sha256 "$seal" --predictions "$predictions" > "$outcomes"
python validation/lexinorm_paired.py score --reference "$reference" \
  --reference-sha256 "$seal" --outcomes "$outcomes"
```

The sealed `lexinorm-paired-v1` reference holds declared `expected` counts of 24 each for `keep`, `split` and `merge`. Both commands check this quota before evaluating any outcomes. Cases hold `id`, `stratum`, `block`, `source_id`, `source_group`, `family_sha256`, `input_sha256` and `target_sha256`. The scorer checks declared source and family identifiers and repeated exact windows across blocks. Use reviewed canonical identifiers and screen near-duplicate contexts during reservation. Predictions identify the reference through `reference_sha256` and provide per-case `id`, `input_sha256`, and the exact UTF-8 `baseline` and `candidate` strings or null. The derived outcomes retain case IDs and Boolean or null statuses. The `score` command exits with 0 for `PASS`, 1 for `FAIL`, and 2 for `INDETERMINATE`.
