# Can a spelling-policy developer learn from earlier experiments?

**Design decision, 1 December 2026.** A development-only trial of self-improvement memory (SIM) is feasible in principle. The available evidence supplies a useful first memory entry. LexiNorm has yet to demonstrate that memory improves the next policy. The operational dashboard's automatic repair of generated files addresses a separate engineering task.

## What would transfer

In continual recursive self-improvement (CRSI), an optimizer continues changing a task harness after a compatible task environment or model changes. In SIM, it can consult a chronological record of earlier diagnoses, interventions, predictions, outcomes and their context. The proposer and selector see development feedback. The benchmark evaluator holds back the assessment feedback. The authors' most informative comparison paired ten independently obtained coding harnesses. With the same starting harness in each pair, full SIM won nine pairs and gained a mean 2.36 score points (reported 95% CI 1.05 to 3.68). Other domains had one run per condition. The improvement combines inherited memory with updates on the new task. [Yu et al., v2, §§3–4, Table 3 and Limitations](https://arxiv.org/html/2611.18856v2#S4.T3)

For LexiNorm the task solver is the spelling checker. The optimizer would propose changes to a narrowly scoped, opt-in boundary decision. The memory belongs to the developer of that policy. An eligible transition would keep the candidate interface fixed and change the technical-prose source family. Proposed revisions could be replayed and discarded without changing defaults. Automatically writing dictionary entries during correction would be a different intervention.

The versioned source assessment links the figures, tables and evaluation rules and records the independent arithmetic check. [Source assessment](LEXINORM-CRSI-SOURCE.md)

## A first entry from exposed development evidence

| Field | Retrospective example |
| --- | --- |
| Problem | Unique-cut splitting altered two attested closed terms. The same policy also repaired seven known missing-space examples. These nine cases had already informed development. |
| Intervention | Require positive evidence for the proposed two-word phrase. The rationale was that neither erroneous split had a positive historical phrase count. |
| Prediction before execution | The earlier report proposed the check. It did not freeze a quantitative prediction for these nine cases. Leave the prediction missing. |
| Observed | The rule prevented 2/2 known false splits and retained 0/7 known exact splits. The lexical guard prevented 0/2 and retained 7/7. |
| Transfer hypothesis | Missing phrase evidence can occur for valid repairs as well as false splits. A veto based on relative closed/open support in comparable contexts might distinguish them. Sparse support should leave the baseline decision in force. |
| Provenance and use | The engine revision, dictionary versions, policy definitions and development denominators are in the linked records. This entry can inform the design of new proposals. |

[Original diagnosis](LEXINORM-BOUNDARY-RESULTS.md) · [Development comparisons and engine revision](LEXINORM-COMPOUND-RESULTS.md)

## Continuation recorded on 1 December 2026

| Field | Context-veto attempt |
| --- | --- |
| Match to prior diagnosis | The same unique-cut policy confused valid closed terms with missing spaces. Requiring positive open-phrase evidence had removed genuine repairs. |
| Proposed intervention | Veto a split after overlap arbitration when either adjacent word supports the closed form in at least two distinct development documents and neither available side attests the open form. With sparse evidence, keep the baseline decision. |
| Prediction and criterion before execution | Contextual attestation would prevent at least one of the two known false splits while retaining all seven previously exact missing-space repairs. |
| Observed | The candidate prevented 0/2 false splits and retained 7/7 exact repairs. Direct scan confirmed zero vetoes across 20 eligible proposals. On the 72 exposed historical pairs, the baseline and candidate each produced 23 exact corrections and changed 18 reference-corrected windows, with no discordant pairs on either measure. |
| Diagnosis after execution | Neither closed token occurred in any of the 164 extracted Django and Kubernetes documents, even when the post hoc coverage check dropped all neighbor constraints. This corpus could supply no positive closed-form evidence for either term under the registered rule. |
| Disposition | The attempt failed the frozen development criterion and received no promotion. Keep the failed prediction in the record. A subsequent proposal can test lexical coverage on independently sourced development material before attributing failure to a choice of adjacent words. |
| Provenance and evidence scope | The criterion was frozen at `a66a5d9` and the implementation, corpus manifest and replay were frozen at `9c044b9`. This is one development attempt on exposed cases. Comparison of memory strategies remains pending. |

[Frozen comparison and replay](LEXINORM-CONTEXT-DEVELOPMENT.md) · [Verified outcomes](lexinorm-context-development-results.json)

## Follow-up with a replacement corpus

The next registered attempt changed the corpus while preserving the decision rule, candidate identities and scoring threshold. It tested whether RFC terminology would enable at least one protection among the two historical false splits while retaining seven prior repairs. The 990-document corpus yielded zero vetoes on the same 20 proposals. Both closed terms were absent even from the raw documents. Retain the failed coverage prediction with the earlier entry. For the next attempt, distinguish introducing evidence for an unobserved term from changing how already attested forms are selected. These consecutive engineering decisions share the same exposed cases and provide no comparison of memory conditions. [RFC protocol](LEXINORM-RFC-CONTEXT-PROTOCOL.md) · [Independent result](LEXINORM-RFC-CONTEXT-RESULTS.md)

## Software evidence and OCR transfer

The earlier coverage failures motivated the switch to software documentation. Before querying that corpus or scoring either assessment, protocol `bdebd1b` registered the development target of preventing at least one of two known false splits while retaining all seven prior exact repairs. It specified how to measure output differences on the ACL OCR partition and gave no directional OCR prediction. The corpus, index and replay programs were frozen at `d42e619` before outcomes. [Software-context protocol](LEXINORM-SOFTWARE-CONTEXT-PROTOCOL.md) · [Replay provenance](LEXINORM-SOFTWARE-CONTEXT-RESULTS.md#replay)

Each guard prevented 1/2 known false splits and retained 7/7 prior exact repairs. Both protected the attested `backported` window. `transcompiler` remained unattested and was still split. The extra whole-term veto changed neither whole-window score. Across the three checker arms, outputs differed on 0 of 1,000 ACL input sides (500 corrupt inputs and 500 spacing references). The common checker path changed non-space characters on 283 of the 500 corrupt inputs under a spacing-only reference. [Verified technical and OCR outcomes](LEXINORM-SOFTWARE-CONTEXT-RESULTS.md)

The next prediction comes from those outcomes. On a new spacing-only development set, compare the same boundary configuration with spelling edits enabled versus disabled. Predict more paired gains than losses in exact restoration of corrupt inputs with spelling disabled, and report space-gap errors separately where both outputs preserve the reference's non-space characters. Equal or fewer gains than losses would refute the exact-restoration prediction. Use this episode to guide development proposals only. The exposed comparisons leave the effect of memory untested. [SIM source assessment](LEXINORM-CRSI-SOURCE.md) · [Separate prospective protocol](LEXINORM-PAIRED-PROTOCOL.md)

## How to test whether the memory earns its cost

The next attempt tested the recorded spelling-stage prediction on an external author test split after freezing the four arms. Among 446 rows with development-disjoint source identifiers, boundary-only gained 116 exact lines and lost zero relative to combined. It gained three and lost four relative to unchanged. This supplies an observed outcome for the prior prediction and a reason to investigate missing boundary proposals. All four arms used fixed policies. Measuring whether providing this history to a future optimizer improves its choice still requires the paired memory experiment below. [Protocol](LEXINORM-SPACING-FACTORIAL-PROTOCOL.md) · [Observed outcomes](LEXINORM-SPACING-FACTORIAL-RESULTS.md)

1. **Form matched continuations.** For each independently developed source policy, freeze its revision and source history, then fork it into three isolated sessions. Supply the same base policy and target-development observations to each. Give arm A ordinary within-run history, arm B that history plus problem names, and arm C that history plus full SIM. B and C keep their assigned memory format when appending target attempts. The primary contrast is C versus A. B tests whether the names alone explain any gain. A later inherited-only versus updates-only ablation could distinguish the two components of full SIM.
2. **Control the opportunity to improve.** Pin verified self-hosted proposer and selector weights, dictionaries, allowed edit surface, target inputs, search budget, candidate executions and stopping rule across arms. Set equal context and compute ceilings, record consumed tokens, wall time and evaluated candidates, and keep separate working copies and fresh conversations. Log proposed changes and predictions before execution. Preserve missed predictions and superseded edits with their provenance. An empty-memory reader must have no other path to retrieve the prior diagnosis. Hold the evaluator, reference collector, quotas and promotion criteria outside the writable surface.
3. **Reserve two kinds of evidence.** Use a separate, non-overlapping development assessment set with clean compounds, genuine splits and genuine merges. Seal its labels with an evaluator before optimization and return no assessment feedback to any arm until all final candidates have been frozen. Only target-development feedback enters memory. Exclude the prospective 72-case study, its review sheets, filenames, hashes, candidate outputs and interim summaries from every optimizer session. If those boundaries cannot be enforced, defer the experiment.
4. **Define success at the right unit.** For each frozen final policy assign 1 if it passes the same finite preservation-and-retention rule against the common unique-cut checker on the complete development assessment, and 0 for a determinate failure. Compare the mean paired difference between C and A across independent source-policy runs. Show all discordant pairs, the C versus B contrast, resource use and per-stratum adverse flips. Incomplete references, missing executions or absent baseline repair opportunities leave the primary comparison indeterminate. Reusing one assessment set limits inference to that set. Several revisions of one source policy do not provide independent runs.
5. **Set the decision before the first run.** Size the source-run pairs for a predeclared minimum worthwhile advantage and plausible discordance, freeze a paired uncertainty method and a compute ceiling, and independently verify the scoring rule and its Lean property. Exercise known-success, lost-repair, missing-stratum, empty-memory and deliberately leaked-input controls on the actual pilot path. Stop at the frozen budget. Keep the equal-budget comparison inconclusive if achievable precision is insufficient. Even a favorable pilot yields a candidate for the separate single-use prospective gate.

## What would change the decision

Start the pilot when the optimizer can run locally with pinned weights, the separate development assessment and independent runs can be reserved, and an external evaluator can verify isolation. Repeated proposals becoming cheaper would support an engineering-efficiency claim. Better held-out preservation at the matched budget would support a policy-development claim. New false edits, lost repairs, leakage, or equal outcomes with higher cost each have a distinct interpretation. The current matched boundary study still requires its own independently adjudicated references. [Prospective protocol](LEXINORM-PAIRED-PROTOCOL.md) · [Current intake](lexinorm-paired-intake-status.json)
