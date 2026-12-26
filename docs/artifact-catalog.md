# Check a private archive catalog

The [phase 3 prototype](https://github.com/qayshp/hum-local/issues/14) answers three questions about each artifact. Which source documented it? Does this export include its bytes? Which copies have been checked, and when did a restore last succeed?

Run the demonstration from the repository root with Python 3.11 or later. Both commands use only the standard library and generated data in memory.

```sh
python -B -S -m hum_local.artifact_catalog
python -B -S -m unittest tests/test_artifact_catalog.py tests/test_shared_manifest.py
```

## Synthetic inventory

The [example](../hum_local/artifact_catalog.py) models the types in the [preservation inventory](preservation-handoff.md#which-archives-to-use). All names, bytes, store IDs, dates and checks are fictional. The report uses January 31, 2026 and a 14-day freshness window for a reproducible example.

| Records | What to look for |
| --- | --- |
| `app`, `second-source` | Two origins share one object. The desk copy passed verification. The vault has a simulated independent restore. |
| `original`, `repack` | Two game ZIPs use the same filename and contain the same scene. Removing the archive comment changes the digest. Both survive export, and the repack points to its parent. A listing shows the original on the desk. The mirror check is stale. |
| `image` | The export includes the dummy firmware. A separate vault read returned the wrong bytes. |
| `loader` | A bootloader inventory entry has a size and digest alone. No copy was checked. |
| `notes` | A desk listing recorded the research notes as missing. Other stores are unknown. |

Expect **seven records and four local objects**. Five records have a backup gap. The two rows with restore evidence refer to the same bytes. The [Linux ZIP reconstruction](game-asset-search.md#reproducing-the-linux-zip) illustrates why regenerating bytes and locating an independent copy are different findings.

## Rebuild and inspect

`example()` returns a pair of manifest bytes and a dictionary of immutable objects keyed by SHA-256. `validate(*bundle)` checks both and returns the payload. `export(payload, objects)` verifies the complete proposed collection before returning a portable pair. The [shared manifest](../hum_local/shared_manifest.py) uses version 1 and kind `research`.

- `artifacts` maps each provenance ID to a type, origin, acquisition date (null when unknown), filename, component, build, restrictions, evidence link, parent IDs and expected object size in bytes and SHA-256. Parent links must resolve without cycles. The original filename is metadata only.
- `held` lists exactly the digests included with this export. Rebuild, export and retrieval reject missing, unexpected or modified objects. A reference outside this list can describe an absent file. A catalog can survive even when some documented bytes are unavailable.
- `stores` maps private IDs to primary, replica or backup roles. `checks` records the store, digest, day, method and result. For each copy the dates must be chronological. Array order breaks same-day ties. `check_copy` compares readback bytes with the expected length and hash. Format, CRC and signature entries record supplied observations. This prototype does not perform those specialized checks.

`report(payload, today, max_age_days=...)` keeps the dates of last known presence, successful byte verification and independent restore separately. A store without a check, or last reported offline, has unknown status. A listing can establish presence alone. Stale evidence and later failures remain visible in the log. The report flags a backup gap unless a backup has a recent successful independent restore and current positive byte verification. A subsequent failure or missing copy requires a new restore. A fresh hash alone cannot renew an old restore.

Only record an independent restore when the primary and synchronized copies were unavailable during recovery. The prototype trusts that operator assertion and rejects it for primary and replica stores. The separate [same-host drill](../hum_local/recovery_drill.py) exercises a disposable export. It cannot prove independent recovery.

## Access and limits

Only a trusted research caller receives the manifest and objects in `CatalogView(bundle)`. A family caller receives `CatalogView()` with no research data. Its inventory is empty and every lookup has the same unavailable response, even for a known ID. The family decoder rejects the research manifest. This models separation in local code. A holder of the raw bundle can inspect it. The catalog has no account service, filesystem permissions or encryption of its own.

Keep this demonstration synthetic. Keep private paths, credentials, signed URLs, personal data and vendor binaries outside Git, issues and shared output. See [licensing and hosting](licensing.md) and the [archive plan](shared-history.md#private-archive).

**Cross-computer follow-up.** The [Mac to Windows restore](recovery-drill.md#mac-to-windows-restore) at `6f5ba69` verified the same export, including the two ZIPs. That fulfills the synthetic transfer check below with the writer stopped. Windows reported that generating ZIP fixtures independently could use different creator metadata. The demo now specifies the creator explicitly. Independent hosting and recovery of actual research archives remain untested.

**Verification, December 25, 2026** on macOS 27.3 arm64, CPython 3.14.8, changes based on `2f41ae2`. The demo produced the seven rows above. The [ten catalog tests](../tests/test_artifact_catalog.py) and four manifest tests passed, including a ZIP missing its scene, a same-size byte change, a clean repack, malformed evidence, stale and failed copies, rebuild and family access. A later directory listing neither cancels nor renews a recent verified restore. No real archives or external stores were inspected. Next, repeat the same synthetic export on a second machine with the first offline. Check that all four objects, seven provenance records, copy evidence and access boundaries survive.
