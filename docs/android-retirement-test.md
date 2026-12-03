# Android retirement screen and local data clearing

On December 3, 2026, the original signed Colgate Connect Android **2.27.0 (7002)** installation showed the retirement screen in an Android 16 ARM64 emulator with the network disabled. Pressing Back from that screen triggered Android's app-data clear. The emulator was created for this test, had no Colgate account or brushing history, and was the only Android target involved. [Signed package fingerprints](android-archive-inventory.md) · [Colgate's US retirement notice](https://shop.colgate.com/pages/colgate-connect-retirement)

## Observed launches

Airplane mode was enabled with Wi-Fi and mobile data disabled. Android reported `Active default network: none`. Each test used the manifest launcher `com.kolibree.android.app.launcher.LauncherActivity`. The displayed date and zone came from the emulator's clock. Tests on December 11 and 12 simulated those dates.

| Build | Emulator clock | Observed result |
| --- | --- | --- |
| 2.27.0 | December 11, 23:45 UTC | `OnboardingActivity` showed the welcome screen and email and Google options. The email option led to an account form that said brushing stats require an email address. |
| 2.27.0 | December 11, 16:05 America/Los_Angeles | The app again opened `OnboardingActivity`. |
| 2.27.0 | December 12, 00:05 UTC | At the same UTC instant as the Los Angeles test, the launcher instead reached `DecommissionedActivity`. The screen displayed **App Retirement**, standalone-brush information, and Colgate's FAQ link. |
| 2.25.0 | December 12, 00:05 UTC | After installing 2.25.0 (6997) fresh in the disposable emulator, the app opened the welcome and account screen. This test had no cached account and leaves sign-in and access to historical data after the server shutdown unverified. |
| 2.16.0 | December 3 | A separate fresh Android 16 ARM64 emulator reached `OnboardingActivity` offline. The welcome screen offered email and Google. The email screen asked for name and email and offered existing-account login. Back returned to welcome, then to Android Home. Relaunch returned to welcome. Brush setup remained inaccessible through the anonymous screens exercised. |

After backing out of **App Retirement** in 2.27.0, the launcher became active. Android's system log recorded `clear data`, `clearApplicationUserData`, and then `android.intent.action.PACKAGE_DATA_CLEARED` for `com.colgate.hum`, within about a tenth of a second. Android defines that operation as clearing the application's private data, including databases stored there. The application remains installed. [Android app-data API](https://developer.android.com/reference/android/app/ActivityManager#clearApplicationUserData())

The English string pools in all 38 signature-verified Android forms, covering 33 app versions from 1.16.0 to 2.27.0, say that access to brushing stats requires an email address. The comparison read the compiled base resource table and any separate English resource table in the fingerprinted archive. Generic skip and later labels also appear in the same archives. The 2.16.0 runtime check establishes what the normal welcome and email screens offer on one fresh guest. A paired profile's ability to reach sync and calculate a checkup offline is a separate test. [Signed archive inventory](android-archive-inventory.md)

## Signed code path

The 2.27.0 manifest names `DecommissionedAppComponentFactory`. `classes2.dex` shows the date-dependent activity routing in `v00.h.a` and `.b` and the transition to the canonical retirement component in `DecommissionedActivity.onCreate` (`0x2d6974`). The retirement screen's Back callback calls `finish()` (`0x2d6678`). Its `onDestroy` (`0x2d69c0`) delegates to `DecommissionedViewModel.K7` (`0x2d6e38`) when that canonical activity is finishing. The cleanup checks for `dataDir/shared_prefs/datapp_preferences.xml` in `v00.b.b` (`0x4bc18c`). If the file exists and the activity manager is available, `v00.b.a` (`0x4bc1fc`) calls `clearApplicationUserData()`.

The confirmed local trigger is separate from when Colgate closes its servers. Keep using **December 11, 2026** as the publisher's cutoff and save anything important before then. If you already have a copy of the Android brushing database, the offline extractor reads that copy, including the available processed coverage, without needing the stock app. [Retirement and preservation options](retirement.md) · [Android database recovery](export-fields.md#recover-rows-from-a-saved-android-database)
