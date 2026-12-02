# Can another paragraph protect a correct boundary?

This prospective policy comparison is a development regression on the 96 eligible editions in the [completed publisher census](LEXINORM-CLEAN-CENSUS-RESULTS.md). The source of the single known false split helped motivate the question. Previously exposed passages can falsify the revision. Independent works and naturally occurring spacing errors are required to confirm it.

## Evidence available at prediction

Freeze the same three inputs per eligible work, the local gap generator, its high-confidence cutoff, the RFC endorsement and the candidate ordering from the census. Each prediction sees its own observed text. It can consult other body-matter paragraphs from the same pinned XHTML resource. This is an editorial-context experiment. A clean neighbouring paragraph may offer stronger evidence than a deployment on uncorrected OCR. Source documents, references and row-level decisions stay local.

Exclude the selected paragraph by its source ordinal. Also exclude paragraphs containing the entire target's normalized ASCII letter stream, ignoring case and spacing. Deduplicate remaining paragraphs after case and whitespace normalization. Exclude ineligible material such as line breaks, images, SVG and note references according to the extraction contract. This guards against copying the target or its spacing variants. Shared shorter passages and editorial style can remain.

For each eligible gap, form its closed token and its two open words at the original gap. Count distinct retained paragraphs containing each spelling as maximal ASCII words. The open pair requires adjacency with one normalized space. A spelling is favoured when it occurs in at least two distinct paragraphs and strictly more paragraphs than its alternative. Ties and insufficient evidence cast no vote.

## Policies and controls

- **RFC** replays the frozen decisions. **Veto** drops an RFC edit if the original spelling is favoured. **Combined** applies the veto and can add an originally unendorsed, locally high-confidence edit if the proposed spelling is favoured. With no local-context vote, both reproduce RFC at that position.
- **Shuffled** applies the combined rule using the next eligible work in ASCII repository order, cycling at the end. For each donor, omit its selected source paragraph and exclude copies of the receiving target. Compare the direction and identity of changes with the same-work rule.
- Replay the frozen local and allocation controls for the earlier RFC issuance. Also compare Combined with local ranking at its own positive edit count per condition and with the earlier allocation control applied at the new count. It matches the number of edits issued on inputs with exactly one locally high-confidence candidate and on inputs with multiple such candidates. It can select different works within those strata. At zero issuance a matched precision or ranking comparison is undefined.

## Registered decision

Each condition has 96 distinct work identifiers within this frame, with one observed paragraph per work. The three versions of a paragraph are paired. Record complete reference matches, changed clean paragraphs, issued edits, gains and losses by work and direction. Report the three works without eligible paragraphs separately.

1. Veto passes the regression if it reduces altered clean passages from one to zero and retains every RFC-exact repair by identity (six missing-space and 28 extra-space passages).
2. Combined must meet the same clean and identity gates and recover at least one previously control-only exact repair in **each** direction. The eligible recovery set is the union of the original local-only and allocation-only works for that direction, relative to RFC. Report each intersection and their union. Newly repaired unrelated passages cannot substitute for these cases.
3. A specific benefit from the same edition additionally requires better clean preservation or more complete repairs than Shuffled, with no worsening of either other directional repair count or clean preservation. A tie leaves attribution open. Differences in issuance require the matched controls above. An exact regression pass leaves prospective risk, multilingual transfer and natural OCR repair open.

Before real scoring, compile the Lean implication for edit-set subtraction and exercise a correct witness, a deliberately misleading witness and an insufficient-evidence control. Verify that a veto can remove a necessary repair. Seal the 99-work frame, the prior census and inputs. Replay coordinate decisions and context extraction by a separate implementation. A missing resource, changed prior digest or discrepancy invalidates the affected comparison. Use the cached source bytes and one frozen pass per arm with a verification replay. Stop at the registered outcome and retain failed predictions. Any extension to other XHTML resources or a different voting threshold requires a new protocol.
