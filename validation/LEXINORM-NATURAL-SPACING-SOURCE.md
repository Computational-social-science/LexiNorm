# Natural English OCR spacing source: intake and reservation decision

Assessment date: 2 December 2026. Scope was source metadata and official documentation only. No corpus archive was downloaded, and no LexiNorm output was scored. This record does not create a blind holdout.

The subsequent archive audit verified all 600 pair identifiers and froze a whole-newspaper-family split without reading transcription or OCR payloads. Its 580 holdout excerpts come from three families. It preserves the unresolved crosswalk to the British Library material in ICDAR. [Subsequent frame and scope](LEXINORM-BLN600-FRAME.md)

## Decision

No blind prospective reserve is qualified from the examined sources. BLN600 does have a reproducible, immutable v2 source locator and provider checksums, so public availability alone is not a reason to exclude it from a future, frozen external evaluation. Before it can be called source-disjoint from LexiNorm development, the document identifiers in its metadata must be checked against the already used English sources; that check requires archive metadata not exposed in the DOI API record. The archive payload was not fetched and no scoring was performed.

The intake did advance source evidence: OverProof documents a genuine human-correction provenance path for English historical newspaper text, while also documenting why its largest Trove subset is not reliable gold; BLN600 documents a distinct paired OCR/manual-transcription source with edition metadata and explicit use restrictions. Neither fact alone qualifies its public examples as unseen test data.

## Candidate assessment

| Candidate | Natural paired evidence | Reservation result | Main reason |
| --- | --- | --- | --- |
| OverProof Dataset 2, Sydney Morning Herald/Trove, 1842–1954 | Official documentation says 159 articles were selected from the Trove correction population and individually examined and corrected to a ground-truth standard. Dataset 1's OCR and current text derive from authentic public correction histories, but its curator explicitly documents missed errors, line movement, editorial changes and added content, and says it was not suitable for meaningful correction-performance evaluation. | Not reserved on this intake | The public page does not provide a version-pinned corpus asset, file manifest/checksum, or explicit corpus reuse license. The page identifies a selection rule by Trove article-ID suffix `000`, but not the exact selected IDs. HIPE documents an OverProof source family; exact overlap between its data and this 159-article subset is unverified and must be checked before a claim of source independence. |
| OverProof Dataset 3, Library of Congress/Chronicling America, 1871–1921 | Official documentation says 49 articles from five newspaper titles were selected and manually corrected against page images. This is natural historical print OCR and a human transcription reference, not synthetic corruption. | Not reserved on this intake | No immutable corpus locator/checksum or explicit license for the assembled OverProof annotations was established. HIPE documents an OverProof source family; whether the LoC subset overlaps that released split is unverified. |
| BLN600, Gale British Library Newspapers parts 1–2 | The corpus DOI record describes human transcriptions of 600 images; its file-tree description separates `OCR Text/` and `Ground Truth/` and identifies `metadata.json` as linking GALE document IDs to publication information. | Metadata-pinnable for a frozen external evaluation; source-disjointness is unresolved | Figshare API identifies version 2 (`10.15131/shef.data.25439023.v2`), published 2024-09-24, with exact archive URL, byte size and MD5. Its description reports corrections to two Lloyd's Weekly issue IDs from v1. It grants release under CC BY-NC-ND 4.0 and reports express Gale and British Library permissions for the corpus components. The DOI record does not expose document IDs, so overlap with LexiNorm's already used British Library/IMPACT material cannot be assessed from this metadata response alone. |

## What these sources establish about the scientific gap

The upstream documentation supports the existence of natural English OCR errors paired with human correction. It does not establish that an automatic method is reliable specifically for word-boundary decisions, nor that a policy transfers to unseen newspapers or editions. OverProof's broad Trove set has partial, non-exhaustive user corrections and cannot be treated as exact line-level gold. Its smaller corrected subsets address some of that issue but their exact assets and rights remain unresolved. BLN600 has a versioned archive and exact provider checksums, making it reproducibly identifiable without inspecting text. Its title/article IDs still need to be compared with LexiNorm's used-source inventory before source-disjointness can be claimed. Public availability or prior research use is not, by itself, evidence of overlap with LexiNorm policy development.

Any eventual result would concern the named historical OCR sources and the spacing-only protocol; it would not establish transfer to modern documents or other OCR engines.

## Evidence and lineage details

### OverProof

The primary source is the [OverProof evaluation documentation](https://overproof.projectcomputing.com/evaluation). It describes Dataset 1 as 30,301 Sydney Morning Herald articles selected from Trove according to a high correction-line threshold, and explicitly warns that correction histories can leave errors, alter line boundaries, change words, and add content. It says this set was abandoned for meaningful correction-performance evaluation. Dataset 2 is a subset of 159 articles selected by Trove article-ID suffix and manually checked/corrected as ground truth. Dataset 3 is 49 hand-corrected articles from five Chronicling America titles. The documentation is mutable and the reviewed page gives no content-addressed corpus release or SHA-256 manifest.

The [HIPE-OCRepair participation data documentation](https://github.com/hipe-eval/HIPE-OCRepair-2026-data/blob/bd463f7e340280473d9e5bab5e231f4922ea1a3b/README-Participation-Guidelines.md) identifies OverProof as an English source family within a public OCR-correction benchmark. This establishes source-family presence, but not whether the 159 SMH or 49 Chronicling America subset appears in a particular HIPE split. That exact overlap remains unverified.

The OverProof page locates source material to Trove and the NLA's correction history, but no rights statement for redistribution or reuse of the assembled pair files was found in the reviewed official documentation. Rights to Trove source material and rights to a downloaded/compiled evaluation artifact must be checked before any future payload acquisition.

### BLN600

The primary source is Booth, Thomas and Gaizauskas (2024), [BLN600: A Parallel Corpus of Machine/Human Transcribed Nineteenth Century Newspaper Texts](https://eprints.whiterose.ac.uk/id/eprint/217296/), with dataset DOI [10.15131/shef.data.25439023](https://doi.org/10.15131/shef.data.25439023). The provider's [Figshare article metadata](https://api.figshare.com/v2/articles/25439023) resolves to v2, [version metadata](https://api.figshare.com/v2/articles/25439023/versions/2), and [version history](https://api.figshare.com/v2/articles/25439023/versions). Version 2 DOI is `10.15131/shef.data.25439023.v2`, published `2024-09-24T12:15:45Z`. Its `BLN600.zip` is file ID `49365928`, size `68051422` bytes, MD5 `59fda268d1f13d38a1d17754670a3ae5`, at `https://ndownloader.figshare.com/files/49365928`. The provider lists `readme.md` (ID `49365925`, 4,902 bytes, MD5 `a0f41f21f152c8aba350be047eaba2ad`) and `LICENSE` (ID `46347952`, 19,127 bytes, MD5 `c70f85fe39eb601f25b595299c688bfd`) with it. These are provider-supplied file checksums; payload bytes were not fetched or independently rehashed.

The provider description states CC BY-NC-ND 4.0 and says express permission was granted by Gale for the OCR excerpts and by the British Library for images; the Figshare record says publicly accessible with no additional access stipulations. These are corpus access and reuse terms, not an instruction that local non-commercial analysis requires redistributing modified data. Do not redistribute corpus text or a transformed copy under a broader license. A non-commercial, input/reference-separated evaluation may be planned against the pinned source, with derived output handling reviewed against the provider terms. The exact archive file path for the input/reference members, document-level title/issue identifiers, and overlap with LexiNorm's used English/IMPACT material remain unverified until permitted archive metadata is inspected. The record itself can be reserved by DOI v2 and file checksum now, but it cannot yet support a source-disjoint claim.

## Reservation gates still open

Before reserving any natural-source subset, an intake should establish all of the following from official metadata before opening pair payloads:

1. For BLN600, the DOI v2 archive and archive MD5 are now pinned above. Before evaluation, inspect the permitted archive listing only and freeze selected member names/hashes plus input/reference schema without exposing pair payload to the policy.
2. Permission for the planned acquisition, processing, evaluation, and any derived artifacts, recorded per component (OCR, corrected text, and image if used).
3. Group editions, issues and related articles. Screen against the ACL, ICDAR and other source records actually used in LexiNorm development or selection. Record any known exposure through an evaluated model or prompt, and retain unknown training overlap as an uncertainty.
4. A published, fixed rule selecting documents without consulting OCR text, reference text, edits, or scores; input/reference separation must be verified against schema documentation before model access.
5. A spacing-specific annotation protocol that separates natural split/merge mistakes from justified editorial changes, line reflow, punctuation normalization, missing content, and unresolved references. Ambiguous cases must be excluded or retained as explicitly unscored.

Until the BLN600 member listing, document-group exclusion check, and evaluation schema are frozen, describe natural-reference transfer as untested. No separate reservation JSON is emitted in this source-intake task.

## Scope of source inspection

The OverProof documentation rendered examples and published evaluation values during the metadata review. The examples and values were excluded from source selection and LexiNorm scoring. For BLN600 the review covered the provider's article and version metadata. The archive contents and the overlap of its issues with previously used material remain unexamined.
