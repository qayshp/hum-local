# Compare a saved Bluetooth capture with the Hum protocol

Hum Local can turn a saved phone Bluetooth trace into a timeline of known device-parameter operations, motor events, raw motion packet counts, and stored-file transfers. It reads the capture offline through TShark, the command-line tool that comes with Wireshark. [Wireshark download](https://www.wireshark.org/download.html) · [Supported capture formats](https://www.wireshark.org/docs/wsug_html_chunked/ChIOOpenSection.html#ChIOInputFormatsSection)

Prefer an existing capture. Reopening Colgate Connect to create a new trace can put local data at risk [after retirement](retirement.md), and the stock sync path [requests erasure of transferred recordings](android-ble.md#file-transfer-for-he1-and-hb1). Use the [synthetic check](#reproduce-the-synthetic-check) to test the reader without a phone or brush.

For an iPhone, Apple documents using its Bluetooth logging profile and PacketLogger's **New iOS Trace** while the phone is connected to the Mac. PacketLogger is part of Additional Tools for Xcode. The tools download and logging profile require Apple Account sign-in. Use the saved `.pklg` file for offline analysis. On Android, the Bluetooth HCI snoop option records the corresponding capture. Use the `btsnoop` file from the phone's diagnostics. Capture only the relevant test and keep the raw trace and diagnostics private. [Apple PacketLogger walkthrough](https://developer.apple.com/videos/play/wwdc2019/901/) · [Apple logging profiles](https://developer.apple.com/feedback-assistant/profiles-and-logs/) · [Android Bluetooth debugging](https://source.android.com/docs/core/connect/bluetooth/verifying_debugging)

```sh
python -m hum_local.att_trace private/test-brushing.pklg
python -m hum_local.att_trace private/btsnoop_hci.log --tshark /path/to/tshark
```

## Read the report

- `frame` is the original capture frame number and `elapsed_s` is relative to the capture's first packet. `connection_handle` identifies a local HCI link and `connection_frame`, when available, separates connections that reused the same handle.
- `motor` shows the session-active and motor-on flags separately. `stream_control` shows captured writes. `sensor_counts` gives the number of raw notifications and how many match the 20-byte motion packet layout. The default report shows counts. Use `--live-evidence` to preserve the original readings in a private report.
- `file_command` names the request that appeared in the trace. A `file_reply` paired with a preceding request carries its `request_frame`. An ATT Write Response supplies no Hum status byte. A `pending_count` comes from a successful paired file-count status. A complete `file_transfer` reports CRC-checked length and a SHA-256 digest. Compare that digest with any saved `.brush` file. Truncation, CRC failure, and incomplete transfers are reported separately.
- The reader identifies clock-setting writes, clock echoes, and calibration requests by characteristic and known payload layout. The default report omits the clock value, calibration coefficients, Bluetooth addresses and raw packet payloads. A decoded operation records what the trace shows on the wire. Its effect on the handle requires separate evidence.

## Save live motor and motion evidence from an existing capture

```sh
python -m hum_local.att_trace private/test-brushing.pklg --live-evidence > private/live-evidence.json
```

The report includes the source file's SHA-256, original motor notification and stream-control bytes, every mapped raw motion notification, and captured scale and magnetometer calibration replies that match the known packet layouts. Each of those records carries its ATT value handle, characteristic UUID and opcode along with the frame, connection and capture-relative time. The report records the HCI direction when the trace supplies it. A motion packet with the expected layout includes its original 16-bit `tick`. A shorter or longer packet keeps its bytes with a null tick. This option works alongside `--export-to` to preserve both the live packets and any complete stored brushing in one pass.

Keep the report private. A new capture that starts before the brush connects gives the clearest connection boundaries. Use the connection frame as well as the HCI handle when comparing events. The end of a capture can cut off an active session. Confirm a stop from the motor status before interpreting it as a complete brushing. The live evidence has capture-relative timestamps and sensor counts. Calibration and surface labels require their own evidence. [Packet layouts and calibration](clock-calibration.md) · [Live coaching inputs](live-zones.md)

## Recover complete brushings from an existing capture

Use `--export-to` to keep the bytes of any complete file transfer with a valid CRC. This works offline on the saved capture, including a capture where the official app later requested that the brush erase the file. Record only a disposable trial until capture completeness on that phone is verified. A count result or erase status supplies no copy of a brushing when the file packets are missing.

```sh
python -m hum_local.att_trace private/test-brushing.pklg --export-to private/recovered
python -m hum_local.timeline private/recovered
```

The archive groups files by capture fingerprint and Bluetooth link. A retry of the same capture reuses byte-identical files within each link, and the report lists their relative paths. Recognized layouts are saved as `.brush` files and CRC-valid files with unknown layouts are saved as `.bin` for later inspection. The family timeline and **Open source → Brush captures folder** in the desktop viewer read the `.brush` files directly. Link folders can be mapped to people in a private roster after their identities are verified. These records preserve the brush data captured on the wire. Exact coverage scores can still depend on the app's processing. [Family timeline and roster](../README.md#keep-a-family-timeline) · [Stored brushing file layouts](stored-files.md)

### Compare the saved files with observed erase requests

`erase_evidence` lists every mapped erase request. It attributes a file only when the same identified HCI connection shows a Classic select followed by a stream and an erase, with successful select and stream statuses. Start a new capture before connecting the brush so the trace can show the connection's start. `crc_verified` means the complete file bytes appeared before the erase request. The entry includes the digest and, when `--export-to` is used, the verified output path. `missing_selection`, `unpaired_status`, `missing_transfer`, `incomplete` and `bad_crc` describe evidence gaps. The full events retain independently recoverable files even when it is unclear which one corresponds to the erase request.

The reported erase reply and status are separate from the evidence that file bytes were captured. A zero reply confirms acknowledgment in the trace. A paired count can show how many files the brush reported before and after. Whether the queue actually changed on a physical handle requires a separate before-and-after check.

## Work with cached GATT handles

TShark may see only numerical ATT handles when a capture begins after discovery. The reader also checks 128-bit characteristic-declaration responses where the generated and on-wire UUID pairs agree. `unmapped_value_packets` includes unknown handles and other traffic. An empty event list with unmapped values leaves the captured behavior inconclusive. Obtain the value handles for the same model and firmware from verified discovery and use a manual mapping scoped to one connection. The example uses synthetic handles. [Wireshark ATT field reference](https://www.wireshark.org/docs/dfref/b/btatt.html) · [Hum characteristics and command catalogue](device-communication.md)

```sh
python -m hum_local.att_trace private/test-brushing.pklg --connection 0x0040 \
  --from-frame 20 --to-frame 1200 --map 0x0022=06/01 --map 0x0025=06/02
```

The analyzer handles single-value ATT Write Requests, Write Commands, Notifications, and Indications. It skips standard descriptor writes, such as notification subscriptions, even when TShark labels them with a parent characteristic. It keeps file transfers separate by HCI connection and counts ambiguous rows. When TShark has no connection frame, use frame bounds to limit the report to one connection before interpreting order or manually mapping value handles. Generic `btatt.value` can be blank when another dissector handles a standard attribute. [Two-pass analysis and fields](https://www.wireshark.org/docs/man-pages/tshark.html)

## Reproduce the synthetic check

```sh
python tests/fixtures/make_att_capture.py private/synthetic-att
python -m hum_local.att_trace private/synthetic-att/synthetic-hum.btsnoop --export-to private/synthetic-history
python -m hum_local.att_trace private/synthetic-att/synthetic-hum.pklg --export-to private/synthetic-history
python -m hum_local.timeline private/synthetic-history
```

The two synthetic captures each exercise characteristic discovery, starts and stops of the motor, raw samples, and two Classic files transferred in fragments. Their scripted sync requests erasure for each file, with count replies of two and zero. TShark 4.6.10 processed both containers on the MacBook. Each report linked the completed file at frame 61 to the request and reply at 62 and 64, and the completed file at frame 72 to the request and reply at 73 and 75. Each exported file matched the reported SHA-256. A physical trace of a family brush and phone remains a separate test.

With `--live-evidence`, the TShark runs returned the same four motor notification values and the same two original 20-byte motion values in both container formats. The motion ticks were 10 and 11. Each report bound those packet records to its own source fingerprint and original connection frame.
