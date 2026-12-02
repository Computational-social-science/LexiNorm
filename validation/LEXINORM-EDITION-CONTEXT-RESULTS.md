# Same-edition context added repairs and left the known error in place

In the frozen publisher regression, same-edition context retained every RFC repair and added three SPLIT and six MERGE repairs. All policies altered one of 96 clean passages. Veto and Combined failed the registered preservation gate. The comparison with another work gave opposite results by direction, leaving a specific benefit from same-edition context unestablished. The independent replay verified all three scientific failures. [Registration](LEXINORM-EDITION-CONTEXT-PROTOCOL.md) · [Primary counts](lexinorm-edition-context-results.json) · [Independent replay](lexinorm-edition-context-verification.json)

## Frozen comparison

The same 96 eligible works each supplied one publisher passage, one copy with a planted missing space and one copy with a planted extra space. Three of the 99 pinned editions had no eligible paragraph. The resulting 288 condition records represent 96 distinct works. We tested whether other body-matter paragraphs in the same XHTML can supply original-form evidence strong enough to stop an erroneous split, then whether their proposed-form evidence can also recover repairs uniquely made by the old controls. The chosen paragraph and any full ASCII letter-stream copies were excluded. A variant had to occur in at least two retained distinct paragraphs and outnumber the other variant. All 96 observed works supplied context in the same-work and donor arms. The donor for each work was the next eligible work in ASCII repository order, cycling at the end. [Frozen frame and prior observations](LEXINORM-CLEAN-CENSUS-RESULTS.md)

| Policy | Clean altered / edits | SPLIT exact repairs / edits | MERGE exact repairs / edits |
| --- | ---: | ---: | ---: |
| Frozen RFC | 1 / 1 | 6 / 7 | 28 / 30 |
| Veto from the same work | 1 / 1 | 6 / 7 | 28 / 30 |
| Combined from the same work | 1 / 1 | 9 / 10 | 34 / 36 |
| Combined with another work | 1 / 1 | 8 / 9 | 35 / 37 |
| Local ranking, matched to RFC issuance | 1 / 1 | 1 / 7 | 8 / 30 |
| Allocation control, matched to RFC issuance | 1 / 1 | 2 / 7 | 12 / 30 |
| Local ranking, matched to Combined issuance | 1 / 1 | 1 / 10 | 12 / 36 |
| Allocation control, matched to Combined issuance | 1 / 1 | 3 / 10 | 14 / 36 |

Every first number is a count among 96 eligible passages of that condition. The second is total edits issued. At Combined's edit budgets, it gained nine SPLIT repairs and lost one relative to local ranking and gained eight and lost two relative to allocation. For MERGE, it gained 25 against either matched control and lost three against local ranking and five against allocation. Combined introduced one incorrect gap change in each perturbed condition, versus nine and 23 under matched local ranking and seven and 21 under matched allocation, respectively. Each policy's single clean edit forced one altered passage. The altered passage was identical for RFC, Veto, Combined and donor context. Both local and allocation comparisons changed a different passage from RFC.

## Registered gates and decision

- **Veto failed.** It retained all six RFC-exact SPLIT and all 28 RFC-exact MERGE cases. The one known clean alteration remained.
- **Combined failed.** It retained every RFC-exact repair and added nine. It recovered neither of the two previous control-only SPLIT cases nor any of the four previous control-only MERGE cases. The local-only sets contained one case per direction and each was also in the corresponding allocation-only set. The one known clean alteration remained.
- **Same-work attribution failed.** Relative to the donor, Combined gained two SPLIT cases and lost one, then gained three MERGE cases and lost four. Clean preservation tied. The donor's issuance was one edit lower for SPLIT and one higher for MERGE. The matched budgets against local and allocation show selection gains on these artificial errors, while the same-work advantage remains unestablished.

Retain the incumbent. The next test should distinguish absent evidence for the original closed form from a contrast in counts that favours the edit. This existing regression can help diagnose that mechanism. A new preservation or transfer claim requires source-disjoint natural errors, independent attestations for valid closed forms and a frozen positive repair floor. The counts concern one passage per edition and planted spacing errors.

## Replay and verification

Commit `df2646b` froze the instruments, Lean implication and planted controls before scoring. The primary run finished in 7.40 seconds. Its report binds the pinned frame, prior census, previous matched replay, RFC index, software corpus and XHTML source manifest. Source text and coordinate witnesses remain local. The private witness SHA-256 is `4c3fbedf405cc5045a45e66ff08dcb0f0d4ffbf4c065d40a184f709ca69b48ae`.

Two iterator-consumption bugs stopped the verifier before it could compare results. Both corrections were confined to the verifier. The corrected run attested the original report and witness across all 96 works and 288 condition inputs, including the three failed gates. The attestation SHA-256 is `8fe0f66122eab17544315414c1d5adb9bf57cd976dea6fd4c5bd3ee0e80b29fb`. The replay checks implementation agreement on the exposed collection. It uses the same frozen model and inputs and supplies no additional transfer observations. [Verification record](lexinorm-edition-context-verification.json)

```bash
export PYTHONPATH=src:validation PYTHONHASHSEED=0
RUN=.local-data/clean-passage-v1
python -B validation/edition_context_policy.py --output "$RUN/edition-context-replay.json" --private-output "$RUN/edition-context-replay-witness.json"
python -B validation/verify_edition_context.py --report "$RUN/edition-context-replay.json" --private-witness "$RUN/edition-context-replay-witness.json" --output "$RUN/edition-context-replay-verification.json"
```
