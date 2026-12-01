# Exact dictionary replay

On 1 December 2026, the historical builder regenerated both frequency dictionaries byte-for-byte from the archived local inputs. The original custom whitelist was independently verified and staged with those outputs. A clean, full-history LexiNorm clone used the three staged files to reproduce the frozen 48-case descriptive result. This leaves the existing scientific decision `INDETERMINATE`. [Frozen migration hashes](PROTOCOL.md) · [Descriptive replay protocol](LEXINORM-COMPOUND-PROTOCOL.md)

## Historical inputs and generator

The experiment used Windows x86-64, Python 3.14.2, pandas 3.0.0 and NumPy 2.4.1 to regenerate the frequency dictionaries. The Python generator comes from LexiNorm's retained historical commit `82b19164cb46319cd559e672eb17677282016b98`. Its Windows text writer emits CRLF. Preserve exact input and output bytes when staging the files.

| Required local input | SHA-256 |
| --- | --- |
| `oewn_vocab_with_freq.csv` | `0542f48d61c1356d36155c907dc12acdb357a07b3a8287ee4818cb7805b12f6b` |
| `symspell_freq_dict.txt` | `d6d1220b3164be2fcf9dec2b87f481148f7a15e519d7a637a4f8eceb51a5eaa3` |
| Custom `whitelist.txt` | `8409a37d8f81785592e70da1169e2687a1421336fdf79adaf2beae8e5356f70c` |

The current generator, when given the same two precursor files, produced different SHA-256 values for both dictionaries. Running the historical `build_dictionary.py` on the frozen CSV also produced a different `symspell_freq_dict.txt` (`e4049bc733d86f853b16b010b2e16e789ea4b020e9e7912d2c2982713f389691`). Use the verified archived frequency input. The historical tracked `src/data/whitelist.txt` contains 22 bytes and the frozen custom whitelist contains 194 bytes. The files still differ after normalizing line endings.

## Intake and regeneration

From a full clone, set `$SourceDir` to a private directory containing the three verified inputs, `$ScratchDir` to a new private workspace and `$BuilderPython` to the Windows interpreter with the pinned generation dependencies. The following PowerShell recipe creates a separate experiment directory and verifies every SHA-256 before reuse.

```powershell
$ErrorActionPreference = 'Stop'
$Revision = '82b19164cb46319cd559e672eb17677282016b98'
function Assert-ExactHash([string]$Path, [string]$Expected) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ine $Expected) {
        throw "Frozen SHA-256 mismatch for $Path"
    }
}
Assert-ExactHash "$SourceDir/oewn_vocab_with_freq.csv" '0542f48d61c1356d36155c907dc12acdb357a07b3a8287ee4818cb7805b12f6b'
Assert-ExactHash "$SourceDir/symspell_freq_dict.txt" 'd6d1220b3164be2fcf9dec2b87f481148f7a15e519d7a637a4f8eceb51a5eaa3'
Assert-ExactHash "$SourceDir/whitelist.txt" '8409a37d8f81785592e70da1169e2687a1421336fdf79adaf2beae8e5356f70c'
New-Item -ItemType Directory -Path "$ScratchDir" | Out-Null
$Historical = Join-Path $ScratchDir 'historical-source'
$DataDir = Join-Path $ScratchDir 'verified-inputs'
New-Item -ItemType Directory -Path $DataDir | Out-Null
git archive --format=zip --output="$ScratchDir/historical-source.zip" $Revision src/spelling_checker/improve_dictionary.py src/spelling_checker/config.py
if ($LASTEXITCODE -ne 0) { throw 'Cannot export the historical builder' }
Expand-Archive -LiteralPath "$ScratchDir/historical-source.zip" -DestinationPath $Historical
& $BuilderPython "$Historical/src/spelling_checker/improve_dictionary.py" `
    --csv "$SourceDir/oewn_vocab_with_freq.csv" --existing "$SourceDir/symspell_freq_dict.txt" `
    --out-unigram "$DataDir/improved_symspell_dict.txt" --out-bigram "$DataDir/improved_bigram_dict.txt"
if ($LASTEXITCODE -ne 0) { throw 'Historical generation failed' }
Copy-Item -LiteralPath "$SourceDir/whitelist.txt" -Destination "$DataDir/whitelist.txt"
Assert-ExactHash "$DataDir/improved_symspell_dict.txt" '82b313f28d10abc16d456df0354f55e02692768e287242b469463fa02105cbd4'
Assert-ExactHash "$DataDir/improved_bigram_dict.txt" '04d3c4d773f7125847065be3b8308e94278c9c389c74a642c7973d02e447b3ed'
Assert-ExactHash "$DataDir/whitelist.txt" '8409a37d8f81785592e70da1169e2687a1421336fdf79adaf2beae8e5356f70c'
```

If authorized custodians can supply the three final dictionary files directly, verify them with the last three hash checks and pass their directory as `$DataDir`.

## Clean-checkout replay

The local test used an isolated clone at `d06f048cd19b2c91d6a907eec154f173d380edf4`. Set `$ReplayPython` to Python 3.14.2 with `symspellpy==6.9.0` and `editdistpy==0.1.6`. Set `$CorpusArchive` to the exact archived GitHub Typo Corpus specified in the compound protocol. Run from the clone after checking the dictionary hashes.

```powershell
$env:PYTHONHASHSEED = '0'
& $ReplayPython validation/lexinorm_compound.py controls
if ($LASTEXITCODE -ne 0) { throw 'A replay control failed' }
& $ReplayPython validation/lexinorm_compound.py seal --corpus $CorpusArchive `
    --reservation validation/lexinorm-compound-reservation.json --output "$ScratchDir/corpus-seal.json"
if ($LASTEXITCODE -ne 0) { throw 'Cannot reconstruct the frozen reference' }
& $ReplayPython validation/lexinorm_compound.py run --descriptive-only `
    --seal "$ScratchDir/corpus-seal.json" `
    --seal-sha256 4e4e6c58645d938e7b18ee40eb64a9ca38891b3ce8a1bf3b6a0d94d15998c330 `
    --candidate-commit f1f9309ab8fe589fd4644ff7033e3df65dd0d330 `
    --data-dir $DataDir --output "$ScratchDir/replayed-compound.json"
if ($LASTEXITCODE -ne 0) { throw 'The descriptive replay failed to execute' }
```

All eight controls returned their predeclared statuses. All 48 case records, all arm counts and every other parsed JSON field matched the frozen result. The regenerated LF JSON and the repository's LF result had the same SHA-256, `b839375b2562861f74d539a5adfef4a4c74dd88a47f3a03e6967488d94011b2c`. Git's optional CRLF conversion can change the checkout file hash without changing the parsed JSON.

## Access status

The verified input files, generated dictionaries and sealed source windows remain local. The project has a tested path for an authorized reviewer with access to exact bytes. Public access terms for the two archived frequency inputs and the custom whitelist remain unverified. Resolve provenance and access terms before providing these files outside the workspace.
