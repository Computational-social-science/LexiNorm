# LexiNorm closed-compound protection protocol

Preregistered 2026-12-01 before replay. Test whether a split veto reduces changes to reference-corrected English windows while retaining successful boundary repairs. The unit is one human-authored revision in a distinct repository. The primary estimands are paired discordant counts on the fixed sample. Use the archived GitHub Typo Corpus with the previously recorded SHA-256. Report the optional source-clean compound challenge separately from the gate.

## Arms and decision

Compare the historical adapter, lightweight checker, join-only checker, current unique-cut join-and-split policy, and two new veto policies with joins and splits enabled. Hold dictionaries, interpreter, dependency versions and normalization fixed as in the boundary protocol. The compound guard uses exact whole-token membership in the installed SymSpell English unigram, SHA-256 `68e9dc81c7e73bd7310b57e516ecaea0d8b6387ff71344a57c04174650a407a7`. The phrase policy requires an exact positive adjacent-pair entry in the configured phrase dictionary. Apply each veto only after structural ambiguity and overlap arbitration.

Use the earlier five migration gates on 24 ordinary, 24 split and 24 join cases. Exact total and exact boundary repair must meet historical counts. Changes to reference-corrected windows must be at most the lightweight count. Exact splits must meet historical and exceed join-only counts. Exact joins must meet join-only counts. Additionally require zero newly altered reference-corrected windows relative to lightweight and zero losses of exact unique-policy split or join corrections at the case level. A safety opportunity is a window altered by unique and preserved by lightweight. Require at least one such window preserved by the alternative, with zero reverse discordance relative to unique, for a positive safety claim. With no opportunity on the fixed sample the safety claim is indeterminate. Report every arm and both loss directions even if no policy passes. Treat missing output, absent quotas and exact boundary outcomes outside the measured structural proposal set for the three split policies as indeterminate. Compare the optional source-clean compound challenge with the same paired counts and its own denominator. The two old false changes and the three old split successes are diagnostic only.

If more than one policy passes, prefer the one with fewer reference changes and then more exact corrections. An exact tie leaves the choice open. Stop after one complete sealed run. Report paired discordance and exact conditional binomial evidence under an exchangeable-sign null. The selected fixed sample supports no population estimate. [Earlier protocol](LEXINORM-BOUNDARY-PROTOCOL.md)

## Controls and independence

Freeze revisions, dictionary and corpus hashes, reference IDs and unsigned families before collecting predictions. Require distinct repositories and unsigned edit families across the primary reservation and exclude prior exposed sets symmetrically. Preserve approval and locatable source anchors without publishing raw text. The reference comes from source revisions and was selected independently of checker outcomes. The archive and dictionary construction may have shared public sources, so the result concerns case selection and the recorded resources.

Plant a successful split and a successful merge, an introduced clean edit, a lost unique-policy exact repair, a zero-opportunity case, an exact repair without a legal structural proposal and a missing arm. Verify the paired-count identity and the veto implication in Lean. Test the actual dictionary files and production constructor on a separate synthetic smoke replay before the seal is opened for predictions.

## Pre-replay reference audit

An initial reservation was retired without predictions after the audit found overlap with the previous boundary shortlist. Before replay, a new scan reserved 24 split and 24 ordinary spelling cases with no repository or symmetric edit-family overlap against 288 rows across the two prior shortlists. All 48 archive locators were verified. The final seal contains no merge or source-clean challenge cases. The source-labeled windows support a descriptive replay against upstream edits. The scientific promotion decision remains `INDETERMINATE` because the full independently adjudicated reference is missing. [Reservation and source locators](lexinorm-compound-reservation.json)

## Replay the descriptive sample

From a full LexiNorm checkout, set `corpus` to the pinned archive and `dictionaries` to the pinned local dictionary directory. Set `seal` and `results` to new local paths. The seal contains the normalized windows and is kept local.

```bash
export PYTHONHASHSEED=0
lean validation/CompoundProtection.lean
python validation/lexinorm_compound.py controls
python validation/lexinorm_compound.py seal --corpus "$corpus" \
  --reservation validation/lexinorm-compound-reservation.json --output "$seal"
python validation/lexinorm_compound.py run --descriptive-only --seal "$seal" \
  --seal-sha256 4e4e6c58645d938e7b18ee40eb64a9ca38891b3ce8a1bf3b6a0d94d15998c330 \
  --candidate-commit f1f9309ab8fe589fd4644ff7033e3df65dd0d330 \
  --data-dir "$dictionaries" --output "$results"
```
