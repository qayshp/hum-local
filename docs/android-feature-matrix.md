# Android feature evidence across archived releases

Each row comes from an actual base APK and every included configuration split. Versions and build codes are read from the base manifest. A DEX class entry means the package defines the class. A screen or library can be bundled while a particular handle, storefront or account cannot use it. [Per-file evidence and archive hashes](../evidence/android-features.json)

The cells list M for a manifest component, C for a defined DEX class, S for an exact DEX string, F for a native library or asset filename and R for a compiled resource-name match. The loader catalogue table shows the actual version declared in the bundled JSON. A dash means none of this scanner's markers matched in the archived splits. Obfuscation, different names and missing platform splits can affect detection.

- The whitening feature marker appears between the sampled releases 1.16.2 and 1.18.0.
- The Mindful Moment marker disappears between the sampled releases 1.18.1 and 2.0.0.
- The Fitness Friday marker disappears between the sampled releases 1.18.1 and 2.0.0.
- The Pirate activity marker disappears between the sampled releases 2.17.0 and 2.18.0.
- The retirement notice marker appears between the sampled releases 2.23.0 and 2.24.1.
- The retirement screen marker appears between the sampled releases 2.25.0 and 2.27.0.

## Brush communication and history

| Release (build), archive | Pairing | BLE streaming | Files service | Offline history | KML native library | Surface data |
| --- | --- | --- | --- | --- | --- | --- |
| 1.16.0 (5738), 20 APKs | MC | S | S | C | F | C |
| 1.16.1 (5744), 20 APKs | MC | S | S | C | F | C |
| 1.16.2 (5746), 20 APKs | MC | S | S | C | F | C |
| 1.18.0 (5926), 20 APKs | MC | S | S | C | F | C |
| 1.18.1 (5937), 20 APKs | MC | S | S | C | F | C |
| 2.0.0 (6078), 20 APKs | MC | S | S | C | F | C |
| 2.1.0 (6125), 20 APKs | MC | S | S | C | F | C |
| 2.2.0 (6156), 20 APKs | MC | S | S | C | F | C |
| 2.3.0 (6199), APK | MC | S | S | C | F | C |
| 2.3.0 (6199), 20 APKs | MC | S | S | C | F | C |
| 2.3.1 (6209), 20 APKs | MC | S | S | C | F | C |
| 2.4.0 (6291), 20 APKs | MC | S | S | C | F | C |
| 2.5.0 (6333), 20 APKs | MC | S | S | C | F | C |
| 2.6.0 (6430), APK | MC | S | S | C | F | C |
| 2.7.0 (6473), APK | MC | S | S | C | F | C |
| 2.8.0 (6511), APK | MC | S | S | C | F | C |
| 2.9.0 (6564), APK | MC | S | S | C | F | C |
| 2.10.0 (6606), APK | MC | S | S | C | F | C |
| 2.11.0 (6654), 20 APKs | MC | S | S | C | F | C |
| 2.11.0 (6654), APK | MC | S | S | C | F | C |
| 2.12.0 (6703), 20 APKs | MC | S | S | C | F | C |
| 2.13.0 (6715), APK | MC | S | S | C | F | C |
| 2.13.0 (6715), 20 APKs | MC | S | S | C | F | C |
| 2.14.0 (6719), APK | MC | S | S | C | F | C |
| 2.14.0 (6719), 20 APKs | MC | S | S | C | F | C |
| 2.15.1 (6779), APK | MC | S | S | C | F | C |
| 2.16.0 (6809), APK | MC | S | S | C | F | C |
| 2.17.0 (6825), 4 APKs 5f1b4119 | MC | S | S | C | F | C |
| 2.17.0 (6825), 4 APKs 43687db6 | MC | S | S | C | F | C |
| 2.18.0 (6829), 20 APKs | MC | S | S | C | F | C |
| 2.19.0 (6930), 4 APKs | MC | S | S | C | F | C |
| 2.20.0 (6980), 4 APKs | MC | S | S | C | F | C |
| 2.21.0 (6984), 20 APKs | MC | S | S | C | F | C |
| 2.22.0 (6988), 4 APKs | MC | S | S | C | F | C |
| 2.23.0 (6990), 4 APKs | MC | S | S | C | F | C |
| 2.24.1 (6995), 4 APKs | MC | S | S | C | F | C |
| 2.25.0 (6997), 4 APKs | MC | S | S | C | F | C |
| 2.27.0 (7002), 4 APKs | MC | S | S | C | F | C |

## Games and engine

| Release (build), archive | Game framework | Pirate game | Unity runtime | Game middleware |
| --- | --- | --- | --- | --- |
| 1.16.0 (5738), 20 APKs | MC | MC | CF | MCF |
| 1.16.1 (5744), 20 APKs | MC | MC | CF | MCF |
| 1.16.2 (5746), 20 APKs | MC | MC | CF | MCF |
| 1.18.0 (5926), 20 APKs | MC | MC | CF | MCF |
| 1.18.1 (5937), 20 APKs | MC | MC | CF | MCF |
| 2.0.0 (6078), 20 APKs | MC | MC | CF | MCF |
| 2.1.0 (6125), 20 APKs | MC | MC | CF | MCF |
| 2.2.0 (6156), 20 APKs | MC | MC | CF | MCF |
| 2.3.0 (6199), APK | MC | MC | CF | MCF |
| 2.3.0 (6199), 20 APKs | MC | MC | CF | MCF |
| 2.3.1 (6209), 20 APKs | MC | MC | CF | MCF |
| 2.4.0 (6291), 20 APKs | MC | MC | CF | MCF |
| 2.5.0 (6333), 20 APKs | MC | MC | CF | MCF |
| 2.6.0 (6430), APK | MC | MC | CF | MCF |
| 2.7.0 (6473), APK | MC | MC | CF | MCF |
| 2.8.0 (6511), APK | MC | MC | CF | MCF |
| 2.9.0 (6564), APK | MC | MC | CF | MCF |
| 2.10.0 (6606), APK | MC | MC | CF | MCF |
| 2.11.0 (6654), 20 APKs | MC | MC | CF | MCF |
| 2.11.0 (6654), APK | MC | MC | CF | MCF |
| 2.12.0 (6703), 20 APKs | MC | MC | CF | MCF |
| 2.13.0 (6715), APK | MC | MC | CF | MCF |
| 2.13.0 (6715), 20 APKs | MC | MC | CF | MCF |
| 2.14.0 (6719), APK | MC | MC | CF | MCF |
| 2.14.0 (6719), 20 APKs | MC | MC | CF | MCF |
| 2.15.1 (6779), APK | MC | MC | CF | MCF |
| 2.16.0 (6809), APK | MC | MC | CF | MCF |
| 2.17.0 (6825), 4 APKs 5f1b4119 | MC | MC | CF | MCF |
| 2.17.0 (6825), 4 APKs 43687db6 | MC | MC | CF | MCF |
| 2.18.0 (6829), 20 APKs | MC | — | — | — |
| 2.19.0 (6930), 4 APKs | MC | — | — | — |
| 2.20.0 (6980), 4 APKs | MC | — | — | — |
| 2.21.0 (6984), 20 APKs | MC | — | — | — |
| 2.22.0 (6988), 4 APKs | MC | — | — | — |
| 2.23.0 (6990), 4 APKs | MC | — | — | — |
| 2.24.1 (6995), 4 APKs | MC | — | — | — |
| 2.25.0 (6997), 4 APKs | MC | — | — | — |
| 2.27.0 (7002), 4 APKs | MC | — | — | — |

## Loader catalogue

| Release (build), archive | Loader | GoPirate | Rabbids | Archaeology |
| --- | --- | --- | --- | --- |
| 1.16.0 (5738), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 1.16.1 (5744), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 1.16.2 (5746), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 1.18.0 (5926), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 1.18.1 (5937), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.0.0 (6078), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.1.0 (6125), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.2.0 (6156), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.3.0 (6199), APK | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.3.0 (6199), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.3.1 (6209), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.4.0 (6291), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.5.0 (6333), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.6.0 (6430), APK | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.7.0 (6473), APK | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.8.0 (6511), APK | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.9.0 (6564), APK | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.10.0 (6606), APK | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.11.0 (6654), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.11.0 (6654), APK | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.12.0 (6703), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.13.0 (6715), APK | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.13.0 (6715), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.14.0 (6719), APK | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.14.0 (6719), 20 APKs | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.15.1 (6779), APK | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.16.0 (6809), APK | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.17.0 (6825), 4 APKs 5f1b4119 | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.17.0 (6825), 4 APKs 43687db6 | 3.0.3 | 2.5 | 2.7 | 2.3 |
| 2.18.0 (6829), 20 APKs | — | — | — | — |
| 2.19.0 (6930), 4 APKs | — | — | — | — |
| 2.20.0 (6980), 4 APKs | — | — | — | — |
| 2.21.0 (6984), 20 APKs | — | — | — | — |
| 2.22.0 (6988), 4 APKs | — | — | — | — |
| 2.23.0 (6990), 4 APKs | — | — | — | — |
| 2.24.1 (6995), 4 APKs | — | — | — | — |
| 2.25.0 (6997), 4 APKs | — | — | — | — |
| 2.27.0 (7002), 4 APKs | — | — | — | — |

## Coaching

| Release (build), archive | Guided brushing | Mind Your Speed | Test Your Angles | Test Brushing | Jaw assets |
| --- | --- | --- | --- | --- | --- |
| 1.16.0 (5738), 20 APKs | MC | MC | MC | MC | F |
| 1.16.1 (5744), 20 APKs | MC | MC | MC | MC | F |
| 1.16.2 (5746), 20 APKs | MC | MC | MC | MC | F |
| 1.18.0 (5926), 20 APKs | MC | MC | MC | MC | F |
| 1.18.1 (5937), 20 APKs | MC | MC | MC | MC | F |
| 2.0.0 (6078), 20 APKs | MC | MC | MC | MC | F |
| 2.1.0 (6125), 20 APKs | MC | MC | MC | MC | F |
| 2.2.0 (6156), 20 APKs | MC | MC | MC | MC | F |
| 2.3.0 (6199), APK | MC | MC | MC | MC | F |
| 2.3.0 (6199), 20 APKs | MC | MC | MC | MC | F |
| 2.3.1 (6209), 20 APKs | MC | MC | MC | MC | F |
| 2.4.0 (6291), 20 APKs | MC | MC | MC | MC | F |
| 2.5.0 (6333), 20 APKs | MC | MC | MC | MC | F |
| 2.6.0 (6430), APK | MC | MC | MC | MC | F |
| 2.7.0 (6473), APK | MC | MC | MC | MC | F |
| 2.8.0 (6511), APK | MC | MC | MC | MC | F |
| 2.9.0 (6564), APK | MC | MC | MC | MC | F |
| 2.10.0 (6606), APK | MC | MC | MC | MC | F |
| 2.11.0 (6654), 20 APKs | MC | MC | MC | MC | F |
| 2.11.0 (6654), APK | MC | MC | MC | MC | F |
| 2.12.0 (6703), 20 APKs | MC | MC | MC | MC | F |
| 2.13.0 (6715), APK | MC | MC | MC | MC | F |
| 2.13.0 (6715), 20 APKs | MC | MC | MC | MC | F |
| 2.14.0 (6719), APK | MC | MC | MC | MC | F |
| 2.14.0 (6719), 20 APKs | MC | MC | MC | MC | F |
| 2.15.1 (6779), APK | MC | MC | MC | MC | F |
| 2.16.0 (6809), APK | MC | MC | MC | MC | F |
| 2.17.0 (6825), 4 APKs 5f1b4119 | MC | MC | MC | MC | F |
| 2.17.0 (6825), 4 APKs 43687db6 | MC | MC | MC | MC | F |
| 2.18.0 (6829), 20 APKs | MC | MC | MC | MC | F |
| 2.19.0 (6930), 4 APKs | MC | MC | MC | MC | F |
| 2.20.0 (6980), 4 APKs | MC | MC | MC | MC | F |
| 2.21.0 (6984), 20 APKs | MC | MC | MC | MC | F |
| 2.22.0 (6988), 4 APKs | MC | MC | MC | MC | F |
| 2.23.0 (6990), 4 APKs | MC | MC | MC | MC | F |
| 2.24.1 (6995), 4 APKs | MC | MC | MC | MC | F |
| 2.25.0 (6997), 4 APKs | MC | MC | MC | MC | F |
| 2.27.0 (7002), 4 APKs | MC | MC | MC | MC | F |

## App and account

| Release (build), archive | Onboarding | Journal | Rewards and challenges | Whitening | Mindful Moment | Fitness Friday |
| --- | --- | --- | --- | --- | --- | --- |
| 1.16.0 (5738), 20 APKs | MC | MC | MC | — | MC | MC |
| 1.16.1 (5744), 20 APKs | MC | MC | MC | — | MC | MC |
| 1.16.2 (5746), 20 APKs | MC | MC | MC | — | MC | MC |
| 1.18.0 (5926), 20 APKs | MC | MC | MC | C | MC | MC |
| 1.18.1 (5937), 20 APKs | MC | MC | MC | C | MC | MC |
| 2.0.0 (6078), 20 APKs | MC | MC | MC | C | — | — |
| 2.1.0 (6125), 20 APKs | MC | MC | MC | C | — | — |
| 2.2.0 (6156), 20 APKs | MC | MC | MC | C | — | — |
| 2.3.0 (6199), APK | MC | MC | MC | C | — | — |
| 2.3.0 (6199), 20 APKs | MC | MC | MC | C | — | — |
| 2.3.1 (6209), 20 APKs | MC | MC | MC | C | — | — |
| 2.4.0 (6291), 20 APKs | MC | MC | MC | C | — | — |
| 2.5.0 (6333), 20 APKs | MC | MC | MC | C | — | — |
| 2.6.0 (6430), APK | MC | MC | MC | C | — | — |
| 2.7.0 (6473), APK | MC | MC | MC | MC | — | — |
| 2.8.0 (6511), APK | MC | MC | MC | MC | — | — |
| 2.9.0 (6564), APK | MC | MC | MC | MC | — | — |
| 2.10.0 (6606), APK | MC | MC | MC | MC | — | — |
| 2.11.0 (6654), 20 APKs | MC | MC | MC | MC | — | — |
| 2.11.0 (6654), APK | MC | MC | MC | MC | — | — |
| 2.12.0 (6703), 20 APKs | MC | MC | MC | MC | — | — |
| 2.13.0 (6715), APK | MC | MC | MC | MC | — | — |
| 2.13.0 (6715), 20 APKs | MC | MC | MC | MC | — | — |
| 2.14.0 (6719), APK | MC | MC | MC | MC | — | — |
| 2.14.0 (6719), 20 APKs | MC | MC | MC | MC | — | — |
| 2.15.1 (6779), APK | MC | MC | MC | MC | — | — |
| 2.16.0 (6809), APK | MC | MC | MC | MC | — | — |
| 2.17.0 (6825), 4 APKs 5f1b4119 | MC | MC | MC | MC | — | — |
| 2.17.0 (6825), 4 APKs 43687db6 | MC | MC | MC | MC | — | — |
| 2.18.0 (6829), 20 APKs | MC | MC | MC | MC | — | — |
| 2.19.0 (6930), 4 APKs | MC | MC | MC | MC | — | — |
| 2.20.0 (6980), 4 APKs | MC | MC | MC | MC | — | — |
| 2.21.0 (6984), 20 APKs | MC | MC | MC | MC | — | — |
| 2.22.0 (6988), 4 APKs | MC | MC | MC | MC | — | — |
| 2.23.0 (6990), 4 APKs | MC | MC | MC | MC | — | — |
| 2.24.1 (6995), 4 APKs | MC | MC | MC | MC | — | — |
| 2.25.0 (6997), 4 APKs | MC | MC | MC | MC | — | — |
| 2.27.0 (7002), 4 APKs | MC | MC | MC | MC | — | — |

## Retirement

| Release (build), archive | Retirement notice | Retirement screen |
| --- | --- | --- |
| 1.16.0 (5738), 20 APKs | — | — |
| 1.16.1 (5744), 20 APKs | — | — |
| 1.16.2 (5746), 20 APKs | — | — |
| 1.18.0 (5926), 20 APKs | — | — |
| 1.18.1 (5937), 20 APKs | — | — |
| 2.0.0 (6078), 20 APKs | — | — |
| 2.1.0 (6125), 20 APKs | — | — |
| 2.2.0 (6156), 20 APKs | — | — |
| 2.3.0 (6199), APK | — | — |
| 2.3.0 (6199), 20 APKs | — | — |
| 2.3.1 (6209), 20 APKs | — | — |
| 2.4.0 (6291), 20 APKs | — | — |
| 2.5.0 (6333), 20 APKs | — | — |
| 2.6.0 (6430), APK | — | — |
| 2.7.0 (6473), APK | — | — |
| 2.8.0 (6511), APK | — | — |
| 2.9.0 (6564), APK | — | — |
| 2.10.0 (6606), APK | — | — |
| 2.11.0 (6654), 20 APKs | — | — |
| 2.11.0 (6654), APK | — | — |
| 2.12.0 (6703), 20 APKs | — | — |
| 2.13.0 (6715), APK | — | — |
| 2.13.0 (6715), 20 APKs | — | — |
| 2.14.0 (6719), APK | — | — |
| 2.14.0 (6719), 20 APKs | — | — |
| 2.15.1 (6779), APK | — | — |
| 2.16.0 (6809), APK | — | — |
| 2.17.0 (6825), 4 APKs 5f1b4119 | — | — |
| 2.17.0 (6825), 4 APKs 43687db6 | — | — |
| 2.18.0 (6829), 20 APKs | — | — |
| 2.19.0 (6930), 4 APKs | — | — |
| 2.20.0 (6980), 4 APKs | — | — |
| 2.21.0 (6984), 20 APKs | — | — |
| 2.22.0 (6988), 4 APKs | — | — |
| 2.23.0 (6990), 4 APKs | — | — |
| 2.24.1 (6995), 4 APKs | CR | — |
| 2.25.0 (6997), 4 APKs | CR | — |
| 2.27.0 (7002), 4 APKs | CSR | MCR |

## Interpretation and reproduction

The game framework and the named brushing activities have distinct markers. The loader catalogue records package-declared content versions. It cannot establish that the corresponding levels were delivered to a device, accessible in the Hum UI or playable offline. Jaw mesh files show visual resources; they do not establish that a mouth-area classifier is present. The two KML Java markers identify local analysis entry points. Only the native library column checks for the packaged shared library. The JSON lists its actual ABI or ABIs. [Pirate and Unity investigation](android-games.md)

The BLE and Files columns match named characteristic strings. The JSON also lists the manifest's Bluetooth permissions and hardware declarations. [The communication catalogue](device-communication.md) traces individual operations and model-specific behavior in the signed 2.27.0 build.

Retirement-screen evidence records a packaged screen or factory. A working offline user interface, a specific retirement date, successful pairing or a completed historical transfer each requires separate control-flow or runtime evidence. This scanner does not install apps, contact Colgate, connect to a handle or verify publisher signatures. Match the archive digest to an independent verification record before attributing an APK to the publisher. [Signature and archive inventory](../evidence/android-archives.json) · [Signed release analysis](android-releases.md)

Recreate both files from the repository root with Python 3.11 or later.

```sh
python tools/inventory_android_features.py PATH_TO_ARCHIVES --json evidence/android-features.json --markdown docs/android-feature-matrix.md
```
