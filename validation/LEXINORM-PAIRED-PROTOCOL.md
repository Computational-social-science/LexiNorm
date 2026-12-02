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

### Initial 16-pair intake, 1 December 2026

Source screening identified 16 provisional KEEP/SPLIT blocks across 23 distinct repository identifiers. Nine blocks match within a repository and seven match across repositories by genre and span length. Eleven split candidates have at least four letters in both parts. Raw parent and correcting revisions were checked, with no exact source group, symmetric family or window hash reused across the selected blocks. Canonical lineage, near-duplicate contexts, meaning and access conditions remain to be reviewed. Two locally staged review sheets contain 32 independently ordered observations with blank judgments. There have been zero human adjudications and zero model runs on this intake.

The two bounded MERGE searches retrieved 444 patches, with possible overlap between passes, and yielded zero eligible natural MERGE cases. A technical standards erratum confirms an internal gap using a non-breaking space in an added erratum entry. It is supplemental provenance outside the ASCII revision benchmark. The registered 72-case sample requirement remains in force. [Erratum witness](https://github.com/pdf-association/pdf-issues/blob/1f3c4ae7e3b7e32fa4676bea8f2544bbeb3ba9e7/docs/32000-2-2020/clause07.md#L965-L966)

An additional source-only search inspected 6,084 non-merge commits touching candidate documentation paths in three shallow histories. The pinned tips were [Pro Git](https://github.com/progit/progit2/commit/a013e3230a1207cfa5ae94d28ba7d2021063c337) (1,565), [Rust Reference](https://github.com/rust-lang/reference/commit/b122dbbf524f95f75fd2cc2966fe26bd37aa8b04) (2,500), and [Python Developer’s Guide](https://github.com/python/devguide/commit/e5f231709599ca5e35aea234ec7d959153082edd) (2,019). The search paired deleted and inserted lines in one hunk and required a single internal ASCII-space deletion, unchanged prose context, and no recorded source or edit-family reuse. One mechanically matching edit regularized a compound in the Python documentation. The parent and child blobs confirm the change, while the revision leaves open whether the original spacing was an accidental error. It adds zero eligible MERGE cases. This bounded search covers same-line edits in the selected histories. [Parent revision](https://github.com/python/devguide/blob/a112f9b252c66cf49adaf57297056006082dfd6d/testing/buildbots.rst#L66) · [Correcting revision](https://github.com/python/devguide/blob/a1740a10322edf4018f61c7b77f39f768a4cf238/testing/buildbots.rst#L70)

### Consolidated source intake, 1 December 2026

The current unsealed packet has 24 screened KEEP/SPLIT blocks and six separate natural MERGE candidates, for 54 observations in 30 blocks. The original 32 observations retain their identifiers. Eight new matched pairs come from 16 additional source groups. Within each new pair, both ordered component lengths and the total span length differ by at most one letter. The custodian checked exact source groups, unsigned families and normalized windows across the assembled sets. Closely related upstream documents, context ambiguity and suitability for reuse still require case-level review. No checker outputs were collected on this packet.

Two search routes supplied the six MERGE candidates. A search of 46,120 documentation-path commit observations in 19 histories found 92 mechanically matching lines and two source-screened cases. A separate scan of GitHub Typo Corpus v1.0.0 examined 179,716 same-path documentation edits and found 415 matching line pairs. The first 43 prioritized matches yielded three cases, and screening the remaining 372 yielded one more. The initial prioritization used an external word list. A mechanical match can reflect a house-style change or an unsuitable excerpt. For all six selected cases, an independent retrieval matched all twelve file revisions and six license records to their recorded hashes. Each pair of source revisions differs on the selected line by one internal ASCII space. These are purposively selected references. The search counts describe the acquisition routes and do not estimate error prevalence. [Corpus and release documentation](https://github.com/mhagiwara/github-typo-corpus)

A follow-up search allowed rewrapped prose in nine of the previously screened histories. It examined 7,543 documentation-path commit observations and 27,633 diff hunks and yielded zero new qualifying cases. The historical counts overlap with the earlier search. A planted Git history verified that the extractor recovered an actual interior ASCII-space deletion despite rewrapping and discarded the same edit when its family was marked exposed. A separate search used eight commit-message queries describing unwanted spaces. It retrieved the full budget of 100 distinct patches. The 97 single-parent commits contained 91 modified same-path documentation files and yielded zero qualifying line pairs.

The two independently ordered sheets retain all 54 observations with blank decisions. The custodian witness SHA-256 is `5e046ab61b63317397a1cde04717d5675af0f18292219211d0d6d184adf6a6f5`. This identifies the inputs supplied for review. No human decisions have been returned, and the prospective gate remains `INDETERMINATE`. Eighteen further independent MERGE cases are needed to present the full sample, before accounting for any exclusions during review. [Current aggregate](lexinorm-paired-intake-status.json)

### Complete source intake, 2 December 2026

The fourth packet retains the original 54 observations and adds 18 verified, provisional MERGE cases. Its 72 windows occupy the planned 48 blocks. All review cells are blank. The custodian's report records the source-selection method, applicable notice evidence, file commitments and the outstanding human decisions. [Version 4 intake](LEXINORM-INTAKE-V4.md) · [Packet builder](extend_review_intake.py)

### Original terms and development-source recheck, 2 December 2026

Version 5 replaces four unreviewed KEEP cases. Two original source records lacked complete applicable terms, and two more originated in repositories used for policy development. Four fresh cases preserve the registered split-component and total-length limits with their original SPLIT mates. The packet retains 24 matched pairs and 24 MERGE cases, with an original-revision notice witness for each of the 72 windows. Reviewers still need to judge every case independently before the reference can be sealed. [Version 5 intake](LEXINORM-INTAKE-V5.md) · [Machine-readable status](lexinorm-paired-intake-status.json)

## Estimands and decision rule

### Independent review intake

Each reviewer receives one independently ordered sheet containing the input window and its original source. Reviewers record KEEP, SPLIT, MERGE, AMBIGUOUS or EXCLUDE before seeing the other sheet, correcting revision or checker output. The custodian keeps the two original returns, the separate source witness and a record of reviewer identity, independence and access. A source correction with a legitimate stylistic alternative can remain ambiguous. An identical normalized input presented twice within a block cannot support contradictory reference labels for this task.

```bash
python validation/lexinorm_review.py --witness custodian-key.json \
  --sheet-a reviewer-A.csv --sheet-b reviewer-B.csv \
  --private-receipt review-receipt.json
```

The command joins by case identifier and verifies the original source and exact input bytes against the witness. A SPLIT or MERGE target must be reachable by a single internal ASCII-space edit in the registered direction, including after adjudication. The summary reports by screened stratum how many cases were presented, returned by both readers, disputed, pending, unresolved, compatible or excluded. Disagreements remain in the count after resolution. The private receipt retains the original decisions and reasons. For a case with two returned, unresolved judgments, the custodian can submit `--adjudication resolutions.json` with the receipt's exact `inputs` hashes and a `cases` array. Each resolution names its `id`, a reason, and one of `CONFIRM_WITNESS`, `AMBIGUOUS` or `EXCLUDE`. Keep prior receipts and write each subsequent receipt to a new path. An alternative repair that changes the reference requires a new version of the witness.

Exit code 2 means reference coverage is incomplete. Exit code 1 indicates malformed or unreadable artifacts. Exit code 0 means the compatible judgments cover 24 complete matched pairs and 24 MERGE blocks. Reviewer independence, source lineage and scientific acceptance each require their own evidence. The human-adjudicated count advances only after the custodian confirms the independent human records. [Review intake validator](lexinorm_review.py)

### Paired comparison

For case $i$, let $B_i,C_i\in\{0,1\}$ indicate a successful baseline or candidate output. Success on KEEP requires byte equality with the input window. In SPLIT and MERGE it requires exact equality with the independently adjudicated reference window after frozen normalization. For stratum $s$, count improvements $g_s=\#\{i:B_i=0,C_i=1\}$ and regressions $r_s=\#\{i:B_i=1,C_i=0\}$. Report both counts, arm marginals, and the change in success rate $(g_s-r_s)/n_s$. Each stratum has at most one case per block. Compute summaries by stratum to respect dependence within a matched KEEP/SPLIT block.

On the complete fixed set, require $g_{\mathrm{KEEP}}>0$, $r_{\mathrm{KEEP}}=0$, $r_{\mathrm{SPLIT}}=0$ and $r_{\mathrm{MERGE}}=0$. Require at least one baseline-exact repair in each repair stratum so retention is observable. A complete run with a new KEEP alteration or loss of a baseline exact repair fails. Missing output, incomplete reference coverage, or an otherwise non-failing comparison without an opportunity to demonstrate improved KEEP safety or positive baseline repairs is `INDETERMINATE`. The gate requires case-level retention regardless of the marginal change in accuracy.

If the baseline alters at least one KEEP window and the candidate preserves none of those windows, a complete run fails the improvement condition. In an incomplete run, retain any known adverse flips in the per-stratum record alongside the overall `INDETERMINATE` status.

The gate evaluates the observed test set. If zero adverse events occur in 24 independent, identically distributed units, even the idealized one-sided 95% binomial upper bound is about 11.7%. In a matched purposive challenge set, exchangeability with real deployment inputs is unestablished. For a later population claim, freeze a sampling frame, the practically meaningful difference, a source-cluster inference procedure and a supported sample size before data collection. Report assumption-dependent uncertainty separately from the finite gate.

## Verification before natural replay

Check the paired-count identity and the implication from zero candidate regressions to retaining every baseline success in Lean. Compare the production tally with a row-wise reference calculation. Exercise the configured scorer through planted retention and one prevention, a new false alteration, a lost split despite aggregate gains, a lost merge, an always-KEEP engine, missing outputs and short reference coverage. A validated counts file or a compiled proof does not by itself validate the language references.

The paired-count and retention proofs compile with Lean 4.8.0 on Linux and Lean 4.36.0 on Windows. The scorer returns the signed difference in success rates for each fully observed stratum and `null` for an incomplete stratum.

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
