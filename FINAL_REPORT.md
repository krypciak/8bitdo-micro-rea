# 8BitDo Micro custom BLE button-stream — final technical report

Status: final firmware built, flashed, and verified on the e-ink host on 2026-12-22.
The final image is `firmware/micro-glassly-led-status-autoff*`.

This report is the practical handoff for anyone continuing work on the 8BitDo
Micro custom BLE stream, LED control, or stock-firmware behavior. It focuses on
what is verified or directly established from the firmware and hardware tests.
Earlier failed LED experiments are omitted; see `HANDOFF_REPORT.md` for history.

---

## 1. Why this work was done

The 8BitDo Micro exposes its normal keyboard/gamepad HID modes over Bluetooth
Classic, which BLE-only hosts (including the ESP32-S3 e-ink reader used for
testing) cannot consume. Stock Bluetooth LE only exposes a vendor service
(`FF10`/`FF13`) through the radio coprocessor; it has no BLE HID/HOGP `0x1812`
service and the host MCU cannot add one by itself.

The goal of this reverse-engineering work was therefore to make the Micro usable
as a BLE input device on such hosts: understand the stock firmware and vendor
`FF13` channel, build a custom image that streams raw button masks over BLE to a
companion host driver, keep the LED solid while streaming (as on a Classic
connection), and preserve Classic-like power-off when the host disconnects.

The starting point and core idea came from the **Glassly** project,
[`tetramo-labs/glassly-8bitdo-micro`](https://github.com/tetramo-labs/glassly-8bitdo-micro),
whose `micro-glassly-buttons-probe` firmware already implemented the custom
`FF13` button stream. Its prebuilt image is the base for the LED and power-off
changes described here; this repository documents the protocol, analyzes the
stock firmware, and adds the final status-LED/disconnect-power-off wrapper.

## 2. Final result

What works on the final image:

- 8BitDo Micro advertises as `80EL` over BLE.
- Custom GATT service `FF10` / characteristic `FF13` streams raw button masks
  as 8-byte notifications after the host subscribes and writes `A1`.
- Input works continuously on the ESP32-S3 e-ink host (no disconnect/timeout).
- While streaming and connected, the visible status LED stays **solid** using
  the stock connected/solid pattern (channel 2 on, same as an HID connection).
- When the host turns Bluetooth off and the BLE link drops, the controller
  **powers off** instead of blinking/re-advertising, matching the regular
  Classic Bluetooth gamepad behavior.
- When the stream is stopped/not active, existing stock LED/blink behavior is
  preserved.

Final artifacts (use only these for the current firmware):

| File | SHA-256 |
|---|---|
| `firmware/micro-glassly-led-status-autoff.dat` | `2ad4df9d2f2d9882f7cca6448fe9caf76ffd069a589337d2c9b2f106d8d0af8f` |
| `firmware/micro-glassly-led-status-autoff-enc-body.bin` | `e4016c095430e3145da15379af14ce52c8ed61ae71feb38e85716e9267ea2a74` |
| `firmware/micro-glassly-led-status-autoff-plain.bin` | `31b99b7279bb6559243ed9c5c53f5eb77ba6440ecb4686f235c0112be2bb52e3` |

Build source for the final image:

- `tools/led_status_autoff.s` — Cortex-M0/Thumb-1 wrapper source.
- `tools/build_led_status_autoff.py` — patches all `BL FUN_01023c94` sites,
  assembles the wrapper, places it at `0x0102afb0`, and builds `.dat` + bins.

Rebuild from the repo root:

```bash
python3 tools/build_led_status_autoff.py
```

The build is deterministic with the pinned base image and produces the same
hashes above.

Other useful hashes:

| Image | SHA-256 (plain / enc-body) |
|---|---|
| Stock Micro v1.05 `.dat` | `74f0a12709758cc13a358e44adaa1d6193a3532aac2685db07e913c8e3609ce6` |
| Base Glassly button-stream plain (`micro-glassly-buttons-probe-plain.bin`) | `9e54738d54ae4dcb57a65f8306edefb660604c41c065f83948599a8132c2cf5e` |
| Base Glassly button-stream enc-body | `08a4b367d25e2453b3c403014e7c4b1bc4afb00bfd75c2ecfea724db60dd9b25` |
| Status-solid, without auto-off (superseded) plain | `dd82634d7fefd34d96dec9f6a2ef016ea7ae8f39e04ac48a9061d36b6a19e21a` |
| Status-solid, without auto-off (superseded) enc-body | `e1562223c9d9905c4f34b9ebea617a2a9aeb7c81ca44ebd72279c231b439de4b` |

Old `*-BROKEN*`, `led-stream-solid*`, `led-trio-solid*`, and stock `led-solid*`
artifacts are historical and should not be flashed. The final image is
`micro-glassly-led-status-autoff`.

---

## 3. Flashing

Device bootloader mode enumerates as `2dc8:3208` (`8BitDo Boot`). The boot-mode
button combo is: power off with HOME (unplug USB first), then hold
**L + R + START** while powering on and connect USB.

Flash from the repo root:

```bash
./ref/8bitdo-ultimate-re/boot/boot_linux flashe \
  firmware/micro-glassly-led-status-autoff-enc-body.bin \
  firmware/micro-glassly-led-status-autoff-plain.bin
```

- `.dat` container: 28-byte header + 77,824-byte encrypted body.
- Decrypted payload is 77,824 bytes (`0x13000`) loaded at `0x01018000`.
- The 4,096-byte metadata region is not changed by `flashe`.
- Readback verification after flashing is part of the `boot_linux flashe` flow.
- Do not try to fix `tools/jump_to_boot.py`; use the button combo to enter boot
  mode if needed.

---

## 4. Device and firmware platform

- Host MCU: YiChip YCM1310-class ARM **Cortex-M0 / ARMv6-M / Thumb-1 only**.
  No `b.w` or other Thumb-2 instructions may be emitted; new code must be built
  with `-mcpu=cortex-m0 -mthumb`.
- The application is bare-metal, event-driven:
  - startup/entry chain reaches `FUN_010261b0` (app main);
  - main loop processes app events via `FUN_0101986c`;
  - radio IPC/event queue and timer callbacks are serviced from the same
    firmware event/timer infrastructure.
- Runtime RAM starts at `0x00020000`; stack top is `0x0002ff00`.
- Flash image runs at `0x01018000..0x0102afff`; file offset = VA - `0x01018000`.
- Radio coprocessor handles BLE link/ATT/GATT and communicates with the host
  MCU via vendor events. Stock host firmware has **no HID/GATT/HOGP server**;
  the BLE peripheral has vendor service `FF10` only (no `0x1812`).

Key radio command/event facts established earlier:

- Host→radio frames and radio→host events use the shared ring at `0x000c0000`;
  command/event dispatcher details are in `HANDOFF_REPORT.md` §14.
- BLE link up is reported by app event `0x02`; the stock handler sets
  `*0x020682 = 2` then calls the connection helper (Glassly hooks this).
- Link down event `0x05` sets `*0x020682 = 3` and calls `FUN_0101cca4(3)`.
- HID/application connection state is `*0x02017a`: `2` connected, `3`
  disconnected, set by stock events `0xb0`/`0xb7` and `0xb6`/`0x03`.
- BLE link state `*0x020682`: `2` connected, `3` disconnected.

---

## 5. Verified BLE button-stream protocol (FF10 / FF13)

### GATT layout

Advertised name: `80EL` (shared across models; verify by connection).
Appearance: `0x03C1` (keyboard), public address.

| Item | UUID / handle |
|---|---|
| Service | `0000ff10-0000-1000-8000-00805f9b34fb`, handles `0x000c..0x000f` |
| Characteristic | `0000ff13-0000-1000-8000-00805f9b34fb`, properties `0x18` (WRITE + NOTIFY) |
| Characteristic value handle | `0x000e` |
| CCCD | `0x2902`, handle `0x000f` |

No HID service `0x1812` is exposed; standard HID hosts cannot use it without a
companion BLE GATT client/daemon.

### Host procedure

1. Connect over BLE.
2. Discover services and characteristics.
3. Write CCCD `0x0001` (notify enabled) to descriptor handle `0x000f`.
4. Write single-byte `0xA1` to characteristic value handle `0x000e`
   (use a write-with-response; wait for completion).
5. Receive 8-byte notifications.
6. Optional stop: write `0xA0` to handle `0x000e`, await response, then
   unsubscribe/disconnect.
7. Reconnect resets the stream session; subscribe + write `A1` again.

Each notification is 8 bytes:

| Byte(s) | Meaning |
|---|---|
| 0 | `0x47` packet tag |
| 1 | `0x05` protocol version |
| 2 | sequence number modulo 256 |
| 3 | flags: bit0 = queue overflow, bit1 = initial baseline |
| 4..7 | raw 32-bit button mask, little-endian |

Allowed raw mask bits: `0x8003fff9`. Bit 31 is an extra raw input retained by
the firmware (physical role not identified). A baseline packet is sent after
`A1`; overflow/sequence gaps replace held state without synthesizing edges.
Press/release events are derived from consecutive mask changes; firmware
requires two identical consecutive GPIO samples for a stable state.

Raw button mapping (hardware verified):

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
| Unassigned raw bit 31 | `0x80000000` |

GPIO input mapping (bank, pin, raw-mask bit; active-low, unpressed = high):

| Bank | Pin | Mask bit | Button |
|---|---|---|---|
| 0 | 0 | 5 | Y (`0x20`) |
| 0 | 1 | 4 | X (`0x10`) |
| 0 | 6 | 16 | Star (`0x10000`) |
| 0 | 9 | 11 | R (`0x800`) |
| 0 | 10 | 15 | R2 (`0x8000`) |
| 0 | 14 | 12 | B (`0x1000`) |
| 1 | 0 | 13 | A (`0x2000`) |
| 1 | 2 | 31 | unassigned |
| 1 | 5 | 0 | Plus (`0x1`) |
| 1 | 10 | 8 | Down (`0x100`) |
| 1 | 11 | 17 | Home (`0x20000`) |
| 1 | 12 | 6 | Right (`0x40`) |
| 1 | 13 | 7 | Left (`0x80`) |
| 2 | 0 | 9 | Up (`0x200`) |
| 2 | 1 | 10 | L (`0x400`) |
| 2 | 4 | 14 | L2 (`0x4000`) |
| 2 | 10 | 3 | Minus (`0x8`) |

Input levels are read from `0x000f873c` (three 16-bit banks, active-low);
`FUN_010200c4()` converts them to the raw mask. Output/GPIO shadow bytes are at
`0x000f8700 + port*0x10 + pin`.

---

## 6. Glassly firmware structure relevant to mods

Base image: `firmware/micro-glassly-buttons-probe-plain.bin` = stock v1.05 plus
the Glassly hooks/payload. The payload occupies flash tail
`0x0102ae50..0x0102afaf`; `0x0102afb0..0x0102afff` (80 bytes) remains free in
the base image and is used by the final LED/auto-off wrapper (72 bytes used,
starting `0x0102afb0`).

Glassly hook sites and state:

- Stream state: `0x000225dc` (88 bytes used inside reserved block
  `[0x225dc,0x22834)`).
- State offsets:
  - `+0..3` candidate raw mask
  - `+4..7` stable raw mask
  - `+8` queue head, `+9` queue count, `+10` sequence, `+11` flags
  - `+12` enabled (`A1` = 1, `A0` = 0)
  - `+13` pending, `+14` initialized, `+15` padding
  - `+16..79` 16 queued 32-bit masks
  - `+80..87` in-flight record
- `FUN_01023c88` (`0x01023c88`) clears idle tick counter `*0x00020190`; used by
  Glassly poll and stock inflated paths. Not the visible LED control.
- `FUN_010244b0` (`0x010244b0`) cancels stock timer `0x00021edc`.
- Glassly hook `.Lpoll` at `0x0101c2a4` (inside stock timer callback
  `FUN_0101c290`, timer struct `0x000219e4`) samples GPIO and emits FF13 packets
  when `*0x00020682 == 2` and `state+12 != 0`; it also calls stock input task
  `FUN_0101ce94`.
- `.Lconnect` at `0x01019b06` resets state and calls stock connection helper.
- `.Lcontrol` at `0x01019930` handles FF13 writes; `A1` starts/enables,
  `A0` stops/clears state.
- `.Lreset` clears state bytes 0..15 (note: it clears offsets 12..15 too).
- `.Lpoll` on BLE link down (`*0x20682 != 2`) resets state via `.Lreset` and
  returns, which is why an auto-off latch must live outside state bytes 0..15
  (see below).
- Reserved pool block `[0x225dc,0x22834)`: glassly instructions removed the
  600-byte free-pool block from stock pool allocator so the whole block is
  private to this firmware; Glassly uses first 88 bytes. `0x00022640` (offset
  100 in the block) is used by the final patch as a one-byte "stream was
  active" latch. It is zeroed by startup BSS initialization and survives
  `.Lreset`.

Flash/decryption/build helpers:

- Stock image `micro-1.05.yichip.bin` is the decrypted payload.
- `ref/8bitdo-ultimate-re/8cryptdo.py encrypt ...` encrypts a plaintext image
  back into `.dat`; `firmware_image`/`startup.py` decode/verify scatter startup
  data.
- Startup reconstructs initialized RAM `0x20000..0x20793` and BSS
  `0x20794..0x22bdf`.
- Payload-tail code execution from `0x0102ae50`/`0x0102afb0` is hardware
  verified (Glassly hooks and final wrapper both execute there).

---

## 7. LED and status-indicator internals

### Output primitives and polarity

- `FUN_0101c0f8(port, mask)` — sets output byte bit0 to **0**:
  `(val | 0x3f) & 0xfe`. Hardware tests establish this is **LED OFF**.
- `FUN_0101c1c4(port, mask)` — sets output byte bit0 to **1**:
  `val | 0x3f`. This is **LED ON**.
- `FUN_01023c94(port_mask, pattern_mask)` controls the tri-color status LED:
  - port bit 0 → `(port=1, mask=0x8000)` = port 1 pin 15
  - port bit 1 → `(port=1, mask=0x4000)` = port 1 pin 14
  - port bit 2 → `(port=2, mask=0x0008)` = port 2 pin 3
  - pattern bit 0 → OFF via `FUN_0101c0f8`
  - pattern bit 1 → ON via `FUN_0101c1c4`
  - therefore `(7, 0)` = all off; `(7, 7)` = all on; `(7, 4)` = channel 2
    steady on. `FUN_01023c94(4,4)` is the exact stock call the LED animation
    engine emits while an HID connection is active (`*0x2017a == 2`).
- `(2, 4)` = port 2 pin 2 is a separate output managed directly through
  `FUN_0101c0f8/c1c4(2,4)`; it is used by stock `FUN_0101db70` in the
  not-HID-connected branch. It is **not** the visible stream status LED.
- `(2, 0x100)` = port 2 pin 8 is the battery/charging LED updated by
  `FUN_010231c0` from timer `0x21a5c` (`FUN_01021634`).

### Why the visible LED blinked, and what the final patch does

The visible status LED during the custom stream is driven by the stock LED
animation engine:

- Startup `FUN_0102452c` → `FUN_01025b02` → `FUN_01025368(10)` arms timer
  struct `0x00022034` with callback `FUN_010254e8` (`0x010254e9`), delay
  `9` ticks = 90 ms, and callback hook pointer `*0x000206b8 = 0x01025105`.
- Each tick `FUN_010254e8` calls `FUN_01025104`, which chooses LED patterns and
  emits `FUN_01023c94(port_mask, pattern_mask)` calls. It updates based on
  connection/power/charging state (`*0x2017a`, `*0x20179`, `FUN_0101f654`,
  etc.).
- On an HID connection (`*0x2017a == 2`) the engine repeatedly emits
  `FUN_01023c94(4, 4)` — channel 2 steady on.

Final patch `micro-glassly-led-status-autoff`:

- Redirects all **32** `BL FUN_01023c94` sites (no unconditional branches or
  data pointers to it exist) to a 72-byte Thumb-1 wrapper at `0x0102afb0`.
- Wrapper logic:
  1. Read BLE link state `*0x00020682`.
  2. If link == 2 and stream enabled (`*0x000225dc + 12 != 0`):
     - write latch byte `1` to `0x00022640`;
     - force `r0=7`, `r1=4` (channel 2 steady on);
     - call original `FUN_01023c94`.
  3. If link != 2 and latch byte `0x00022640 == 1`:
     - clear latch;
     - call stock power-off `FUN_01023c68` (`0x01023c68`);
     - return/stop.
  4. Otherwise call original `FUN_01023c94` with unchanged arguments.
- The wrapper saves `lr` on the stack (`push {r4, lr}` / `pop {r4, pc}`) and
  calls the original through `blx`; no Thumb-2 instructions.
- It does **not** modify `FUN_0101db70`, timer state, Glassly stream state, or
  charge/battery timers.

### Auto power-off on BLE disconnect

Stock Classic behavior when the host disables Bluetooth is to power off the
gamepad. In the custom stream, the controller's HID state `*0x2017a` is not 2
and stock event handling can otherwise leave it blinking/advertising after the
BLE link drops. The final patch implements explicit disconnect power-off:

- Latch `0x22640` is set only while a custom stream is actually active
  (`state+12 != 0`) and the BLE link is up (`*0x20682 == 2`).
- When the BLE link subsequently leaves `2` (normal event `0x05` sets
  `*0x20682 = 3`; same for other non-connected values), the LED wrapper calls
  `FUN_01023c68`.
- `FUN_01023c68` calls `FUN_0101e1f8` (power-state reset, idle clear, hardware
  sleep prep), delays, disables SysTick via `FUN_010213c4`/`FUN_01021438`, and
  enters the stock power-down path via `FUN_010180b4`.
- Keeping the latch outside state bytes 0..15 matters: Glassly `.Lreset` clears
  bytes 0..15 on connect, and `.Lpoll` resets state on link loss. `0x22640` is
  in the excluded reserved pool block and is not touched by those hooks or by
  stock pool allocation. It is cleared at startup.
- A BLE link that never had an active stream does not set the latch, so normal
  non-stream behavior is unchanged.

Other power/state variables discovered:

- `*0x20179` power/activity state: values seen: `0` reset/off, `1` charging/init
  path, `2/3` active, `5` idle/sleep transition. `FUN_0101f674()` returns true
  when `*0x20179` is `2` or `3`.
- `*0x2017a` HID connection state (`2` connected, `3` disconnected).
- `*0x201af` secondary HID/ready flag; `0x201e4` blink timer state.
- `*0x201ac` active controller mode (2 = keyboard mode in this setup; set by
  `FUN_0101c8cc()` from mode-switch pins; `0x201ad` mode-related byte).
- `*0x201d4` bit `0x40` checked by `FUN_0101f654()`; used in power/IDLE logic.
- `*0x2018c` idle power-off timeout in milliseconds: `900000` (15 min) when
  `*0x2017a == 2` or `*0x20682 == 2`, else `60000` (60 s), set by
  `FUN_01023184`.
- `*0x20190` idle tick counter, cleared by `FUN_01023c88()`;
  `*0x205a1 = 10` ms per tick.
- `FUN_0101db70` compares `*0x205a1 * *0x20190 >= *0x2018c`; only then runs
  its blink paths. This is why the old visible-LED idea of patching
  `FUN_0101db70` did not address the actual stream status LED.
- `FUN_0101e1f8` resets `*0x20179 = 0`, clears idle, etc.; `FUN_0101e0ac`
  sets `*0x20179 = 3`; `FUN_01022fa4` sets `1`; `FUN_0101aacc` sets `5`.
- Stock timer `0x21edc` (`FUN_0102443c`/`FUN_01024470`, delay `0x176f` = 5999
  ticks = 59.99 s) is a BLE-linked/watchdog power-off path canceled by
  Glassly `.Lpoll` via `FUN_010244b0`.
- Stock timer `0x21ec4` (`FUN_010201f0`/`FUN_01020224`, delay 4999 ticks =
  49.99 s) and timer `0x218f0` (`FUN_0101ba30`/`FUN_0101b9f8`, 99 ticks =
  0.99 s) are additional power-off checks; the latter belongs to the stock
  vendor/command path, not the normal stream.

Timer/clock facts useful for mods:

- SysTick/tick service at `0x010208ec` increments `*0x201cc`, `*0x20190`, and
  `*0x20008` (by `*0x205a1 = 10`), using 10 ms ticks.
- `FUN_010248e8()` returns the millisecond-ish timer tick clock `*0x20640`
  (timer service at `0x01024864`).
- Timer callback invocation is in `0x01024864` (`subtimer` list at `0x2063c`,
  list of timers).
- Main relevant timers:
  - `0x219e4` → callback `FUN_0101c290` every 9/14/29 ticks (90/140/290 ms);
    Glassly `.Lpoll` hook lives at `0x0101c2a4`.
  - `0x21a74` → callback `FUN_0101c4a0` every 9 ticks; stock calls
    `FUN_0101db70` from here.
  - `0x22034` → callback `FUN_010254e8` every 9 ticks; LED animation engine.
  - `0x21edc` → callback `FUN_01024470` every 5999 ticks; watchdog canceled by
    Glassly poll.
  - `0x21a2c`, `0x21a44`, `0x21a5c`, `0x21ec4`, `0x218f0` battery/power timers.

GPIO output/input addresses:

- Input levels: `0x000f873c` (3 × 16-bit). `FUN_010200c4()` produces raw mask.
- Output shadow/MMIO: `0x000f8700`; per pin byte contains config bits + bit0
  output value.
- UART/debug/other peripheral registers seen: `0xf6000..0xf6020`,
  `0xf8520`, `0xf8540`, `0xf8800`; not needed for normal stream use.

---

## 8. Host-side notes (ESP32-S3 e-ink host)

The tested e-ink host is `reterminal-sticky-anki` (ESP32-S3, NimBLE central):

- Files: `project/main/platform/bluetooth.c`,
  `project/main/platform/bluetooth_gamepad.c/.h`, `project/main/main.c`.
- Flow:
  1. Scan for advertisement name containing `80EL`.
  2. `ble_gap_connect(own_addr_type, &target, 15000, NULL, ...)` — default NimBLE
     connection parameters: interval 30–50 ms, latency 0, supervision timeout
     `0x100` = 2.56 s, own address type 0.
  3. Discover services; require service `0xFF10`.
  4. Discover characteristic `0xFF13`; store value handle (observed `0x000e`).
  5. Discover descriptors; find CCCD `0x2902` (observed `0x000f`); write
     `01 00` (notify enabled).
  6. In CCCD write callback, write `A1` to value handle using
     `ble_gattc_write_flat`.
  7. On notification, pass bytes to `bluetooth_gamepad_process_report`.
- Host disables Bluetooth via `bluetooth_set_enabled(false)` →
  `ble_gap_terminate(conn_handle, BLE_ERR_REM_USER_CONN_TERM)` (0x13).
- The host does **not** log notifications; button working is the observation
  signal. Logs show connect/disconnect and top-bar partial refresh lines.
- NimBLE log disconnect `reason=520` means `0x200 + 0x08` = HCI
  Connection Timeout (supervision timeout), i.e. the peer stopped responding,
  not a host-requested termination.
- The host is not doing HID discovery/pairing for the custom stream; it is a
  raw GATT client. Do not expect the Micro to expose HID `0x1812`.
- Typical working log lines:

```
bluetooth: Connecting to 38:2f:1d:d8:17:e4...
bluetooth: Connected (conn_handle=0x0001); discovering services
bluetooth: FF10 service found (handles 0x000c..0x000f)
bluetooth: Subscribed to FF13 notifications; starting button stream
bluetooth: FF13 button stream started
```

Linux host helper: `tools/ff13_driver.py` drives `btgatt-client` with
subscribe/write/read keepalives. A real Linux input desktop integration still
needs a companion GATT daemon that parses notifications and maps masks to
`uinput`/keys.

Observed hardware results:

- Base Glassly button-stream image: connects, stream stays up, input works,
  status LED blinks.
- Final `micro-glassly-led-status-autoff`: connects, input works, status LED
  stays solid; when host disables Bluetooth, controller disconnects and powers
  off (no lingering blink/advertising).
- Earlier Glassly hardware test (upstream project): battery streaming for
  314 s including 279 s idle after A release; reconnect produced a fresh
  baseline; explicit A0 acknowledged before intentional disconnect.

---

## 9. Known limits / open points

- No standard BLE HID service: the Micro still needs host-side GATT support
  (or a companion daemon); the custom firmware cannot turn it into a generic
  HID keyboard without radio-coprocessor changes.
- Raw bit 31 maps to input port 1 pin 2; its physical role is not established.
- Exact LED color channel is channel 2; final uses `(7,4)` solid. If a specific
  color is desired, change the forced pattern in `tools/led_status_autoff.s`
  (`movs r1, #4`) and rebuild; `(7,7)` turns all three channels on, `(7,4)`
  matches the stock HID-connected steady state.
- Auto-off latch uses reserved RAM `0x00022640` inside the Glassly-excluded
  pool block. If another firmware change starts using that block, pick another
  unused byte in `[0x225dc,0x22834)` beyond `0x225dc+88`, or update both the
  latch literal and the reservation policy.
- Stream stop via `A0` leaves the BLE link up with state disabled; the latch
  stays set, so a later Bluetooth-off/disconnect still powers off. If the user
  wants A0 to also disable auto-off, clear `0x00022640` on A0 (would require a
  hook in `.Lcontrol` or state handling).
- The auto-off logic triggers on `*0x20682 != 2` after a stream was active,
  i.e. it is tied specifically to the BLE link-state byte used by Glassly.
- Battery/charging LED `(2,0x100)` and idle auto-sleep behavior were not
  modified in the final image; stock behavior is preserved.
