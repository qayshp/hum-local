# Continue the Colgate Connect preservation investigation

**Mac and [Windows evidence](bluetooth.md#what-a-zero-count-tells-us) through December 13, 2026.** The [US support and account deadline](https://shop.colgate.com/pages/colgate-connect-retirement) passed on December 11. The objective is to preserve existing copies of software and personal history and understand what a hum handle can do locally. This page covers the search for original Hum Electric HE1 firmware and related archive work. For the wider project see the [issue roadmap](project-handoff.md#roadmap).

**Start with existing copies.** Leave any original phone, signed-in guest and brush queue untouched. Backing out of the [Android 2.27.0 retirement screen](android-retirement-test.md) cleared local data in an offline test. The iPhone 2.20.0 executable refers to a wipe operation whose effects have not been tested. A normal app sync can also consume pending brushings. [Preservation guide](retirement.md) · [New and previously used brushes](brush-setup.md)

## Firmware investigation

Start with [the combined firmware account](firmware.md#how-the-investigation-unfolded). For branch history, model attribution and corrections, see the [three-model case study](parallel-ai-firmware.md).

| Evidence through December 13, 2026 | Established | Still open |
| --- | --- | --- |
| [Three physical HE1 handles](firmware.md#what-the-brush-tells-us) | Hardware 3.2 and firmware 2.0.18. Neither update interface exposed a normal GATT read. | Running program readback, installed bootloader, first and last releases. |
| [Stock apps and backups](firmware.md#what-shipped-in-the-apps) | No identifiable program among 141 deliveries. The [eight distinct iPhone checks](firmware.md#what-the-client-authenticates) on 2.0.18 returned 204. The [Android updater](firmware-inspection.md#he1-updater-selection) can prepare files before installation. | Whether a particular phone cached an offer and what survives on other devices. |
| [Mac emulator](firmware.md#virtual-he1-in-the-stock-app) | Two online trials connected to the virtual HE1 without a visible offer. A [separate offline trial](firmware.md#isolated-android-connection-observation) counted five locally blocked tunnels. | The online trials' catalog status and any change to the account. Do not assume the preserved sign-in still works. |
| [HE1 files](../evidence/firmware-packages.json) | FreeBuff reported an eligible response with a placeholder version. Codex checked the 2.0.18 and 3.0.9 ZIPs independently. Both [image digests match](firmware.md#descriptor-digest-byte-order). | HE1 plaintext, field semantics and independent publisher attribution. |
| [Connect M1 file](../evidence/firmware-kltb003.json) | FreeMilk found the 0.11.1 application. A separate download matched. The [signature comparison](firmware-inspection.md#connect-m1-and-he1) links all three descriptors. | No separate M1 bootloader or [older HE1 package](firmware.md#search-for-additional-versions) verified. Cross-model installation has no evidentiary basis. |

Keep binaries private ([licensing and hosting](licensing.md)). Use [the offline comparison](firmware-inspection.md#repeat-the-package-checks) for known copies. The authenticated research tools, synthetic connection observer and package verifier remain on their original branches. This documentation update includes only the evidence inventories and guides.

### What would change the result

| If this becomes available | First useful check | What to record |
| --- | --- | --- |
| A phone that previously offered a brush update, even if the owner declined | Preserve it before launching Connect. On an already readable Android copy, keep the entire `kolibree_cached_files/` directory and the [separate brush inventory database](firmware.md#distinguish-a-saved-version-from-a-file) with journals. | Keep originals, SHA-256, sizes, metadata and provenance privately. [Firmware and bootloader](firmware.md#bootloader-evidence) may be separate files. A saved version alone cannot restore either. |
| A different archived iPhone backup | Work on a copy, restricted to the two Colgate domains. Check for update artifacts and recorded catalog results. Ordinary cache and temporary directories may be missing. | Match a reply only to its own request. Deduplicate repeated diagnostic snapshots locally. Distinguish an installed version from an offered one and a link from a complete file. |
| A vendor package or release history | Identify the applicable model, board revision, package type, version, date and available integrity evidence. | Separate vendor claims from verified bytes. A component update may omit parts of the installed program. Preserve it without flashing. |
| A different handle with permission to inspect it | Use the [ordinary version and count check](brush-setup.md#check-the-connection). Keep raw identifiers private. | Compare model, hardware and installed firmware. A different installed version establishes variation. How it arrived remains a separate question. |

Other published versions, physical compatibility and the installed bootloader remain unknown. Repeating an anonymous request, reinstalling an archived APK or waking the only preserved phone would add little. The [physical queue trial](hardware-trial.md) is separate work that needs a spare handle and disposable data.

## Which archives to use

| Collection | Verified scope | Important boundary |
| --- | --- | --- |
| [Earlier Android games](legacy-android-games.md) · [Hashes](../evidence/legacy-android-games.tsv) | 16 Kolibree and 16 earlier Colgate packages. 19 contain six GoPirate scenes, representing five Unity data sets. | We [verified a private restore](game-asset-search.md#preserving-the-binaries) of the 19 installers. [1.0.6 (1848) on 32-bit Android](legacy-android-games.md#offline-test-of-colgate-connect-106) stopped at offline profile setup. Hum compatibility remains unknown. |
| [Android hum](android-archive-inventory.md) · [Hashes](../evidence/android-archives.json) | 38 forms across 33 releases, 1.16.0–2.27.0. The 407 base and split APK entries include repeated components. | For Apple Silicon use the archived ARM64 form `2.17.0-55155d90.xapk` (6825). The shorter `2.17.0.xapk` is ARMv7. The last archived GoPirate build is 2.17.0. The next one, 2.18.0, drops the runtime. |
| [iPhone](ios-release-history.md) · [Hashes](../evidence/ios-release-history.tsv) | 71 licensed deliveries across 62 distinct builds, 1.0.2–2.20.0. This includes 2.18.2, 2.19.0 and 2.20.0. | GoPirate gameplay remains in 2.13.2 (66135). The Unity frameworks disappear in 2.14.3 (66574). The archived iPhone client is separate from the Hum Coach simulator build. |

The archive lists describe the collections actually inspected. Availability under other accounts, in other storefronts and after retirement may differ. Reuse verified local copies. [Mac archive and licensing notes](ios-mac-handoff.md#completed-iphone-archive-study)

## Related work to carry forward

- **GoPirate.** Start with the [search history](game-asset-search.md) and [catalog and file evidence](../evidence/game-asset-evidence.json). The [earlier Android apps](legacy-android-games.md) preserve built scenes and game resources. The [Surface archive scan](android-games.md#surface-archive-and-runtime-check) (`7be04b5`) found a loader and no standalone bundle headers. The [iPhone study](ios-games.md) found compiled game code. The [Mac Android test](android-games.md#mac-emulator-launch) (`fa85a64`) reached the game card. That card led to a brush requirement. On December 13 we [verified and privately preserved](game-asset-search.md#preserving-the-binaries) all 12 Android and iOS bundles for Loader 3.0.3, including the Rabbids and Archaeology pairs. [Two consecutive Android levels](android-games.md#one-profile-and-one-virtual-he1) later ran offline across an app restart with staged cache data and one virtual HE1. After restarting, the balance read −1 and the avatar rendered magenta. This leaves fresh setup, real handles and iOS playback open. A game catalog response, a firmware catalog response and a working offline game are independent results.
- **Android history.** A fresh 2.17.0 installation signed in on December 11 and displayed earlier check-ups. A [named checkpoint restored offline](export-fields.md#offline-restore-on-the-mac) on December 12. Direct access to the private databases remained blocked. Restoration of the separate exported snapshot archive and fresh post-deadline sign-in remain unverified.
- **iPhone history.** An [encrypted Finder backup](ios-local-history.md#what-a-real-backup-yielded) yielded real session data and profile relationships. [Hum Coach](iphone-coach.md#view-recovered-colgate-history) displayed the selected person's count, date range and measured-session count in the simulator. Saved surface times do not by themselves reproduce every displayed score. Completeness against the server is unknown.
- **Local coaching and hardware.** See the [component review](project-handoff.md) for the software test baseline, desktop releases, Android preview, motion models and physical tests outstanding. A successful simulator run cannot verify physical brushing, BLE timing or surface accuracy.

## Continue on another computer

Use the [checkout and private input instructions](../CONTRIBUTING.md) before changing anything. The [project handoff](project-handoff.md#coordinate-work-across-computers) links the hardware investigations. Public records should identify the app version, build, platform, source type, test outcome and uncertainty. Keep app binaries, credentials, raw diagnostics, account links, backups, identifiers, names, records and simulator images outside the repository. A computer with only the repository has the evidence summaries and fingerprints. It does not have the private collection.
