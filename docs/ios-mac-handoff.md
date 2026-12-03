# Mac handoff for Colgate Connect on iOS

Continue the iOS side of hum-local from the [GitHub repository](https://github.com/qayshp/hum-local). The goal is to acquire available iPhone releases of **Colgate Connect** through an Apple Account that already acquired the app, inventory the actual packages, and establish which iOS Bluetooth and offline brushing behaviors can be verified. The Windows project already communicates with hum electric handles over Bluetooth and has an Android protocol reference for comparison. [Release evidence](ios.md) · [Android GATT reference](android-ble.md) · [Live zone scoring](live-zones.md)

For the subsequent collection of older versions, see the [full iPhone archive and feature history](ios-release-history.md).

## Acquisition outcome

The iPhone bundle is `com.colgate.hum`, App Store ID `1505852279`. The US App Store served all three requested iPhone archives on December 2, 2026. The [release inventory](ios.md) gives package fingerprints, native framework observations and remaining device experiments. Colgate's US retirement notice sets December 11, 2026 as the end of account access. Apple controls build download availability separately. [App Store listing](https://apps.apple.com/us/app/colgate-connect/id1505852279) · [Colgate retirement notice](https://shop.colgate.com/pages/colgate-connect-retirement)

| iOS release | Verified external version ID | Inspected build |
| --- | --- | --- |
| 2.20.0 | `895532701` | `69065` |
| 2.19.0 | `885036863` | `68434` |
| 2.18.2 | `877873787` | `67659` |

The initial SSH check found no usable ipatool account and no connected Configurator device. After interactive sign-in on the Mac, authenticated lookups and downloads succeeded with the existing App Store license. All three archives are held locally. Start with the existing files for further inspection.

## Reproduce the acquisition

1. Clone or update this repository on the Mac. Create a separate local directory for IPAs and tool output. Prefer the already staged `ipatool` executable if available. It may be outside `PATH` under the Mac user's temporary directory. If it needs restaging, use the matching upstream release and verify the archive against the publisher's SHA-256 checksum. [ipatool 2.8.1 downloads](https://github.com/majd/ipatool/releases/tag/v2.8.1)
2. ipatool is a third-party client. In 2.8.1 its sign-in code stores the submitted password and Apple’s token in the local account keychain item. [Credential handling](https://github.com/majd/ipatool/blob/v2.8.1/pkg/appstore/appstore_login.go) · [Local credential removal](https://github.com/majd/ipatool/blob/v2.8.1/pkg/appstore/appstore_revoke.go)

   Check `ipatool auth info` privately as the logged-in Mac user. If a usable account is absent, pause at `ipatool auth login` and have the owner enter credentials and the verification code in the Mac terminal. Have the owner confirm when the command has finished. Capture only the resulting session status in the work notes. [ipatool sign-in implementation](https://github.com/majd/ipatool/blob/v2.8.1/cmd/auth.go)
3. Verify the 2.20.0 candidate using version metadata, then download it to the local archive directory. List the available builds and resolve the earlier targets by their marketing versions before downloading. Use the iPhone platform and the account's existing license throughout. Keep raw App Store responses in the local work directory. [Apple's prior-version availability controls](https://developer.apple.com/help/app-store-connect/manage-your-apps-availability/make-a-version-unavailable-for-download/)

```sh
# Use a path to the verified binary here if ipatool is outside PATH.
: "${IPA_DIR:?Set IPA_DIR to your local archive directory}"
ipatool get-version-metadata -b com.colgate.hum --platform iphone --external-version-id 895532701
ipatool download -b com.colgate.hum --platform iphone --external-version-id 895532701 -o "$IPA_DIR/ColgateConnect-2.20.0.ipa"
ipatool list-versions -b com.colgate.hum --platform iphone

# In this run, these two entries from that list matched the requested versions.
ipatool get-version-metadata -b com.colgate.hum --platform iphone --external-version-id 885036863
ipatool download -b com.colgate.hum --platform iphone --external-version-id 885036863 -o "$IPA_DIR/ColgateConnect-2.19.0.ipa"
ipatool get-version-metadata -b com.colgate.hum --platform iphone --external-version-id 877873787
ipatool download -b com.colgate.hum --platform iphone --external-version-id 877873787 -o "$IPA_DIR/ColgateConnect-2.18.2.ipa"
```

Set `IPA_DIR` to the separate, existing local archive directory before running the download. Confirm the marketing version inside each resulting file. If a target version is unavailable to this account, record which lookup or download established that and continue with the accessible versions. The owner can also provide any existing authorized iPhone IPA for the same inventory workflow. Apple Configurator's documented personal-account flow adds an app to an attached device. The preferred workflow here is archive-only and leaves the installed iPhone app in place. [Apple Configurator workflow](https://support.apple.com/en-by/guide/apple-configurator-mac/cad4cd08c03/2.21/mac/15.7)

## Inspect and compare

1. Run the checked-in inventory tool from the repo root for each real IPA. Report the acquisition date, App Store platform and storefront, external version ID, bundle ID, marketing version, build number, minimum iOS version, archive byte count and SHA-256. Identify the SHA-256 as a fingerprint of the locally obtained archive. The tool also lists Bluetooth and Health usage keys, background modes and candidate bundled frameworks, extensions and models. [Inventory tool](../tools/inspect_ios_ipa.py)

   ```sh
   python3 tools/inspect_ios_ipa.py "$IPA_DIR/ColgateConnect-2.20.0.ipa"
   ```

2. In a private scratch directory, inspect the main Mach-O and relevant bundled frameworks. Identify an executable using its bundle's `CFBundleExecutable`. Use `xcrun lipo -archs "$EXECUTABLE"` and `xcrun otool -arch all -l "$EXECUTABLE"` to record architectures and the presence and values of `LC_ENCRYPTION_INFO` or `LC_ENCRYPTION_INFO_64`. Use ordinary readable metadata, resources, and legitimately inspectable code. If encryption limits a component, report the flag and which questions remain open from that component. A framework name or usage key alone supplies an inventory lead.
3. Compare the observable iOS evidence with the Android notes. Prioritize whether iOS exposes the same Bluetooth GATT services, how it retrieves queued brushing sessions, and where live or historical zone data is computed. For each finding, give the build and the file, symbol, or documented behavior that supports it. If stronger evidence requires runtime observation on the owner’s iPhone and a known brush, record the specific experiment it would take.

## Return the results to GitHub

Update [the release matrix in the iOS evidence](ios.md) for all three targets with the observed outcome for each, including any still blocked on sign-in or build access. Commit the reproducible commands and sanitized comparison, with explicit evidence for any binary-level claim. Keep the IPAs, store receipts and raw acquisition output outside the public checkout. The public report should contain the build metadata and fingerprints listed above, relevant public sources, and technical observations. Keep Apple Account details, credentials, device identifiers, private paths, and family data in local records. End the Mac chat with the commit link and any remaining dependency.
