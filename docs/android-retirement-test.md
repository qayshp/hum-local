# Android retirement screen and local data clearing

**The December 11, 2026 US deadline has passed.** If your only history may be in Colgate Connect, leave the installation and its data intact. Avoid launching it to check the retirement screen, pressing Back from that screen, clearing storage, reinstalling or downgrading. Airplane mode did not prevent cleanup in this test. Start with [existing copies and recovery options](retirement.md) or [preserve a running emulator](export-fields.md#preserve-a-running-android-guest).

On December 3, 2026, the original signed Colgate Connect Android **2.27.0 (7002)** installation showed the retirement screen in an Android 16 ARM64 emulator with the network disabled. Pressing Back from that screen triggered Android's app-data clear. The emulator was created for this test, had no Colgate account or brushing history, and was the only Android target involved. [Signed package fingerprints](android-archive-inventory.md) · [Colgate's US retirement notice](https://shop.colgate.com/pages/colgate-connect-retirement)

## Observed launches

Airplane mode was enabled with Wi-Fi and mobile data disabled. Android reported `Active default network: none`. Each test used the manifest launcher `com.kolibree.android.app.launcher.LauncherActivity`. The displayed date and zone came from the emulator's clock. Tests on December 11 and 12 simulated those dates.

| Build | Emulator clock | Observed result |
| --- | --- | --- |
| 2.27.0 | December 11, 23:45 UTC | `OnboardingActivity` showed the welcome screen and email and Google options. The email option led to an account form that said brushing stats require an email address. |
| 2.27.0 | December 11, 16:05 America/Los_Angeles | The app again opened `OnboardingActivity`. |
| 2.27.0 | December 12, 00:05 UTC | At the same UTC instant as the Los Angeles test, the launcher instead reached `DecommissionedActivity`. The screen displayed **App Retirement**, standalone-brush information, and Colgate's FAQ link. |
| 2.25.0 | December 12, 00:05 UTC | A fresh install of 2.25.0 (6997) opened the welcome and account screen. This guest had no cached account or network access. It could not test sign-in or historical data retrieval. |
| 2.16.0 | December 3 | A separate fresh Android 16 ARM64 emulator reached `OnboardingActivity` offline. The welcome screen offered email and Google. The email screen asked for name and email and offered existing-account login. Back returned to welcome, then to Android Home. Relaunch returned to welcome. Brush setup remained inaccessible through the anonymous screens exercised. |

After backing out of **App Retirement** in 2.27.0, the launcher became active. Android's system log recorded `clear data`, `clearApplicationUserData`, and then `android.intent.action.PACKAGE_DATA_CLEARED` for `com.colgate.hum`, within about a tenth of a second. Android defines that operation as clearing the application's private data, including databases stored there. The application remains installed. [Android app-data API](https://developer.android.com/reference/android/app/ActivityManager#clearApplicationUserData())

The English string pools in all 38 signature-verified Android forms, covering 33 app versions from 1.16.0 to 2.27.0, say that access to brushing stats requires an email address. The comparison read the compiled base resource table and any separate English resource table in the fingerprinted archive. Generic skip and later labels also appear in the same archives. The 2.16.0 runtime check establishes what the normal welcome and email screens offer on one fresh guest. A paired profile's ability to reach sync and calculate a checkup offline is a separate test. [Signed archive inventory](android-archive-inventory.md)

## Signed code path

The 2.27.0 manifest names `DecommissionedAppComponentFactory`. `classes2.dex` shows the date-dependent activity routing in `v00.h.a` and `.b` and the transition to the canonical retirement component in `DecommissionedActivity.onCreate` (`0x2d6974`). The retirement screen's Back callback calls `finish()` (`0x2d6678`). Its `onDestroy` (`0x2d69c0`) delegates to `DecommissionedViewModel.K7` (`0x2d6e38`) when that canonical activity is finishing. The cleanup checks for `dataDir/shared_prefs/datapp_preferences.xml` in `v00.b.b` (`0x4bc18c`). If the file exists and the activity manager is available, `v00.b.a` (`0x4bc1fc`) calls `clearApplicationUserData()`.

This test establishes a local cleanup path. It leaves the exact server shutdown time and the effect on a specific person's installation unknown. A [December 11 sign-in on 2.17.0](android-games.md#mac-emulator-launch) succeeded on another guest. We have no verified post-deadline sign-in or sync procedure. If you already have a consistent copy of the Android brushing database, the [offline extractor](export-fields.md#recover-rows-from-a-saved-android-database) can read supported rows and any decodable surface data without opening Connect.
