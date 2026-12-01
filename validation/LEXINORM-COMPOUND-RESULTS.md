# LexiNorm closed-compound protection result

## Development replay

Both opt-in policies were evaluated with the recorded Python 3.14.2, SymSpell 6.9.0, editdistpy 0.1.6, and original dictionary hashes. The engine revision is `f1f9309ab8fe589fd4644ff7033e3df65dd0d330`. The development replay uses the two earlier candidate-only changes to corrected text and the seven earlier exact split repairs from the boundary record.

| Split policy | Known false edits prevented | Earlier exact splits retained |
| --- | ---: | ---: |
| Unique cut | 0/2 | 7/7 |
| Closed-word lexical guard | 0/2 | 7/7 |
| Positive exact phrase evidence | 2/2 | 0/7 |

The bundled lexicon did not contain either of the problematic closed compounds. A hard phrase requirement also removed every previously observed split success. These nine already-exposed cases inform design and have no weight in the new acceptance decision. [Earlier result](LEXINORM-BOUNDARY-RESULTS.md)

## Independent descriptive replay

The sealed sample contains 24 split and 24 ordinary spelling cases, with 48 distinct repositories and no symmetric edit-family or repository overlap with the prior shortlist rows. The archive scan yielded no eligible fresh merges under the fixed exclusions. The clean-side measure counts changes to upstream-corrected windows. All six arms completed, and the historical adapter reproduced 11 demo cases. Lean 4.8.0 compiled the paired-count and veto properties. All eight planted scorer controls behaved as specified.

| Arm | Exact correction | Exact splits | Changes to corrected windows |
| --- | ---: | ---: | ---: |
| Historical | 15/48 | 7/24 | 23/48 |
| Lightweight | 11/48 | 0/24 | 9/48 |
| Join-only | 11/48 | 0/24 | 9/48 |
| Unique cut | 23/48 | 12/24 | 9/48 |
| Closed-word lexical guard | 23/48 | 12/24 | 9/48 |
| Positive exact phrase evidence | 14/48 | 3/24 | 9/48 |

Both new policies left the same corrected windows changed as the unique policy. Relative to unique, the phrase rule lost nine exact splits and added none. The guard preserved all twelve split successes. An independent row-wise recount reproduced all counts and paired comparisons. [Reservation](lexinorm-compound-reservation.json) · [Case-level results](lexinorm-compound-results.json)

## Promotion decision

The promotion decision is `INDETERMINATE`. The replay lacks the registered merge stratum and a source-clean compound challenge. Neither policy showed a safety benefit on the 48 paired windows. Both remain opt-in.

Pair attested technical closed compounds with genuine missing-space errors in comparable contexts and obtain a fresh adjudicated merge set. Preregister a keep-or-split scorer that combines versioned technical lexical evidence with contextual evidence. Retain the case-level checks on successful repairs and newly altered correct text. [Protocol](LEXINORM-COMPOUND-PROTOCOL.md)
