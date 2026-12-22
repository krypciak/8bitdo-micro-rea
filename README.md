> [!CAUTION]
>
> # 🚨 EXTREMELY VIBECODED 🚨

# 8BitDo Micro BLE button-stream firmware notes and patch tools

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
