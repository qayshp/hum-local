# Save Colgate check-up screens

Use screenshots you already saved, or capture a check-up that is still on screen. **The US account deadline passed on December 11, 2026.** Avoid opening the app or dismissing a retirement screen to look for more. Dismissing it cleared local app data in an Android 2.27.0 emulator. If you have a computer backup, [try recovering the original iPhone records](ios-local-history.md) for more precise surface times. The [tested personal-data PDFs](export-fields.md#what-the-emailed-request-returned) omitted sessions. [Retirement and recovery options](retirement.md)

## Capture the check-ups on the iPhone

Only use the navigation below if you already have access and have preserved the underlying data. If you just have screenshots, skip to [saving the originals](#keep-the-originals-and-the-displayed-values-together).

1. Select the family profile in Colgate Connect. Open its latest brushing on Home or choose an earlier session from the frequency chart.
2. Take a screenshot that includes the date, time, duration and any visible coverage. On an iPhone with Face ID, press the side and volume-up buttons together. On a Touch ID iPhone, use the Home button and the side or top button.
3. Rotate the mouth display and capture additional views if parts of the map are hidden. Keep these views together for the same session. A saved check-up can show a whole-mouth percentage, but the map may contain details the number alone cannot preserve. [Colgate's check-up instructions](https://shop.colgate.com/pages/colgate-connect) · [Apple's screenshot instructions](https://support.apple.com/en-us/102616)

You can find the images under **Screenshots** in Photos. To import them to Windows without a cloud upload, connect the unlocked iPhone by USB, allow the Trust prompt, and import the selected screenshots with Microsoft Photos. Apple Devices on Windows supplies device support. If iCloud Photos has only optimized copies on the iPhone, download the originals before using the USB import. Apple also documents exporting unmodified originals from Photos to connected external storage. [Apple's USB transfer guide](https://support.apple.com/en-us/120267) · [Export unmodified originals](https://support.apple.com/en-us/guide/iphone/iph480caa1f3/ios)

If the Colgate Home Screen widget already shows the latest brushing, you can also capture that screen. The signed 2.20.0 widget includes a latest-brushing label and references a surface-progress ring. Its ability to display previous sessions or retain the result after retirement is unverified. [iPhone release inventory](ios-release-history.md)

## Keep the originals and the displayed values together

In the Windows bundle, open **History.cmd** and choose **Record check-up**. Choose **Create new** for the first session and **Open existing** to add to a saved archive. Select one or more screenshots of the same session. The form previews the first selected PNG. A checkout can open the same window with `python -m hum_local.history_viewer`.

Enter the person and only the values you can confirm from the screen. Leave uncertain fields blank. Use `2026-12-03` for a visible date or `2026-12-03 07:58` for a visible local time. Enter the duration as seconds or `m:ss`. Enter the coverage percentage when the app displays one. Hum Local keeps the images byte-for-byte, including views with only a color map. It records the transcribed values as displayed values and makes no estimate from the image colors.

Use **Open source → Check-up archive** to return to an archive. Select a session to see its saved values, then use **Save original screenshot** to retrieve the file. For a session with several views, **Save original screenshots (.zip)** exports them together. Keep the SQLite archive in a private folder since it holds both the family entries and the originals.

## Include check-ups in a family report

From a [current checkout](../README.md#python-quick-start), export the check-ups alone or combine them with local captures and an iPhone export. Choose new filenames in an existing private folder. For Windows preview 2, follow the [packaged export steps](windows-quickstart.md#capture-and-export-from-powershell).

```sh
python -m hum_local.timeline --checkups private/colgate-checkups.sqlite3 --output private/checkups.csv
python -m hum_local.timeline captures --roster private/family-roster.json \
  --checkups private/colgate-checkups.sqlite3 --ios-realm private/iphone-brushings.jsonl \
  --output private/family-history.csv
```

The CSV keeps the display duration, coverage, session date, person and image count in `checkup_*` columns. Dates and times without a known offset stay as entered. The combined timeline lists these after rows with known timestamps. Each check-up stays separate from brush captures, Apple Health intervals and app database rows. The CSV references the archive and row number. Keep the SQLite file to retain the images. [Family timeline](../README.md#keep-a-family-timeline)
