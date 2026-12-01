# LexiNorm pipeline verification

Run from the project root after installing the development dependencies.

```powershell
python -m pytest -q tests/test_lexinorm_pipeline_e2e.py
```

The test starts the production monitor CLI on an ephemeral loopback port in a temporary checkout. It queries `/api/status` and the served pages over HTTP. The dictionary byte fixtures and their SHA-256 pins exist only in that checkout. The test retains the frozen case outcomes and recorded scientific verdict.

| Injected fault | Verified result |
| --- | --- |
| Overwrite the generated homepage | The event sequence is site `FAIL` → recovery `HEALED` → site `PASS`. The file and HTTP response both match the original bytes. |
| Corrupt the authoritative results JSON | Science becomes `INDETERMINATE` and recovery is `SKIP`. The malformed evidence and the last verified homepage are preserved. Restoring the evidence brings back site `PASS` and the recorded scientific `FAIL`. |
| Change a dictionary fingerprint and make the engine and scorer exit unsuccessfully | The dictionary, engine, scorer and site checks report `FAIL`. The failed scorer controls cause recovery to be `SKIP`. The monitor preserves the damaged inputs and the served homepage. The operational checks pass again after the test restores the originals. |

The recovery loop covers generated site output. It does not repair dictionaries, source code or scientific evidence, or rerun the held-out benchmark. The recorded acceptance result remains under the frozen benchmark protocol. [Boundary acceptance result](LEXINORM-BOUNDARY-RESULTS.md)
