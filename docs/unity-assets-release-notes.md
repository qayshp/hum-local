Recovered Unity game bundles for Colgate Connect, loader 3.0.3, downloaded from the live production catalog on 2026-12-13.

- `colgate-unity-assets-2026-12-13.zip` — 149,778,474 bytes, SHA-256 `62ebc6930c7957e970eaca2413aa39aeebe65ac80113a7da24f1b955d762909f`
- `SHA256SUMS` — SHA-256 of every file in the ZIP (14 lines)
- 12 bundles, 149,727,442 bytes: six Android and six iOS. GoPirate 2.5, Rabbids 2.7, Archaeology 2.3.
- Every bundle starts with `UnityFS\0` and parsed with UnityPy 1.25.4.

Unzip, then run `sha256sum -c SHA256SUMS` (`shasum -a 256 -c` on macOS). Every line must print `OK`.

Record: https://github.com/qayshp/hum-local/blob/main/docs/unity-asset-recovery.md
Evidence: https://github.com/qayshp/hum-local/blob/main/evidence/unity-asset-bundles.json

These are Colgate's copyrighted assets. They are preserved for research, and this package grants no license. No game was launched.
