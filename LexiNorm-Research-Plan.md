# LexiNorm Research Plan

## Research question

Can a conservative English spelling corrector repair word boundaries while preserving valid closed compounds and other correct text?

## Method at a glance

Matched replays isolate spelling, joining and splitting on frozen source revisions. The next study will pair attested technical compounds with genuine missing-space errors and separately test repair of erroneous internal spaces.

## Scope

The evidence covers fixed English school-writing and technical-prose windows and two ACL OCR partitions, using the recorded historical dictionaries. The OCR reference measures spacing while preserving other OCR errors. The external primary analysis excludes test documents represented in development.

## Next milestone

The source screen now covers all 72 planned technical-prose windows. Two independently ordered sheets contain the same 24 matched KEEP/SPLIT pairs and 24 natural MERGE candidates. No human judgments have been returned. The custodian should resolve the two incomplete source-notice records before external handoff, or replace those cases under the same reservation rules. Two reviewers then judge the windows independently and retain disagreements. Replace exclusions before sealing. On the OCR track the fixed-budget candidate tied unchanged input, and the unrestricted decoder introduced more errors than it repaired on the external ICDAR reference. The next development comparison must address damage on initially correct text. [Intake and evidence limits](validation/LEXINORM-INTAKE-V4.md) · [External result](validation/LEXINORM-RANKED-GAPS-RESULTS.md)

## BootLoops project planning

| Project decision | Evidence at this revision | Next decision criterion |
| --- | --- | --- |
| Can a spacing policy improve on leaving text unchanged? | The pooled proposal repaired three ACL development lines and damaged three. The unrestricted decoder damaged 550 scorable external gaps while repairing 60. | Keep this candidate out of the default pipeline. Compare protection of correct text and complete repairs at matched positive coverage on development data before reserving another external source. |
| Can a prospective checker comparison proceed? | All 72 windows have a source witness. Seventy have complete notice records. The two blank sheets contain zero human decisions. | Resolve the two incomplete notices and collect independent judgments. Seal a fully eligible reference and a separately frozen checker policy before the first comparison. |
| Can a local DECISION reviewer safely reduce human work? | The separate engineering probe exercised four planted examples. The prospective human reference has 0/72 adjudications. | On a separate blind sample, compare exact edits, coverage and false decisions against independent judgments at a prespecified harm margin. Preserve reviewer provenance. |
| Does access to improvement memory benefit the optimizer? | One developer-operated handoff rejected a candidate. Zero matched memory comparisons have been completed. | Reserve independent source-policy runs and a separate assessment, then compare ordinary, diagnosis-only and full history under the same budgets. |

At each milestone, update the decision with its observed result, provenance, remaining uncertainty and the reason for continuing or stopping. Operational self-healing, a successful replay and scientific acceptance are reported separately. [Spacing evidence](validation/LEXINORM-RANKED-GAPS-RESULTS.md) · [Reviewer qualification](validation/LEXINORM-DECISION-REVIEW.md) · [Memory protocol](validation/LEXINORM-SIM-FEASIBILITY.md)

## Evidence and limits

The completed Holbrook replay compared the historical checker with the refactor on 108 paired windows. Exact tagged-window corrections were 14/108 for both systems, changes to annotation-corrected windows fell from 7/108 to 3/108, and exact corrections in the boundary subset fell from 2/28 to 0/28. The overall migration gate therefore **failed** because the boundary condition failed, even though the other two conditions passed. The reserved sample contained seven proper-name occurrences across six names, with exact-token preservation of six by each system. Both missed boundary corrections belong to the same normalized edit family but appear in two different contexts. These are fixed-sample counts, not population estimates. The evidence covers normalized short English windows from one source and its supplied annotations, the historical custom-dictionary mode, and the recorded engine versions. It does not establish performance with the bundled default dictionary, optional NLP models, punctuation, other genres, or other languages. See [the recorded result](validation/RESULTS.md), [the frozen protocol](validation/PROTOCOL.md), and [Holbrook's source description](https://titan.dcs.bbk.ac.uk/~roger/corpora.html#holbrook).

## Study phases

### Phase 1 — conservative optional English joins

Use the two observed misses as development regressions. Add an optional adjacent-token join candidate that can only join neighboring tokens, keeps the original text as a candidate, and abstains when evidence is ambiguous. Do not silently enable the behavior for existing users. Measure exact corrections, false edits on clean controls, changed-token count, and the candidate ceiling. Keep historical single-token behavior as a comparator.

### Phase 2 — frozen independent evaluation

Prepare GitHub Typo Corpus v1 from a pinned source snapshot with annotation instructions written before system outputs are inspected. Annotators independently label intended corrections and clean examples. Group related examples by originating document, author, or repository before splitting so examples from one source cannot cross development, calibration, and test partitions. Record disagreements and adjudication separately. Keep candidate generation and ranking capped at a declared maximum, include an unchanged candidate, and report the ceiling and abstentions. Run the BootLoops protocol before empirical evaluation, including its falsifiable comparison, Lean proof of the material mathematical property, reserved independent references, and known-good and deliberately wrong measurement controls. Preserve protocol and replay evidence with the project.

The completed join replay reserved 72 natural pairs from 72 GitHub repositories. On the 24 merge cases, two reference spans were reachable and both were corrected. The historical baseline's three split corrections account for its boundary advantage. Treat the 72 observations as a fixed-set gate. Later sampling-based comparisons should predeclare precision, recall, false alterations and uncertainty by source. [Independent protocol](validation/LEXINORM-JOIN-PROTOCOL.md) · [Independent result](validation/LEXINORM-JOIN-RESULTS.md)

The combined boundary replay used 72 new repositories and excluded previously exposed edit families. The candidate improved exact boundary correction from 4/48 in the historical arm to 8/48. Reference distortions rose from 16/72 in the lightweight arm to 18/72. A more conservative decision for valid closed compounds is therefore the next development target. [Boundary protocol](validation/LEXINORM-BOUNDARY-PROTOCOL.md) · [Boundary result](validation/LEXINORM-BOUNDARY-RESULTS.md)

The next sealed descriptive replay contained 24 split and 24 ordinary spelling cases. Word-list protection kept all twelve unique-cut split successes, while requiring positive phrase evidence kept three. Both policies left the same nine reference windows changed as unique cut. Reserve an independently adjudicated compound safety set and a fresh merge stratum before evaluating a contextual keep-or-split rule. [Compound protocol](validation/LEXINORM-COMPOUND-PROTOCOL.md) · [Compound results](validation/LEXINORM-COMPOUND-RESULTS.md)

### Phase 3 — contextual restraint on independently adjudicated cases

Use the matched boundary protocol to recruit references from sources outside the previous exposed repositories and symmetric edit families. Label KEEP, SPLIT and MERGE using independent reviewers blinded to policy outputs. Match KEEP and SPLIT by source genre and span length, with one observation of each type per block. Assign each additional MERGE to a separate block. Freeze references, revisions, the budget and all operational veto thresholds before predictions. Recruit prospective candidates from source revisions while blinded to system outputs. Exclude examples used to design the policy or train annotators, together with their exposed source groups and edit families, from the final set. [Prospective paired protocol](validation/LEXINORM-PAIRED-PROTOCOL.md)

The first contextual veto preserved 0/2 known closed windows and retained 7/7 known exact split repairs on exposed development cases. Both closed forms were absent from all 164 development documents, and none of the 20 structurally eligible queries triggered a veto. This leaves open whether adequate corpus coverage can protect closed compounds without suppressing genuine repairs when the veto fires. [Contextual-veto development replay](validation/LEXINORM-CONTEXT-DEVELOPMENT.md)

A replacement corpus covered all 990 published RFCs in a contiguous range of 1,000 numbers. Neither known closed term occurred in any extracted document or in any raw RFC. The same 20 eligible proposals produced no vetoes; 0/2 false splits were prevented and 7/7 prior repairs remained exact. On these cases the document-frequency threshold cannot distinguish the candidates because the necessary lexical evidence is absent. [RFC result and source audit](validation/LEXINORM-RFC-CONTEXT-RESULTS.md)

Replacing the corpus with Git, Clang and CPython documentation supplied evidence for one of the two exposed errors. Among 508 distinct documents, 19 contained `backported` and two supplied its left neighbor. None contained `transcompiler`. Both the anchored and term-only rules prevented 1/2 erroneous splits and retained all 7/7 prior repairs. They each altered 17/72 reference-corrected windows versus 18/72 for unique cut; whole-window exact repair stayed at 23/72. The broader term rule made one extra veto without a further exact-window benefit. These results justify a controlled candidate comparison on additional independently labelled terms. They do not select between the guards. [Three-arm result](validation/lexinorm-software-context-results.json)

Across 500 OCR development sequences from 478 source files, unique cut and both guards produced identical outputs. Unchanged input matched the spacing reference on 297 lines and each full checker matched on 180. One of 203 initially inexact inputs became exact, while 118 of 297 initially exact inputs lost exactness. These outcomes motivated separating ordinary spelling from boundary edits on the same inputs. [Development scores](validation/lexinorm-acl-software-results.json)

The four-arm study isolated these paths and evaluated a preregistered prediction on a separate ACL test partition. On 446 rows from 424 source files absent in development, exact lines numbered 287 unchanged, 168 with ordinary spelling, 286 with only boundary edits and 170 with both. The boundary-only path gained 116 and lost zero against combined. It gained three and lost four against unchanged. It repaired 79 of 1,193 original space errors and introduced 21, leaving 1,135. These results motivated a development audit of the locations offered by the generator and the edits retained by arbitration. [Results and replay](validation/LEXINORM-SPACING-FACTORIAL-RESULTS.md)

The complete 500-line external partition also permits a historical comparison. Our unchanged baseline reproduced the authors' 62.0% sequence accuracy and their initial missing/excess space counts. Boundary-only reached 61.4%, while Bast et al. reported 79.8% for BID+ on those 500 lines. The 18.4-point gap motivates testing whether a more informative set of proposals is needed before adjusting veto thresholds. [Published Table 3](https://aclanthology.org/2021.conll-1.22.pdf#page=8)

The development candidate audit located that limitation. With the reference available for selection, only three of 203 originally inexact lines could be fully repaired, and production repaired all three. Of 1,560 necessary single-space operations, the raw candidates covered 93. The ten-line difference between the 300/500 oracle exact count and the 290/500 production count consisted entirely of avoidable changes to initially correct lines. This separates the generator's repair limit from the selector's remaining opportunity to preserve text. The 2026 HIPE-OCRepair competition independently documents deterioration on low-noise material using a different metric. Its metric cannot supply LexiNorm's exact-line preservation count. [Candidate results](validation/LEXINORM-CANDIDATE-CEILING-RESULTS.md) · [Literature assessment](validation/LEXINORM-HIPE-2026-SOURCE.md)

The fixed-set gate requires at least one prevented alteration and zero newly altered KEEP cases, with no loss of previously exact SPLIT or MERGE corrections. Missing or insufficient evidence yields `INDETERMINATE`. A passing finite gate supports a claim only on the sealed set. Confirmation of improvement outside it requires a separately powered sampling design and a defined target population. [Paired protocol](validation/LEXINORM-PAIRED-PROTOCOL.md)

### Phase 4 — future structured model research

Only after the conservative baseline has independent evidence, compare a weighted edit DAG against a normalized semi-Markov conditional random field. Specify the span vocabulary, segmentation, candidate generation, path normalization, decoding, and training loss before evaluation. Pseudo-log-likelihood scores are contextual ranking features, not normalized sequence probabilities. A shortest-path or Viterbi decoder is justified only when the chosen score decomposes over edges and any normalization term is handled consistently. Test split, merge, substitution, and KEEP decisions as separate strata.

### Phase 5 — bounded abstention hypothesis

Evaluate a whole-document KEEP-or-fixed-candidate gate. Define the loss on each annotated clean document as one if the selected output makes any false alteration and zero otherwise. For a fixed, nested family of candidate thresholds, this loss is bounded and non-increasing as the gate becomes more conservative. Apply conformal risk control only when calibration and future documents satisfy the stated exchangeability assumptions. For target alpha 0.002, 499 calibration documents per claimed exchangeable group is only the arithmetic floor implied by the finite-sample correction; it is not a guarantee of adequate power or group coverage. Predeclare what happens when a group has too few calibration examples. Do not claim guarantees across unseen languages, domains, or source groups.

## Later hypotheses

### Machine-assisted reference review

The proposed local DECISION reviewer has a distinct evaluation question. After the human panel has sealed its reference, compare exact edits and harmful overrides at matched coverage on a separate sample of source families. Track machine suggestions separately from verified human adjudications. [Reviewer feasibility and qualification](validation/LEXINORM-DECISION-REVIEW.md)

### Memory for policy development

One full-memory development continuation has now exercised a pre-evaluation proposal and a bound selection. The pooled gap candidate matched the old 3/203 coverage ceiling and gained three exact lines while losing three against unchanged. This triggered the registered decision to retain the incumbent. On a subsequent external evaluation, its unrestricted decoder repaired 60 scorable gaps and damaged 550 across 48 historical OCR files. A policy can be rejected on these results. An estimate of memory's effect needs independent matched continuations and a separate assessment sealed from the optimizer. No such matched pair is complete. [Development selection and replay](validation/LEXINORM-SIM-FEASIBILITY.md#what-has-actually-run) · [Ranked-gap result](validation/LEXINORM-RANKED-GAPS-RESULTS.md)

Test whether a developer proposing boundary-policy revisions benefits from a history of earlier interventions. On nine exposed cases, requiring positive phrase evidence protected both known closed terms and discarded all seven known exact splits. This tradeoff supplies an example with known outcomes and a missing prospective prediction. A proposed three-arm comparison isolates continuation with ordinary run history, with root-cause names and with full self-improvement memory. It needs its own development assessment, independent source-policy runs and an isolated local optimizer. The prospective paired boundary set remains reserved for its single frozen comparison. [Feasibility assessment and experimental decision](validation/LEXINORM-SIM-FEASIBILITY.md) · [Original CRSI/SIM study, v2](https://arxiv.org/abs/2611.18856v2)

### Additional model hypotheses

Entity grounding, an optional language-model backend, and an evolving lexicon remain hypotheses. Evaluate each behind an independently measured ablation. Entity detection may help protect known names but does not establish typo repair. A reranker may improve contextual choices but may also increase false alterations. Lexicon updates may improve coverage while admitting recurring errors. Do not promote any of these to an accepted contribution without independent references, controls, and source-level leakage analysis.

## Manuscript and evidence standard

Use the Nature Machine Intelligence Article requirements as the writing baseline. Structure the manuscript around the distinction between reachable edits and reliable selections. Report paired failures, discordance, resource versions, sample selection and reviewers' access to the evidence. Maintain distinct Data availability and Code availability statements. Document substantive use of language models in Methods. [Article format](https://www.nature.com/natmachintell/content) · [Submission materials](https://www.nature.com/natmachintell/submission-guidelines/preparing-your-submission) · [Reporting standards](https://www.nature.com/nature/editorial-policies/reporting-standards)

Tie each quantitative claim to a frozen run and each mathematical claim to an explicit property and proof. A manuscript update can include a negative or descriptive result with its denominator and limitations. The historical builder now recreates both frequency dictionaries byte-for-byte from local precursor files, and the 48-case descriptive result was reproduced from a clean clone. Before submission, resolve authorized access to the exact inputs, verify independent annotation and confirm authorship and declarations with the human contributors. A claim of general utility requires comparisons against suitable contemporary systems and evidence beyond the current fixed English samples. [Dictionary replay](validation/LEXINORM-DICTIONARY-REPLAY.md)

## Literature grounding

Goto et al. (BEA 2026) measured both the gain in precision and the cost in recall from voting on proposed edits. On CWEB-G, Llama precision rose from 19.8% to 37.9% while recall fell from 61.5% to 33.1%. For LexiNorm, report which correct repairs a guard removes alongside the false edits it prevents. Voting would require diverse proposals; repeated deterministic runs give the same edits. [Source assessment and scope](validation/LEXINORM-VOTING-SOURCE.md) · [Original Table 2](https://aclanthology.org/2026.bea-1.60.pdf#page=6)

Hassan's WNUT 2026 study of Urdu document conversion illustrates why the choice of denominator matters for a boundary checker. The high-confidence group contained 266 candidates, 226 with decisive silver labels and 219 judged correct. Its reported precision is 219/226 (96.9%). It recovered 219 of the 282 splits labelled correct across the sample (77.7%). The system and the silver labels both used corpus frequency. For LexiNorm, publish how many cases were presented, judged independently, deferred, and retained in each stratum before reporting exact-repair results. This makes uncertainty visible when restrictive settings suppress both false edits and genuine repairs. [Hassan, WNUT 2026, §5 and Tables 3–6](https://aclanthology.org/2026.wnut-1.1.pdf#page=5)

The December 2026 ecosystem check identifies a versioned engineering comparator for the technical-prose pipeline. The `typos` source-code spell checker released v1.53.0 with its November dictionary update. Freeze the release, configuration and dictionary if it enters a future comparison, and report both unchanged outputs and unsupported edits on the same windows. No comparative performance has been measured here. [Upstream release](https://github.com/crate-ci/typos/releases/tag/v1.53.0)

GECToR is a token-level sequence tagger with custom token transformations. Its paper includes operations that can insert or delete material, so it supports a careful comparison about split and merge capability rather than a claim that it is restricted to one-to-one substitutions. [Omelianchuk et al., BEA 2020](https://aclanthology.org/2020.bea-1.16/)

Conformal Risk Control controls the expectation of an explicitly specified bounded monotone loss under its calibration assumptions. It does not by itself establish the loss definition or distribution shift guarantees required here. [Angelopoulos et al., ICLR 2024](https://proceedings.iclr.cc/paper_files/paper/2024/hash/f3549ef9b5ff520a7e41ff3cc306ab2b-Abstract-Conference.html)

MultiGEC-2025 is a 12-language European multilingual GEC shared task with minimal-edit and fluency tracks. OmniGEC is a related silver-standard corpus collection for 11 languages and includes MultiGEC-derived material, so the two are not independent language-generalization benchmarks. Keep train, calibration, and test lineage explicit. [MultiGEC-2025 shared-task paper](https://aclanthology.org/2025.nlp4call-1.1/), [OmniGEC dataset paper](https://aclanthology.org/2025.unlp-1.17/)
