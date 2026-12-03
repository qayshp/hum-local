# Compare a saved Bluetooth capture with the Hum protocol

Hum Local can turn a saved phone Bluetooth trace into a timeline of known device-parameter operations, motor events, raw motion packet counts, and stored-file transfers. It reads the capture offline through TShark, the command-line tool that comes with Wireshark. [Wireshark download](https://www.wireshark.org/download.html) · [Supported capture formats](https://www.wireshark.org/docs/wsug_html_chunked/ChIOOpenSection.html#ChIOInputFormatsSection)

For an iPhone, Apple documents using its Bluetooth logging profile and PacketLogger's **New iOS Trace** while the phone is connected to the Mac. PacketLogger is part of Additional Tools for Xcode. The tools download and logging profile require Apple Account sign-in. Use the saved `.pklg` file for offline analysis. On Android, the Bluetooth HCI snoop option records the corresponding capture. Use the `btsnoop` file from the phone's diagnostics. Capture only the relevant test and keep the raw trace and diagnostics private. [Apple PacketLogger walkthrough](https://developer.apple.com/videos/play/wwdc2019/901/) · [Apple logging profiles](https://developer.apple.com/feedback-assistant/profiles-and-logs/) · [Android Bluetooth debugging](https://source.android.com/docs/core/connect/bluetooth/verifying_debugging)

```sh
python -m hum_local.att_trace private/test-brushing.pklg
python -m hum_local.att_trace private/btsnoop_hci.log --tshark /path/to/tshark
```

## Read the report

- `frame` is the original capture frame number and `elapsed_s` is relative to the capture's first packet. `connection_handle` identifies a local HCI link and `connection_frame`, when available, separates connections that reused the same handle.
- `motor` shows the session-active and motor-on flags separately. `stream_control` shows captured writes. `sensor_counts` gives the number of raw notifications and how many match the 20-byte motion packet layout. Individual motion readings stay in the capture.
- `file_command` names the request that appeared in the trace. A `file_reply` paired with a preceding request carries its `request_frame`. An ATT Write Response supplies no Hum status byte. A `pending_count` comes from a successful paired file-count status. A complete `file_transfer` reports CRC-checked length and a SHA-256 digest. Compare that digest with any saved `.brush` file. Truncation, CRC failure, and incomplete transfers are reported separately.
- The reader identifies clock-setting writes, clock echoes, and calibration requests by characteristic and known payload layout. It omits the clock value, calibration coefficients, Bluetooth addresses, and raw packet payloads from the report. A decoded operation records what the trace shows on the wire. Its effect on the handle requires separate evidence.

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
python -m hum_local.att_trace private/synthetic-att/synthetic-hum.btsnoop
python -m hum_local.att_trace private/synthetic-att/synthetic-hum.pklg
```

The generated captures exercise characteristic discovery, starts and stops of the motor, raw samples, and a two-chunk Classic file. TShark 4.6.10 processed both containers on the MacBook. A physical trace of a family brush and phone remains a separate test.
