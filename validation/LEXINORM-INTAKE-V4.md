# Technical-prose blind review intake

On 2 December 2026, the custodian completed source screening for 72 windows in 48 blocks. The packet preserves all 54 observations from version 3. Two blank sheets present the same cases in different orders. Human adjudication stands at **0/72**, and the prospective checker comparison remains **INDETERMINATE**. [Registered protocol](LEXINORM-PAIRED-PROTOCOL.md) · [Machine-readable status](lexinorm-paired-intake-status.json)

| Provisional screening stratum | Original cases | Added | Awaiting two independent judgments |
| --- | ---: | ---: | ---: |
| KEEP · preserve a valid closed term | 24 | 0 | 24 |
| SPLIT · insert a missing space | 24 | 0 | 24 |
| MERGE · remove an extra space | 6 | 18 | 24 |

## Where the additional cases came from

The search used the same pinned GitHub Typo Corpus archive as the preceding pass (SHA-256 `98219d275a49ad28fca832891876c255581b890d893b6d9c974ceb454ba2909d`). Its source is commit histories. A later revision supplies a traceable spelling change. Two independent readers must still decide whether its original use was an error in context. The custodian broadened the documentation search to technical prose in comments, docstrings and implementation notes, and allowed unrelated edits outside a uniquely matched focal window. The source screen used no checker outputs. [Original corpus](https://github.com/mhagiwara/github-typo-corpus) · [Hagiwara and Mita, LREC 2020](https://aclanthology.org/2020.lrec-1.835/)

| Source search | New MERGE cases retained |
| --- | ---: |
| Single-line prose in programming files, strict whole-line match | 13 |
| Source comment with another change outside the focal window | 1 |
| Docstring confirmed in the syntax trees of both complete revisions | 1 |
| Comment confirmed across multiple lines of the original file | 1 |
| Documentation window with uniquely located before and after text | 1 |
| Implementation note recovered from remaining file formats | 1 |

The strict programming-file pass examined 132,120 same-path edits and produced 71 initial matches. Removing 35 known exposures and three duplicates left 33 for screening. Eighteen underwent upstream retrieval and 13 entered the packet. Later passes covered some of the same source edits. Their totals cannot be added to estimate prevalence. A paper manuscript with unclear article-specific rights was held out. For the last slot the custodian gave priority to an authored manual or implementation note and broke a within-genre tie by the predeclared hash of the original locator. Purposive selection and the large share of programming comments limit transfer to other technical writing.

## Verification and blinding

For each of the 18 additions the custodian checked the parent-to-child revision relationship, then independently fetched the two complete source files and parent-revision notice, verified their digests and reconstructed the normalized window at the pinned lines. Each window differs by exactly one internal ASCII space. The 18 cases each introduce a new repository identifier and unsigned edit family. The complete packet contains 63 repository identifiers in 48 blocks. Several matched pairs intentionally draw on different repositories. Repository identity cannot exclude every shared author, mirror or document lineage.

A separate check reconstructed all 72 target hashes using only the original windows and allowed operations. All 54 earlier witness records and presentations were retained. Across the 1,125 cross-block case pairs involving at least one new row, neither a normalized whole-window collision nor a shared four-token sequence was found when comparing the original and target variants. Short or paraphrased passages can evade these checks. The two sheets contain 72 shared IDs, 70 positions in a different order and zero judgments.

The source custodian and assisting models saw provisional corrections during selection. Subsequent policy optimization must use an already frozen candidate or an isolated developer without access to the private cases, these intake conversations, or review feedback. Keep this reservation out of both SIM and DECISION development. Reviewers receive only their assigned presentation and original context. They should avoid revision histories and later versions. Where source history is visible alongside the original, the custodian can provide the pinned original context separately.

## Source terms and access

| Evidence at the original revision | Cases |
| --- | ---: |
| Complete notice recorded | 70 |
| License declared, full notice unavailable | 1 |
| Applicable terms unresolved | 1 |

An audit of the 54 older records verified all 54 original file locators. Of their 52 complete notices, 46 apply at repository scope, four have separately confirmed document scope and two appear in the document itself. The 18 new records each reference a complete notice. Retain attribution, accompanying notices and document-specific terms as applicable. Resolve or replace the two outstanding cases before external handoff. Individual source locations, proposed corrections and review artifacts remain with the custodian.

## Replay and next decision

The public builder extends an untouched blank packet using a custodian-held manifest and exposure ledger. It checks bindings, cross-block exclusions, the allowed space deletion and the registered quota. Raw source retrieval and the scope of the recorded terms are checked separately. The resulting witness SHA-256 is `6cd569a0465cd1fec38367359197e0444cc43d4ba529b6a72388e47789c851f5`. The manifest commitment is `4b72f9772a4cbc1c7578d9e364d3dc038f601f812b3d5d87d5daa4a347e743f2`. It also binds the prior notice audit and final-slot rule. [Builder](extend_review_intake.py) · [Review validator](lexinorm_review.py)

```bash
python validation/extend_review_intake.py --prior review-v3 \
  --manifest v4-manifest-private.json --exclusions exclusions.json --output review-v4
python validation/lexinorm_review.py --witness review-v4/custodian-key.json \
  --sheet-a review-v4/reviewer-A.csv --sheet-b review-v4/reviewer-B.csv
```

The blank-sheet validation exits with code 2. Preserve both independent human returns, adjudicate disagreements, and record ambiguous and excluded cases. If an exclusion leaves a stratum short, document and screen replacements before observing checker outcomes. The first paired replay requires the full independently adjudicated reference and frozen checker settings. No model accuracy, annotation equivalence or CRSI/SIM gain was measured by this intake.
