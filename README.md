> [!CAUTION]
>
> # 🚨 EXTREMELY VIBECODED 🚨

# 8BitDo Micro BLE button-stream firmware notes and patch tools

## Why this exists

I wanted my 8BitDo Micro bluetooth gamepad to work with my reTerminal Sticky eink device,  
but the gamepad only worked as a HID keyboard/gamepad over Bluetooth Classic,  
meanwhile the ESP32-S3 that the reTerminal Sticky runs on only supports Bluetooth Low Energy (BLE).  
So an LLM reverse-enginiered the firmware and solved this problem.  

> [!CAUTION]
> END OF HUMAN WRITTEN README

The 8BitDo Micro normally works as a HID keyboard/gamepad over Bluetooth Classic.
BLE-only hosts — such as the ESP32-S3 e-ink reader used here (and
BLE-only Linux/embedded setups) — cannot consume those Classic HID modes. The
stock firmware also does not expose BLE HID (HOGP `0x1812`); its BLE side is a
vendor service (`FF10`/`FF13`) handled by the radio coprocessor, so the host
MCU cannot simply add a HOGP keyboard profile.

This project reverse-engineers the Micro host firmware and its vendor BLE
button-stream channel so a companion BLE host can use the controller as an
input device. The approach builds on the **Glassly** project
([`tetramo-labs/glassly-8bitdo-micro`](https://github.com/tetramo-labs/glassly-8bitdo-micro)),
which demonstrated a custom Micro BLE button-stream firmware over `FF13`; this
work uses that image as the base and extends it with the stock LED/power study,
solid status LED, disconnect auto power-off, and host integration notes. The
custom firmware exposes raw button masks over `FF13`, keeps the status LED
solid while streaming (matching a Classic connection), and powers the
controller off when the host disconnects.

Reverse-engineering notes and build scripts for adapting the 8BitDo Micro's
vendor BLE GATT channel (`FF10`/`FF13`) into a custom button stream, with a
solid status LED and Classic-style power-off on BLE disconnect.

Start with **[`FINAL_REPORT.md`](FINAL_REPORT.md)** — it is the complete
technical handoff covering:

- final image hashes, flashing, and rebuild commands;
- the verified `FF13` BLE protocol (`A1`/`A0`, 8-byte notifications, raw button
  masks);
- Glassly hook/state layout and memory placement;
- LED architecture and the final status-LED wrapper;
- power-state variables, disconnect auto power-off, and timer details;
- ESP32-S3 e-ink host notes and known limits.

Other files:

- [`HANDOFF_REPORT.md`](HANDOFF_REPORT.md) — chronological investigation log
  (historical sections; §18 points to the final report).
- [`docs/BLE_BUTTON_PROTOCOL.md`](docs/BLE_BUTTON_PROTOCOL.md) — protocol quick
  reference.
- [`NOTICE.md`](NOTICE.md) — legal/provenance notes; proprietary firmware,
  vendor updater packages, backups, and sibling dumps are intentionally
  excluded by `.gitignore`.
- [`firmware/README.md`](firmware/README.md) — expected local firmware files
  and hashes (binaries are not distributed here).
- `tools/` — patch/build scripts and analysis helpers.
- `ref/8bitdo-ultimate-re/` — MIT-licensed helper/reference code with its own
  `LICENSE`.

Final image (artifacts are local build outputs, not committed):
`firmware/micro-glassly-led-status-autoff-enc-body.bin` +
`firmware/micro-glassly-led-status-autoff-plain.bin`.

Original material in this repository is MIT-licensed; see `LICENSE` and
`NOTICE.md`.
