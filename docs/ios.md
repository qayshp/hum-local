# iOS release evidence and acquisition

Use the [Mac handoff](ios-mac-handoff.md) to acquire and inspect the releases and report back to this repository.

Checked on December 2, 2026, against the US storefront. The BLE family handle uses **Colgate Connect**, App Store ID `1505852279`, bundle `com.colgate.hum`. Colgate lists phone-free recording, frequency, duration, coverage, live guidance, Apple Watch and Apple Health on its listing. **hum kids by Colgate** is a separate app, ID `1541616251`, bundle `com.colgate.humkids`. A child using a regular hum handle still falls under the adult app investigation. [Colgate Connect](https://apps.apple.com/us/app/colgate-connect/id1505852279) · [hum kids](https://apps.apple.com/us/app/hum-kids-by-colgate/id1541616251) · [Apple catalog response](https://itunes.apple.com/lookup?id=1505852279,1541616251&country=us)

| Adult iOS version | US release date | Why collect it |
| --- | --- | --- |
| 2.20.0 | 2026-11-30 | Current catalog release. Colgate calls out a decommissioning reminder. |
| 2.19.0 | 2026-04-28 | Release notes announce the introduction of a decommissioning message. |
| 2.18.2 | 2025-09-08 | Earlier baseline preceding both notices. |

Apple reports a minimum of iOS 15.0 and a catalog size of 282,185,728 bytes for adult 2.20.0. The catalog size can differ from the IPA received for a particular device. The [catalog snapshot](../evidence/ios-us-catalog.json) includes the release dates Apple currently displays and fingerprints of both public responses. The release notes establish when the messages appeared. They give no shutdown date.

## What could be obtained

The public catalog and release history were downloaded. No adult IPA was present in the checked Windows iTunes or MacBook download and Configurator caches. The MacBook's native Mac App Store lookup returned no application for this ID. Apple Configurator 2.21 was available and reported zero attached devices. The checksum-verified macOS arm64 build of ipatool 2.8.1 reported no account in its keyring for both `auth info` and `list-versions`. These observations leave iOS binary inspection pending.

Apple documents Configurator's personal-account workflow for installing an app on a selected device. Its instructions do not expose a selector for arbitrary historical builds. Apple also allows the publisher to withdraw earlier versions. Even with a signed-in account, the three target releases need individual download confirmation. An ordinary device backup can preserve app data, subject to backup exclusions, while restoring the app itself depends on separate distribution. [Apple Configurator app distribution](https://support.apple.com/guide/apple-configurator-mac/cad4cd08c03/mac) · [Last-compatible versions](https://developer.apple.com/help/app-store-connect/manage-your-apps-availability/make-a-version-unavailable-for-download) · [Device backups](https://support.apple.com/guide/apple-configurator-mac/device-backups-cadeb2baa11/mac)

## Continue from an account that already owns the app

1. On the MacBook, run `ipatool auth login` interactively with the Apple Account used for the app. Enter the password and verification code in the local terminal prompts. The [tool source](https://github.com/majd/ipatool/blob/v2.8.1/cmd/auth.go) shows which prompts it uses and the [release](https://github.com/majd/ipatool/releases/tag/v2.8.1) supplies platform binaries and hashes.
2. Run `ipatool list-versions -b com.colgate.hum`. For candidate external version IDs, run `ipatool get-version-metadata -b com.colgate.hum --external-version-id ID` to resolve the marketing version. Record each matched version and external ID. Apple controls which builds are available to that account.
3. In a private folder outside the repository, run `ipatool download -b com.colgate.hum --platform iphone --external-version-id ID -o ColgateConnect-VERSION.ipa` once per matched ID. Substitute the actual ID and version. A second option for owners who use iMazing is **Manage Apps → Library → Show Available Versions**, followed by downloading the chosen available version to the library and exporting its IPA. [iMazing app library](https://imazing.com/guides/how-to-manage-apps-without-itunes)
4. With Python 3.9 or newer run `python tools/inspect_ios_ipa.py path/to/file.ipa` from the repository root. It prints the local file's hash, package ID, version/build, Bluetooth and Health usage keys, background modes, and names of candidate bundled frameworks and models. Only the main app's Info.plist and ZIP filenames are inspected. Store receipts, account metadata and executables stay out of the report.

Apple's US storefront listed external version ID `895532701` for 2.20.0 on December 2, 2026. This supplies a direct first candidate for the metadata and download commands above. The earlier two releases still need their external IDs resolved through the owner's App Store session. [Storefront evidence](../evidence/ios-us-catalog.json)

The inventory is a starting point for comparing the three versions. A Bluetooth permission entry establishes declared access. Framework filenames can identify an SDK for further research. Hardware captures or an inspectable implementation are needed to establish characteristic UUIDs, packet layouts and zone classification on iOS.
