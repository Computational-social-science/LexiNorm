# Paper navigation

Use exact headings to locate current line numbers. Read relevant passages, not both complete documents. This index locates evidence; it does not summarize findings.

## Main paper — [paper.md](paper.md)

| Exact heading | Look here for |
| --- | --- |
| **3.1. Problem Formulation** | The optimization objective, agent harness, and outer-loop roles. |
| **3.2. Self-Improvement Memory** | The entry structure, pre-evaluation predictions, shared memory input, and update rule for selected edits. |
| **3.3. Continual RSI via SIM** | The source-to-target handoff and the four transfer conditions. |
| **4.2. Cross-Dataset CRSI** | Held-out results for benchmark changes across the domains in the main comparison. |
| **4.3. Cross-Model CRSI** | Transfer between model families and generations, and evaluation of a shared harness. |
| **4.4. Analysis: The Role of SIM in CRSI** | The ten matched TB2.1-to-TB4 continuations, paired effect estimates, and [Table 3 CSV](../assets/table/table-3.csv). |
| **Limitations** | Replication limited to coding, compatible interfaces, fixed optimizer procedures, and the scope of the SIM treatment. |
| **B.2. How Are the Splits Used?** | Evolve and held-out task allocation, what the optimizer can see, and rollout budgets. |
| **C.3. How Do the Four Methods Differ?** | The starting harness, available memory, and matched target resources for each arm. |
| **C.4. How Are Runs Reported and Repeated?** | Retained-harness scores, rollout versus optimization repeats, and paired tests. |
| **D.1. How Are Entries Matched?** | How the proposer matches diagnoses and how identical entries are merged. |
| **D.2. How Do the Proposer and Selector Use SIM?** | Prompt guidance on using prior diagnoses, reassessing edits, and weighting evidence across settings. |
| **D.3. What Does a SIM Record Contain?** | The JSON schema, attempt fields, provenance, aliases, and the meaning of accepted and missed. |
| **_F.2.2. Target: Feasibility and Solution Quality_** | Two selected P8 edits with unresolved predictions and the distinction between feasibility and objective quality. |
| Conversion notes | Source and license credits, the v1-to-v2 comparison, and conversion choices for figures, equations, and tables. |

For long sections, search a narrower subsection or prompt. Headings inside fenced quotations are source content, not document section boundaries.

## Supplementary information — [supplement.md](supplement.md)

| Exact heading | Look here for |
| --- | --- |
| Supplementary information | No separate supplement was supplied. Appendices A–F are in the main paper. |

For long sections, search a narrower subsection or prompt. Headings inside fenced quotations are source content, not document section boundaries.

## Assets

Figure and table captions in the documents link to the files below. Open only the needed image; for a table, read its header and relevant rows first.

- `assets/figure/`: main figures (JPEG).
- `assets/supp_figs/`: supplementary and extended-data figures (JPEG).
- `assets/table/`: main tables (CSV, or JPEG when transcription is unreliable).
- `assets/supp_table/`: supplementary tables (CSV, or JPEG fallback).

Asset paths are relative to the skill root. CSVs retain internal blank rows; captions and merged headers may also occupy rows. Consult the document notes before treating every row as data.
