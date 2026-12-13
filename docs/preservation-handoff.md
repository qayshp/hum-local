# Continue the Colgate Connect preservation investigation

**Mac and [Windows evidence](bluetooth.md#what-a-zero-count-tells-us) through December 13, 2026.** The [US support and account deadline](https://shop.colgate.com/pages/colgate-connect-retirement) passed on December 11. The objective is to preserve existing copies of software and personal history and understand what a hum handle can do locally. This page covers the search for original Hum Electric HE1 firmware and related archive work. For the wider project see the [issue roadmap](project-handoff.md#roadmap).

**Start with existing copies.** Leave any original phone, signed-in guest and brush queue untouched. Backing out of the [Android 2.27.0 retirement screen](android-retirement-test.md) cleared local data in an offline test. The iPhone 2.20.0 executable refers to a wipe operation whose effects have not been tested. A normal app sync can also consume pending brushings. [Preservation guide](retirement.md) · [New and previously used brushes](brush-setup.md)

## Firmware investigation

The Mac review recorded the package search (`14218ae`), Android client analysis (`c61a1eb`) and offline guest test (`2c32cd1`). The [Surface service inventory](firmware.md) documented in `2a25723` concerns normal mode only. Neither update characteristic offered a GATT read. Bootloader behavior remains untested.

1. **Physical evidence.** Windows queried three HE1 handles. All returned firmware 2.0.18 and hardware 3.2. A version read, firmware update services and a program image are three different things. We have no verified way to export the running program over Bluetooth. We have not established the first or last firmware release for this hardware. [Handle observations](bluetooth.md#discovery)
2. **Packaged files.** The [firmware search](firmware.md#what-shipped-in-the-apps) covered the 38 Android hum forms and 71 iPhone deliveries. The later search of the two older Android families focused on games. It found update clients and no identifiable brush image. The iPhone file `centre25.bin` decodes as a numeric table. No original HE1 package, download link or authoritative version history was recovered. Custom packaging could evade the file checks.
3. **When checks occur.** Android 2.17.0 and 2.27.0 both check for an eligible brush connection. In 2.17.0 an active connection can trigger an automatic lookup. The app can obtain a package before the user starts installation, or reuse an existing file. [Detailed client trace](firmware.md#when-the-app-checks-for-an-update)
4. **What the service returned.** Historical iPhone checks with 2.0.18 installed returned 204 with no update. A later anonymous metadata request returned 401 for missing application credentials. Neither observation identifies today's authorized response. A saved account, app identity and brush compatibility have separate roles. A December 13 pass found two account routes, a refresh-token exchange and Google sign-in, with no client-credentials grant. [Token recipe](firmware-catalog-request.md). [Authentication evidence and limits](firmware.md#what-the-client-authenticates)
5. **Test boundary.** An offline copy of the signed Android 2.17.0 guest had no paired devices. With virtual Bluetooth available, setup asked for a brush and discovery could not find one. No firmware check was demonstrated from that guest. No app modification, proxy certificate, credential replay, physical update or reset was performed.

### What would change the result

| If this becomes available | First useful check | What to record |
| --- | --- | --- |
| A phone that previously offered a brush update, even if the owner declined | Preserve it before launching Connect. On an already readable Android data copy, check the private app cache for `kolibree_cached_files/`. | Keep the original file, SHA-256, size, companion metadata and provenance privately. Check that the metadata identifies the **firmware** component. The catalog also handles bootloader and processing files. |
| A different archived iPhone backup | Work on a copy, restricted to the two Colgate domains. Check for update artifacts and recorded catalog results. Ordinary cache and temporary directories may be missing. | Match a reply only to its own request. Deduplicate repeated diagnostic snapshots locally. Distinguish an installed version from an offered one and a link from a complete file. |
| A vendor package or release history | Identify the applicable model, board revision, package type, version, date and available integrity evidence. | Separate vendor claims from verified bytes. A component update may omit parts of the installed program. Preserve it without flashing. |
| A different handle with permission to inspect it | Use the [ordinary version and count check](brush-setup.md#check-the-connection). Keep raw identifiers private. | Compare model, hardware and installed firmware. A different installed version establishes variation. How it arrived remains a separate question. |

If none of these sources is available, the evidence remains inconclusive. Repeating an anonymous request, reinstalling an archived APK or waking the only preserved phone would add little. The [physical queue trial](hardware-trial.md) is separate work that needs a spare handle and disposable data.

## Which archives to use

| Collection | Verified scope | Important boundary |
| --- | --- | --- |
| [Earlier Android games](legacy-android-games.md) · [Hashes](../evidence/legacy-android-games.tsv) | 16 Kolibree and 16 earlier Colgate packages. 19 contain six GoPirate scenes, representing five Unity data sets. | Start with `com.colgate.colgateconnect` 1.0.6 (1848) for static inspection. The scene-bearing builds require 32-bit app support. Offline play and hum compatibility remain unverified. |
| [Android hum](android-archive-inventory.md) · [Hashes](../evidence/android-archives.json) | 38 forms across 33 releases, 1.16.0–2.27.0. The 407 base and split APK entries include repeated components. | For Apple Silicon use the archived ARM64 form `2.17.0-55155d90.xapk` (6825). The shorter `2.17.0.xapk` is ARMv7. The last archived GoPirate build is 2.17.0. The next one, 2.18.0, drops the runtime. |
| [iPhone](ios-release-history.md) · [Hashes](../evidence/ios-release-history.tsv) | 71 licensed deliveries across 62 distinct builds, 1.0.2–2.20.0. This includes 2.18.2, 2.19.0 and 2.20.0. | GoPirate gameplay remains in 2.13.2 (66135). The Unity frameworks disappear in 2.14.3 (66574). The archived iPhone client is separate from the Hum Coach simulator build. |

The archive lists describe the collections actually inspected. Availability under other accounts, in other storefronts and after retirement may differ. Reuse verified local copies. [Mac archive and licensing notes](ios-mac-handoff.md#completed-iphone-archive-study)

## Related work to carry forward

- **GoPirate.** The [earlier Android apps](legacy-android-games.md) preserve built scenes and game resources. The [Surface archive scan](android-games.md#surface-archive-and-runtime-check) (`7be04b5`) found a loader and no standalone bundle headers. The [iPhone study](ios-games.md) found compiled game code. The [Mac Android test](android-games.md#mac-emulator-launch) (`fa85a64`) reached the game card. The [catalog recovery](unity-asset-recovery.md) now provides the separate Android and iOS downloads. The Android game card led to a brush requirement. The game catalog response is verified; a firmware catalog response and a working offline game are independent results.
- **Android history.** A fresh 2.17.0 installation signed in on December 11 and displayed earlier check-ups. A [named checkpoint restored offline](export-fields.md#offline-restore-on-the-mac) on December 12. Direct access to the private databases remained blocked. Restoration of the separate exported snapshot archive and fresh post-deadline sign-in remain unverified.
- **iPhone history.** An [encrypted Finder backup](ios-local-history.md#what-a-real-backup-yielded) yielded real session data and profile relationships. [Hum Coach](iphone-coach.md#view-recovered-colgate-history) displayed the selected person's count, date range and measured-session count in the simulator. Saved surface times do not by themselves reproduce every displayed score. Completeness against the server is unknown.
- **Local coaching and hardware.** See the [component review](project-handoff.md) for the software test baseline, desktop releases, Android preview, motion models and physical tests outstanding. A successful simulator run cannot verify physical brushing, BLE timing or surface accuracy.

## Continue on another computer

Use the [checkout and private input instructions](../CONTRIBUTING.md) before changing anything. The [project handoff](project-handoff.md#coordinate-work-across-computers) links the hardware investigations. Public records should identify the app version, build, platform, source type, test outcome and uncertainty. Keep app binaries, account credentials, raw diagnostics, account links, backups, identifiers, names, records and simulator images outside the repository. The retired app-level catalog credential is recorded in [Unity asset recovery](unity-asset-recovery.md) at the owner's request. A computer with only the repository has the evidence summaries and fingerprints. It does not have the private collection.
