# Licensing and hosting of recovered material

**December 24, 2026 review.** This note records the rights status of the material Hum Local studies and where the project draws its publication boundary. It is a documentation summary, not legal advice; no license agreement, terms of service or statute text was reviewed for it.

## The Hum Local code and documentation

At this revision the repository has no `LICENSE` file and no copyright or license statement in its files. Under the usual default, all rights stay with the author: others may not copy, modify or redistribute the project's code and documentation unless the author grants permission. That choice concerns only the project's own work and is separate from the third-party material below.

## Recovered game content

The Unity bundles and the embedded game scenes are Colgate Connect content, obtained from the vendor's catalog or extracted from Colgate and Kolibree app packages. [Game asset search](game-asset-search.md) · [Earlier Android games](legacy-android-games.md) The rights are presumed to belong to Colgate and its partners; the Rabbids scenes and characters are Ubisoft's. The apps, the catalog responses and the archives contain no license or grant of permission to redistribute the bundles, scenes or artwork.

## Firmware and bootloader packages

The two HE1 packages and the 2018 Connect M1 package are vendor update files. The HE1 files were served by Colgate's firmware service; the M1 file came from an earlier Kolibree service. Their descriptors verify under a common P-256 public key, but that establishes internal consistency and does not authenticate a publisher. [Firmware](firmware.md) · [Package inspection](firmware-inspection.md#what-the-signatures-establish) Baracoda describes its role in developing hum. [Native coverage](native-coverage.md) The rights are presumed to sit with Colgate and its development partners. The HE1 images are encrypted and signed; keys, decrypted images and patched packages are separate material from the distributed ZIPs.

The container format and tooling are a different matter. Nordic Semiconductor publishes the DFU format and `pc-nrfutil` under a permissive BSD license (5-clause BSD). That covers using the format, not the vendor's firmware bytes.

## Public hosting

The project keeps the binaries, decrypted output, keys and signing material out of Git and public releases ([preservation handoff](preservation-handoff.md)). Hosting the recovered files on a project site would raise four separate concerns:

| Concern | What it is about |
| --- | --- |
| Copyright | Reproducing and publicly communicating the vendor's bundles, scenes and firmware without a license |
| Trademark | Using Colgate, hum or Rabbids branding in a way that suggests affiliation |
| Contract | App terms of service and distribution terms; preservation or research exceptions are narrow and do not cover a public download page |
| Anti-circumvention | Publishing a decrypted or re-signed firmware image, an extracted key or a patch tool — a different category from hosting the vendor's own ZIP; examples include DMCA §1201 (US) and Article 6 of the EUCD (EU) |

Retirement alone gives no permission. [Game asset search: other options](game-asset-search.md#preserving-the-binaries) A release of either collection would need a separate decision and, better, written permission from the rights holders: Colgate and Baracoda for firmware; Colgate and Ubisoft for the Rabbids content. No public release of either was approved or published by this review.

## What this project publishes

The project's own code and documentation, file lengths and SHA-256 digests, and tools that operate on files a user already holds — for example [the package verifier](firmware-inspection.md#repeat-the-package-checks) — contain no vendor bytes and are the intended public record. Keep the original files and any decrypted output in private storage.

## Limits

This review checked the repository for a license file or statement, read the existing notes on redistribution, and relied on the package provenance established elsewhere. It did not review any EULA, terms of service or license text and makes no legal determination. [Preservation handoff](preservation-handoff.md)
