# Family dashboard

The first [Phase 5 dashboard](https://github.com/qayshp/hum-local/issues/16) reads the same validated [Phase 2 database](consolidation.md) as Family Coach history. Use it on a trusted computer with permission to see **the entire collection**. Anyone who can open the file can see all its profiles, sources and details. Filters provide no access control. For an isolated one-profile experiment use the [restricted reader](scoped-dashboard.md).

## Try it without family data

From the source checkout with Python 3.11+, Tk and the [base dependencies](../CONTRIBUTING.md), run

```powershell
python -B -m hum_local.dashboard_demo
```

The demo creates a temporary SQLite database from fictional inputs, opens the dashboard and removes the temporary database when you close the window. It uses a test fixture from the checkout. It requires no brush, sign-in, server or original Colgate software.

1. **Brush sessions** shows 12 sessions from 13 receipts, including two different recordings at the same time. Eight sessions have synthetic estimates. Mean coverage is 65.4% across those eight. The dated sessions run from November 2 to 25, 2026. One session has no brush date.
2. Double-click **Robin** to see five sessions. Select **Coral** to see three from the replacement brush. Choose **Latest 7 days** to narrow those to November 23. **View records** opens the matching session with its receipt and model details.
3. Return to **Dashboard**, choose **Reset**, then select **Needs review** under **Person**. **View records** shows both competing decisions. Neither person receives that session in their own totals.
4. Reset and open **Weekly trends**. The newest week has two sessions and two estimates, averaging 80.0% coverage. The oldest has three sessions and two estimates, averaging 45.5%. Choose a surface to see how its mean changed.
5. Switch to **Recovered reports** and **Surface times**. Two of the three rows contain measurements. The lower front teeth, outer surface, have a recorded zero in one row. The other two omit it. The upper front teeth, outer surface, average 3.80 seconds across two rows.
6. Change **Duration source** from **Saved milliseconds** to **Reported seconds**. The fictional mean changes from 96.00 to 95.67 seconds. In **Duration check**, select **Identical timestamps** and choose **View group**. One report has a duration of 88 seconds even though its creation and end times are equal.

## Open an existing collection

In current source, choose **History…** in disconnected Family Coach, select an existing consolidated SQLite file and choose **Dashboard**. Alternatively use [Open source → Consolidated family database…](windows-quickstart.md#view-a-consolidated-family-database) in the desktop history viewer. A [restored backup](encrypted-history.md#keep-a-backup-and-test-it) is a plaintext database. Protect it like the original.

- **Person** uses the recorded assignment and saved decisions. People with similar names have installation labels and short IDs. **Unknown** means no person was identified, **Unassigned** means the assignment was deliberately cleared, and **Needs review** means evidence conflicts. These sessions stay in the overall count. Current roster defaults have no effect.
- **Brush** groups confirmed aliases for a handle. A replacement handle stays separate. **Check link** counts sessions that may duplicate a recording on another handle. They remain separate until a link is confirmed.
- **Period** offers all dates, undated records, a calendar month, or the latest 7, 30 or 90 calendar days. These windows end on the newest dated record in the selected source, including that day. Changing person or brush keeps the same endpoint. Brush dates use the device clock in UTC and may be wrong. A zero timestamp is undated. Only **All dates** and **Undated** include missing dates. Weekly rows start on Mondays and cover just the selected days with records. Gaps have no inferred activity.
- **View records** carries the matching record IDs into History. The section buttons still show whole-database counts. **Filter rows** searches within the selection. Use **Show all rows** or switch sections to clear the selection. **Dashboard** returns to your filters. **Reset** and switching sources reset the filters. **Refresh** validates a new snapshot and resets the dashboard.

## Read the measurements

| Source | One counted entry | What contributes to the means |
| --- | --- | --- |
| Brush sessions | One recognized recording on a confirmed handle group, regardless of receipt count | Motor duration comes from the frame. Coverage and surface times are saved estimates from the supported Colgate Connect Android 2.27.0 ARM64 engine. The dashboard runs no model. Distinct competing scores exclude the session from model means. Its motor time and all score details remain available. |
| Recovered reports | One upstream Realm row within its installation, even with multiple reports | Saved duration and decoded effective surface times are reported separately. A saved name is a label within the installation. No handle link or percentage is inferred. The calendar day uses the assigned date, then the creation date, then the end date, preserving the date as written. The details retain the original fields. |

When recovered versions differ, the dashboard checks the name, day, each duration field and set of effective surface times independently. Conflicting names have their own filter. A disagreement on the day leaves it undated. A disagreement on a duration or the set of times excludes that value or set from its means. **View records** retains each version and its source digest.

**With times** counts entries with at least one usable numeric effective surface time, including zero. Means weight each eligible entry once. Parentheses give contributors over all entries in the row or selection. A dash means no available value. Each of the 16 surfaces has its own contributor count. **Unavailable** includes missing values and excluded conflicts. Bars compare mean times within the current selection and rescale when the selection changes.

Recovered reports, live observations and recordings may describe the same brushing. The dashboard never adds these sources together. Live observations, unrecognized inputs and import warnings remain in History. Sync, pending work and backup status cannot be established from this snapshot. Viewing, filtering and refreshing are read-only and require no background connection.

## Check reported duration

Choose **Recovered reports**. The duration selector replaces the brush selector because these reports carry no confirmed handle link. **Saved milliseconds** uses `duration_ms` from `durationMs` and is the default when available. **Reported seconds** interprets the preserved `reported_duration` text from Colgate's `duration` as seconds. It becomes the default when the report only has that field. The [iPhone evidence](ios-local-history.md#what-a-real-backup-yielded) supports that interpretation for the tested recovery. The source has no explicit unit for this field.

Choose one source for the summary, per-person table and weekly trends. Each mean gives the contributing count over the selection. There is no substitution from the other field when a value is missing. Plain nonnegative decimals with up to 19 integer digits and six fractional digits qualify. Zero counts. Unsupported text stays in the details. History displays saved milliseconds when present, otherwise a labeled reported duration. No export or database migration is needed.

**Duration check** always compares reported seconds with the interval from `created_by_user_at` to `end_date`, even when you select **Saved milliseconds**. Comparisons use the original time offsets at microsecond precision before display rounding. The assigned calendar day only controls dates and filters.

- **Exact match** includes two measured zeros. **Identical timestamps** isolates positive durations with a zero interval.
- A longer interval is split at one second. A positive interval below the report is **Shorter interval**. The difference column shows the minimum and maximum of interval minus reported seconds.
- **End before start** flags a reversed interval and excludes it from interval means. **Cannot compare** covers missing or unparseable values and disagreement between versions. Each input must agree independently. The reader never combines a start from one version with an end supplied only in another.

Select a group and choose **View group** to inspect the original evidence. A timestamp difference alone does not establish a pause, a clock error or active motor time. Surface time is another independent measurement. The dashboard never uses either as a replacement for duration.

## Review one session in Family Coach

Use this option only if you can view and change the **full local family database**. The permission checkbox asks you to confirm that authority. It does not enforce profile access. The standalone `history_viewer --consolidated` command and **Open source** in the history viewer keep their read-only behavior. The [synthetic demo](#try-it-without-family-data) also offers review so you can practice without changing a real collection.

1. In disconnected Family Coach, choose **History…** and open the full collection. In **Sessions**, select the recognized recording to review. To find a conflict, filter **Dashboard → Person → Needs review**, then choose **View records**.
2. Choose **Review assignment…**. Compare the date, motor duration, session ID, original receipts and any prior decisions. Check the installation and full profile ID when names repeat. A possible duplicate on a different handle stays separate.
3. Choose an existing person or **Unassigned** to explicitly clear the assignment. Enter the reviewer and the reason. Confirm permission and select **Save decision…**. Review the database path, the change and the number of active decisions it will supersede. Choose **Yes** to save this one decision. Canceling or declining leaves the file unchanged.
4. On success the viewer refreshes, clears the filters and reselects the recording. Check the assignment and the history of decisions. To correct it again, append another reviewed decision.

Only a confirmed save opens the database for writing. Inside one SQLite write transaction the store rebuilds the view, checks it against the snapshot you reviewed (including decision order), then appends one timestamped decision. Changes since opening the view, even a new source elsewhere in the database, require fresh review. The dialog will not automatically retry. The decision cites all active assignment decisions across the recording's confirmed receipts. Originals, earlier decisions, measurement sources and the session total survive. The demo's **Needs review** example gives Robin six sessions instead of five if you choose Robin. The overall count stays at 12.

This changes the local assignment of one recording only. It cannot edit a recovered report, a live observation, a roster default, a brush or a sync service. A file has no enrollment or sync queue. The [restricted dashboard](scoped-dashboard.md) remains read-only.

## Review a pending assignment

In the [two-client demo](sync-conflict.md#try-a-correction-in-family-coach), the same dialog reads from a full client's journal. A confirmed save queues one decision there. Choose **Sync both** to exchange changes. **Pending 0** can coexist with **Needs review 1** when both uploads arrived and the reviewers disagreed. Check the [status footer](sync-status.md#what-the-footer-means) for the selected client's last successful exchange and whether a backup covers the current journal. This [Phase 5](https://github.com/qayshp/hum-local/issues/16) prototype accepts only its own synthetic household.

## Compare two synchronized clients

The [comparison test](../tests/test_sync_dashboard.py) requires the [recovery-drill extra](../CONTRIBUTING.md#component-checks). It runs without a display. Both synthetic clients have full permission. At each revision it writes separate [Phase 2](consolidation.md) snapshots, opens each read-only, builds the dashboard data and checks it against fixed expectations and the [relay](sync-permissions.md). Run it from the checkout with `python -B -Werror -m unittest tests/test_sync_dashboard.py`.

| Confirmed revision | First person | Second person | Needs review |
| --- | ---: | ---: | ---: |
| 4 · Before edits | 1 | 1 | 0 |
| 6 · One client confirmed the assignment offline and the other cleared it, then both reconnected | 1 | 0 | 1 |
| 7 · A reviewer restored the original assignment and cited both decisions | 1 | 1 | 0 |

Both views retain the two sessions at every step. Only the 16-second session has a model estimate (8% coverage and 16 surface times). Its score stays in the household totals throughout the dispute. The original competing decisions remain in each database after review. The experiment exercises the in-process relay and the dashboard's data model. This comparison builds decisions directly. The separate [Mac and Windows trial](sync-conflict.md#mac-to-windows-confirmation) drives the review dialog on both computers.

## Verification

```powershell
python -B -Werror -m unittest discover -s tests -p "test_dashboard*.py" -v
python -B -Werror -m unittest discover -s tests -p "test_reported_duration.py" -v
python -B -Werror -m unittest discover -s tests -p "test_consolidated*.py" -v
python -B -Werror -m unittest discover -s tests -p "test_assignment_review.py" -v
python -B -Werror -m unittest discover -s tests -p "test_consolidation.py" -v
```

On December 26, 2026, the Surface tested [`9a399fe`](https://github.com/qayshp/hum-local/commit/9a399fe11972eba636ef40c3316936be8e5a58a0) on Windows 11 ARM64 with CPython 3.12.10 and Tk 8.6. The synthetic Family Coach picker, filters, row details, dates, measurement denominators, missing and zero values, and refresh after file removal were checked. A separate synthetic test opened 8,000 recovered rows across five saved names and reached the eighth page of 1,600 matching rows for one name. The database bytes stayed identical and no side files appeared during viewing. Both normal exit and closing during startup removed the demo database. Tk tests require a display. These checks cover the local source build only.

All 13 dashboard tests and eight consolidated viewer and row tests passed with warnings treated as errors. The full suite passed 562 tests and skipped the open-file replacement test for the sync authority on Windows. Repeated external Windows `PrintWindow` captures sometimes stalled the test window. The same tab and size changes completed without screen capture, including 35 successive changes. The cause of the capture stall remains unresolved.

On the same date, macOS 27.3 arm64 with CPython 3.14.11 and Tk 9.0 passed all 563 tests after integration at `abff9c0`. A separate run changed the window size, source and tab 35 times, including 760 × 520. The tables and record button stayed mapped. The filters gave five, three and one matching session in turn. Opening the last record left the database bytes unchanged with no side files or callback errors. This check used no external window capture.

Adding the two-client comparison at [`22cd86d`](https://github.com/qayshp/hum-local/commit/22cd86d02d0d4e7c536c19d9cf077d15ebc3d2ea) brought the clean Mac run to 564 passes with no skips. All 13 dashboard and eight viewer and row tests passed with warnings treated as errors. All 52 sync tests, including the comparison, passed the same way on CPython 3.11.18 and 3.14.11. These comparisons used local synthetic clients on one computer. The [earlier Mac to Windows exchange](sync-process.md#first-mac-to-windows-exchange) predates this dashboard.

On December 26, 2026, the local correction changes based on `42ca0dd` passed five review, 14 consolidation, 13 dashboard and eight viewer and row tests on Windows 11 ARM64, CPython 3.12.10 and Tk 8.6. Tests used disposable data, real SQLite and Tk controls, and simulated confirmation responses. They covered a cleared assignment, conflicts across receipts, identical names, decision order, a competing write, an unrelated import, canceling, and restoring the corrected archive. A keyboard check at 760 × 520 followed the same session through review and refresh. No restricted client or live synchronization participated in these checks.

After including [the scoped reader](scoped-dashboard.md) at `cb9e6a0`, the combined Windows suite with the local corrections ran 590 tests with warnings treated as errors. It passed 589 and skipped the sync test that replaces an open SQLite file on Windows. The scoped reader is a separate read-only window.

The Surface [local review change](https://github.com/qayshp/hum-local/commit/f97bf91c79bd54e13b68833023beaba81d935805) passed all 590 tests without skips on the Mac. A subsequent synthetic Mac demo exercised a confirmed correction using a simulated confirmation response. The selected person went from five to six sessions and the total remained 12. On macOS the native button surface could hide the white selected label. A visual check on Tk 9.0 confirmed readable system text and a checkmark on the selected source in both dashboard views.

On December 26, 2026, the reported-duration changes based on `3b95d00` passed all 29 focused duration, dashboard and consolidated viewer tests on Windows 11 ARM64 (CPython 3.12.10, Tk 8.6) and macOS ARM64 (CPython 3.14.11, Tk 9.0). The full Windows suite passed 610 tests and skipped one open-file replacement test. Synthetic checks included distinct sources, measured zeros, malformed inputs, conflicting versions, time offsets and exact interval categories. A separate private Mac check compared the displayed profile means against an independent calculation from the original report, verified the filtered group IDs and confirmed identical database bytes after viewing. The data, screenshots and household totals remain outside Git.

After integrating the journal changes at [`6b65548`](https://github.com/qayshp/hum-local/commit/6b65548ca54d6d3ea624c9fc7d92288681096cdf), Windows passed 621 tests with the same open-file skip. The private Mac viewer passed all 29 focused tests again. Two additional sync modules skipped in that viewer environment because it lacks the optional recovery dependency. The read-only database check matched every record ID across all pages of each duration group.
