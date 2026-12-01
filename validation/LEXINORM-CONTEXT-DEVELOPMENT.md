# Context-conditioned split veto on exposed development cases

## Frozen comparison, 1 December 2026

Can a checker use attested neighboring words to preserve at least one of two known correctly closed terms while retaining all seven previously exact missing-space repairs? Compare the unique-cut checker with the same checker plus a contextual veto. Use the original custom dictionaries with both experimental boundary flags enabled. The two arms differ only after structural proposals and overlap arbitration. The unit of measurement is a normalized English text window. These cases informed the question and cannot provide independent confirmation.

Use two versioned collections previously designated as development sources, Django `docs/topics/` at `fe7b7dc8b47937e6e4e7979a8b2ec1ba0fa122b2` and Kubernetes `content/en/docs/concepts/` at `0458d998eb8dec8fccfdf60f993cf87803504d05`. Select at most the first 100 eligible English documentation paths in sorted order per collection. Freeze a UTF-8 JSONL corpus, its extraction settings and byte digest before measuring the checker. The two spellings share the same corpus, normalization and counting unit. Count a two- or three-word sequence at most once per distinct normalized document. Two documents may share an author, project or boilerplate. Their count measures attestation and carries no statistical independence assumption. [Django revision](https://github.com/django/django/tree/fe7b7dc8b47937e6e4e7979a8b2ec1ba0fa122b2/docs/topics) · [Kubernetes revision](https://github.com/kubernetes/website/tree/0458d998eb8dec8fccfdf60f993cf87803504d05/content/en/docs/concepts)

For a structurally eligible split of `z` into `a b`, let `L` and `R` be the immediately adjacent eligible words. The left comparison counts documents containing `L z` and `L a b`. The right comparison counts `z R` and `a b R`. Match across horizontal ASCII spacing within a line, with punctuation marking a break. Normalize ASCII alphabetic words to lowercase. An unavailable neighbor contributes zero to both counts. Veto the split if the closed form occurs in at least two distinct documents on either side and neither available side attests the open form. No smoothing is applied. The threshold of two is a design choice to exclude single-document repetition. Freeze it for this experiment. Two single-document hits on different sides do not reach the threshold. On abstention the baseline decision stands. Other corrections in a window can still change its text.

### References and stop rule

The published boundary replay contains 72 upstream-corrected pairs. Pin its result bytes to `e495483759e440ab54e2f79776bb26986aa7c83615ad08580857330ed5419fa4` and its historical private reference bytes to `dddbe8c30fc7c249448c68b2bc0b82a5f10d1a06018073613bfc40a3db49ea02`. Select the two corrected windows that only the historical join-and-split arm altered relative to the lightweight arm, and the seven SPLIT inputs the join-and-split arm corrected exactly. Re-run all 72 pairs, each on both erroneous and corrected inputs. The new unique arm must reproduce the recorded per-case exactness and clean-change flags. Mismatch makes this comparison indeterminate. Report full-set achieved repairs, altered clean windows and both directions of any paired change. Record whether the two attestation conditions were met on the known false splits. The independent prospective packet stays outside the implementation, corpus build, controls and replay. [Published results](lexinorm-boundary-results.json) · [Prospective protocol](LEXINORM-PAIRED-PROTOCOL.md)

Before reading new outcomes, compile the Lean properties and test the actual builder, policy and checker on planted controls. Include a supported closed form, repeated copies of one document, open-form evidence, missing neighbors, cross-punctuation evidence and a proposed split that overlap arbitration blocks. Verify document counts by an independent direct corpus scan for the observed development queries. Stop after one complete frozen run. Record a developmental success only if at least one of the two original windows is preserved and all seven repairs remain exact. If neither is preserved, or a repair is lost, the development criterion fails. Missing references, inaccurate control measurements or a mismatching baseline leave the result indeterminate. Any modification to the corpus, matching rule or threshold is a new development comparison. This diagnostic cannot promote the policy to default.

### Corpus freeze before replay

Of 68 eligible Django topic files, 66 yielded prose. Of 189 eligible Kubernetes concept files, 98 of the first 100 yielded prose. Four empty extracts were skipped without replacement. The 164 input documents have 164 distinct normalized token-run signatures. The UTF-8 corpus contains 762,661 bytes with SHA-256 `3b6affc5bb19cdeae7c037fe3b44082085611f5ebcd847317cb54cf2fadd896c`. Its file-level provenance manifest has SHA-256 `33f9ea6bf83e6c3816f1800caffbfcac4a8036721b9ede881a8f297192cb4513`. Offline re-extraction reproduced both digests. Two builds under different Python hash seeds on the replay installation yielded the same SQLite SHA-256 `cce684e75420c90fa725ba72bd7660074cdddbb85ca96b585ffde07270a60430`. The extractor drops markup-bearing lines and respects physical line breaks. These choices limit which neighbors can be attested. None of the 72 historical case repositories has the same repository identifier as either training source. [Corpus extraction](lexinorm_context_corpus.py) · [Formal properties](CompoundProtection.lean)

## Frozen replay result

The developmental criterion **failed**. The veto preserved neither of the two known closed windows and retained all seven exact split repairs. Unique-cut replay matched the historical exact-repair and clean-change flags on all 72 pairs. The frozen implementation and corpus pins are in revision `9c044b959f6dd75d3647fd3fdfbf9c40ddafb613`. [Machine-readable result and independent verification](lexinorm-context-development-results.json)

| Outcome | Unique cut | Context veto |
| --- | ---: | ---: |
| Known closed windows preserved | 0/2 | 0/2 |
| Known exact split repairs retained | 7/7 | 7/7 |
| Exact repairs across all exposed pairs | 23/72 | 23/72 |
| Corrected windows altered across all exposed pairs | 18/72 | 18/72 |

Neither arm had a case-only exact repair or a case-only alteration of a corrected window. An independent direct corpus scan reconstructed 20 eligible queries and checked 64 document-frequency cells covering 52 distinct sequences. It confirmed zero vetoes. The independent scorer also checked both arms' outputs against the historical references on all 72 pairs. [Independent verification code](verify_context_counts.py)

For both known false splits, each available neighbor gave zero closed and zero open counts. One case had only a left neighbor and the other had both neighbors. A separate post hoc scan found each closed token in 0/164 normalized documents even when neighbors were ignored. Under the frozen counting rule, zero token support entails zero support for every anchored sequence containing that token. The corpus therefore provided no opportunity for the contextual veto to protect these terms, and the seven retained repairs give no evidence about safety when that veto does fire. This result is limited to exposed development cases. The independently adjudicated test remains pending. [Prospective protocol](LEXINORM-PAIRED-PROTOCOL.md)

## Replay commands

Use the reporting revision for all four commands below. It retains the frozen checker, corpus builder and replay from `9c044b9` and extends the independent verifier to check the public per-case summaries and post hoc token coverage. Use Python 3.14.2, `symspellpy==6.9.0` and `editdistpy==0.1.6`. Supply the pinned historical reference and three historical dictionaries whose SHA-256 values are in the result JSON. Set the four source and data paths below for your installation. Use a fresh private output directory for the trace, which contains historical source text.

```powershell
$djangoRepo = 'E:/sources/django'
$kubernetesRepo = 'E:/sources/kubernetes-website'
$reference = 'E:/private/sealed-private.json'
$dataDir = 'E:/private/historical-dictionaries'
$work = 'E:/private/context-replay'
$env:PYTHONPATH = (Resolve-Path src).Path
$env:PYTHONHASHSEED = '0'
python validation/lexinorm_context_corpus.py --django $djangoRepo --kubernetes $kubernetesRepo --output-dir $work
python scripts/build_boundary_context.py --corpus "$work/corpus.jsonl" --output "$work/context.sqlite3"
python validation/lexinorm_context_development.py --reference $reference --data-dir $dataDir `
  --context-index "$work/context.sqlite3" --corpus-provenance "$work/provenance.json" `
  --corpus-sha256 3b6affc5bb19cdeae7c037fe3b44082085611f5ebcd847317cb54cf2fadd896c `
  --trace "$work/development-trace.json" | Out-File -Encoding utf8 "$work/raw-summary.json"
$replayExit = $LASTEXITCODE
if ($replayExit -notin @(0, 1)) { throw "Replay incomplete with exit code $replayExit" }
python validation/verify_context_counts.py --corpus "$work/corpus.jsonl" --trace "$work/development-trace.json" `
  --result "$work/raw-summary.json" --reference $reference
```

Replay exit code 1 denotes the scientific failure above. The verifier must exit 0 and recover the published counts. Compare the parsed JSON because indentation, output encoding and line endings may differ.
