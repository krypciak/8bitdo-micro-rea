# 8BitDo Micro — verified BLE button-stream protocol

This documents the **custom/vendor BLE protocol** used by the experimental
`micro-glassly-buttons-probe` firmware, verified on real hardware on 2026-12-21.
It is **not** HID-over-GATT (HOGP): the radio exposes service `0xFF10`, not `0x1812`.
A host must run a small GATT client to consume the stream.

## Firmware / image

- Base: stock Micro v1.05 (`micro-1.05.dat`, SHA-256 `74f0a127…`).
- Built image: `firmware/micro-glassly-buttons-probe.dat`
  (SHA-256 `72713359970e57dfd5697c807a7a5ba97ef521ed19fd87a3615332aefc5d3091`).
- Flashed with `ref/8bitdo-ultimate-re/boot/boot_linux flashe <enc-body> <plain>`
  using `firmware/micro-glassly-buttons-probe-enc-body.bin` and
  `firmware/micro-glassly-buttons-probe-plain.bin`; readback verified 77,824 B.
- Source project / idea: [`tetramo-labs/glassly-8bitdo-micro`](https://github.com/tetramo-labs/glassly-8bitdo-micro)
  (the base `micro-glassly-buttons-probe` image comes from this project; the
  Glassly source was cloned under `/tmp/opencode/related/glassly-8bitdo-micro`
  on the analysis host and is not included in this repository).
- **Final hardened image (2026-12-22):**
  `firmware/micro-glassly-led-status-autoff*` adds the solid status LED and
  auto-power-off on BLE disconnect while preserving the stock stream/power
  logic. See `FINAL_REPORT.md` for full details and hashes.
  Flash with `firmware/micro-glassly-led-status-autoff-enc-body.bin` and
  `firmware/micro-glassly-led-status-autoff-plain.bin`.

## BLE identity

- Advertisement name: `80EL` (unchanged by this image).
- Appearance: `0x03C1` (keyboard), icon `input-keyboard`.
- Address type: public. Example device used here: `E4:17:D8:1D:2F:38`.
- GATT services:
  - `00001801` (Generic Attribute)
  - `00001800` (Generic Access)
  - `0000ff10-0000-1000-8000-00805f9b34fb` — 8BitDo vendor service
    - characteristic `0000ff13-…` (props `0x18` = WRITE + NOTIFY)
    - value handle observed: `0x000e`, CCCD `0x000f`

## Host procedure

1. Connect to the device over BLE (Linux: `bluetoothctl` or `btgatt-client -t public`).
2. Discover services / characteristics.
3. Subscribe to `FF13` notifications (write CCCD `0x2902`, or `register-notify 0x000e` in `btgatt-client`).
4. Write single byte **`0xA1`** to `FF13` value handle to start/reset the stream.
   Acknowledge/response is expected; a baseline notification follows.
5. Receive 8-byte notifications.
6. Write **`0xA0`** to stop; wait for its response, then unsubscribe.
7. Connect/disconnect resets the session. While enabled, the firmware clears
   idle and cancels the stock watchdog; stop/disconnect restores stock policy.

A tested Linux helper is `tools/ff13_driver.py`:

```bash
sudo -v
python3 tools/ff13_driver.py --mac E4:17:D8:1D:2F:38 --write 0xa1 --hold 30
python3 tools/ff13_driver.py --mac E4:17:D8:1D:2F:38 --write 0xa0 --hold 5
```

## Packet format (8 bytes)

| Byte(s) | Meaning |
|---|---|
| 0 | `0x47` packet tag |
| 1 | `0x05` protocol version |
| 2 | sequence number, modulo 256, incremented per successful packet |
| 3 | flags: bit0 = overflow, bit1 = initial baseline |
| 4..7 | raw 32-bit button mask, little-endian |

Allowed raw mask bits: `0x8003fff9`. Bit 31 (`0x80000000`) is retained but
unassigned. Press/release is derived from consecutive mask transitions;
baseline, overflow and sequence gaps replace held state without synthesizing
edges.

Raw packet example from the verified capture:

```
47 05 00 02 00 20 00 00   baseline
47 05 06 00 00 20 00 00   A pressed (mask 0x2000)
47 05 07 00 00 00 00 00   A released
47 05 15 00 00 c0 00 00   L+R held (0x4000 | 0x8000)
```

Full capture: `docs/evidence/ff13-a1-user-20261221.log`.

## Button mask mapping (hardware verified)

| Button | Raw mask |
|---|---|
| A | `0x00002000` |
| B | `0x00001000` |
| X | `0x00000010` |
| Y | `0x00000020` |
| Up | `0x00000200` |
| Down | `0x00000100` |
| Left | `0x00000080` |
| Right | `0x00000040` |
| L | `0x00000400` |
| R | `0x00000800` |
| L2 | `0x00004000` |
| R2 | `0x00008000` |
| Minus | `0x00000008` |
| Plus | `0x00000001` |
| Star | `0x00010000` |
| Home | `0x00020000` |
| (unassigned) | `0x80000000` |

## What this enables

A BLE-only host can use the Micro as a keyboard **with a companion daemon**:
subscribe to `FF13`, start with `A1`, parse the mask, map buttons to key codes,
and inject via `uinput`. It is not a standard HID device that works without
host software; that would require a radio-side HOGP GATT service, which this
hardware does not have.
