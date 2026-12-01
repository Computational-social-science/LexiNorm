# SpellingChecker and LexiNorm

LexiNorm is maintained in its own GitHub repository on `main`. Its Git history retains the historical baseline at `82b19164cb46319cd559e672eb17677282016b98`, so replay scripts can use the LexiNorm checkout for revision lookups. [LexiNorm repository](https://github.com/Computational-social-science/LexiNorm)

Install from the desired checkout with `python -m pip install .`. On the LexiNorm branch, `lexinorm` and `spelling-checker` run the same CLI. Existing Python imports, `python -m spelling_checker`, the direct scripts and the `spelling-checker` distribution name remain supported. Provide custom dictionaries through `--data-dir`, `LEXINORM_DATA_DIR`, or the legacy `SPELLING_DATA_DIR`, in that order. Keep the original dictionary and whitelist files together when migrating.

The historical Holbrook evaluation found a regression in word-boundary repair. LexiNorm offers opt-in joins and splits in basic mode. The independent boundary replay improved exact boundary correction and altered two additional reference-corrected windows relative to the lightweight baseline. The original `master` is the historical baseline. [Historical evaluation](validation/RESULTS.md) · [Independent boundary evaluation](validation/LEXINORM-BOUNDARY-RESULTS.md) · [Historical SpellingChecker repository](https://github.com/Computational-social-science/SpellingChecker)

The original working checkout retains its local edits, generated dictionaries and environments. A private recoverable snapshot preserves the index, working edits and untracked tools. Migration evidence and the site use the LexiNorm branch's committed records. [Research plan](LexiNorm-Research-Plan.md)
