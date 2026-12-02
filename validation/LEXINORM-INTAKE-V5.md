# Technical-prose blind review intake, version 5

Version 5 contains 72 source-screened windows across 48 blocks and 63 repository identifiers. The strata contain 24 KEEP, 24 SPLIT and 24 MERGE windows. Every case has an original-revision notice record. Human adjudication remains **0/72** and the prospective checker comparison remains **INDETERMINATE**. [Registered protocol](LEXINORM-PAIRED-PROTOCOL.md) · [Aggregate status](lexinorm-paired-intake-status.json)

## Why four cases were replaced

The previous packet contained two KEEP cases without a complete applicable notice. One source declared a license in its documentation and package metadata. The other had no applicable declaration in the retrieved original material. The custodian checked the complete pinned source-tree inventories and available near-date or later upstream files. They supplied no complete notice applicable to the two original passages. [Version 4 record](LEXINORM-INTAKE-V4.md)

A separate audit against the actual context-development corpus identified two other KEEP cases in repositories previously used to develop the candidate policy. The protocol separates entire repositories and documented upstream lineages across development and assessment. The custodian retired those two cases regardless of their file-level notice evidence. [Development source manifest](lexinorm-software-source-manifest.json)

Each substitute comes from a different previously unused repository, retains the original SPLIT mate and has component and total lengths within one letter of that mate. The 68 unaffected witnesses and presentations were carried forward exactly. The replacement screen used original technical prose from frozen documentation revisions. It considered manual context, plausible closed spellings, independently recoverable source files and applicable notice records. It collected neither checker outcomes nor human judgments. Selection is purposive and the screen favors documented open-source technical prose.

## Independent checks and review handoff

The final packet was checked against recorded historical repository, unsigned edit-family and window hashes, including the recorded context-development repositories. In a separate reconstruction of all 72 reference hashes, the 274 cross-block case pairs involving a substitute produced no exact normalized overlap or shared four-word sequence across input and target variants. Short paraphrases, undeclared mirrors and unrecorded source exposure remain outside these checks.

The custodian prepared two independently ordered blank review copies. Each copy has one CSV, instructions, and original-source notice and attribution material. The 72 case bindings refer to 67 distinct notice files and excerpts, including applicable companion notices found in the pinned revision. Each attachment was checked for all original and candidate target windows, including normalized forms. Use the recorded attribution and accompanying terms for any authorized handoff. Repository notices and bounded companion checks leave case-specific third-party rights outside their verified scope. Review copies, authorizing records and case data are handled privately.

The witness SHA-256 is `1d561cd7a43c81021ecd2dc233fdc6c8c436781c090fb1ab77d6ed59c325b69a`. The revision manifest SHA-256 is `e43ee2ad4ecd78b48e9f720aa955bb26a38b44e5fe41fa15e6718a0738a1ba26`. It binds both prior review sheets, the prior witness, the exclusion ledger and the separate source and notice audit records. [Builder](extend_review_intake.py) · [Review validator](lexinorm_review.py)

```bash
python validation/extend_review_intake.py --replace-keeps --prior review-v4 \
  --manifest v5-manifest-private.json --exclusions external-exposures.json --output review-v5
python validation/lexinorm_review.py --witness review-v5/custodian-key.json \
  --sheet-a review-v5/reviewer-A.csv --sheet-b review-v5/reviewer-B.csv
```

Rebuilding in a fresh directory reproduced all five packet files byte-for-byte. The validator returned code 2 because both review sheets are blank. Obtain two independent human judgments for each case and retain their disagreements before adjudication. Use the registered exclusion and replacement procedure if either reviewer identifies unsuitable text. A separately frozen checker policy and a fully adjudicated, sealed reference are prerequisites for prospective comparison.
