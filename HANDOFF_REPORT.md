# 8BitDo Micro — Firmware RE Handoff Report

**Date:** 2026-12-21
**Author:** Android/Termux agent session (REA MCP + local tooling)
**Purpose:** Let a PC-based agent continue reverse engineering of the 8BitDo Micro
firmware. The end goal is a **custom firmware that adds BLE HID (HOGP) keyboard
mode** so a BLE-only host can use the Micro as a keyboard/gamepad.

**Status (updated after Phases 0–3):** Firmware acquired, container parsed,
encrypted payloads decrypted to ARM Thumb, strings and version deltas catalogued.
Ghidra 12.2 headless is working on this PC (Java 25) and the full v1.05 image is
decompiled; the radio IPC protocol, command/event tables, BLE identity/pairing flow
and the Classic keyboard SDP/report descriptor are mapped. **The critical unknown
remains the closed radio-coprocessor firmware** (whether it can expose a BLE HID /
HOGP keyboard role). See §14 for Phase 3 results.
**Phases 0–2 are complete** — see §13 for the execution results:
- Phase 0: `yichip` rebuild round-trip is **byte-identical**; a Capstone-based
  Thumb harness (`tools/disasm.py`) is in place.
- Phase 1: the host firmware has **no visible GATT/ATT/SMP/HOGP host stack**; BLE
  is mediated by a **radio coprocessor** through vendor events (`0xb0` = BLE HID
  connect path, `0xb1` = BLE ENC info path) and vendor commands. The `.dat`
  contains only the host-MCU image, not the radio firmware.
- Phase 2: all 66 latest device builds were downloaded; the 7 YiChip-address
  images plus 3 multi-section YiChip images were decrypted and scanned. **No
  sibling has a BLE keyboard/HOGP profile to port** (no GATT/HOGP/0x1812 hits;
  the "kbd_ble" hits are regex false positives).

Function-level decompilation and the HOGP design are still TODO (Phases 3–5).

---

## 1. TL;DR for the next agent

- Micro firmware is served by 8BitDo's API as device **type 60**. Latest is
  **v1.05** (2025-06-09). Four builds were downloaded (v1.02, v1.03, v1.04, v1.05).
- `.dat` = 28-byte plaintext `ebitdo` header + encrypted payload.
- Payload decryption is **solved** with the `yichip` cipher from `8cryptdo.py`
  (AeroModes, MIT). Repacking/encryption is also supported by that tool.
- Decrypted v1.05 is **ARM Thumb code based at `0x01018000`**, 77,824 bytes,
  SHA-256 `e31c7f7656fb041ec6ede6603762d841783eb3d9b760321eaaa0c582aaa59233`.
- The image contains Classic-BT keyboard mode (`BT3.0 Keyboard`, `BT4.2 Keyboard`,
  SDP records), BTstack Classic/HCI code, YiChip SDK code, and some BLE HCI event
  handlers. **No GATT/ATT/SMP/HOGP strings or LE-Meta event handling were found.**
- Phase 0–2 result: the LE side is handled by a radio coprocessor over a vendor
  event/command protocol; no sibling image has a BLE keyboard profile. See §13.
- The work to do next (Phase 3+): load the decrypted payload in Ghidra (raw ARM
  Thumb LE at `0x01018000`), map the keyboard mode and the host↔radio command
  protocol, determine whether the radio supports starting a BLE HID keyboard
  profile, then design the patch.

---

## 2. Environment and tooling notes from this session

- Host: Android aarch64, Termux. Working dir: `~/8bitdo-micro/`.
- REA MCP tools were available. What worked: `inspect_byte_entropy`,
  `read_bytes`/`search_bytes` schemas inspected. What did **not** work here:
  - `inspect_firmware_regions` (Binwalk): requires Linux + `REA_BINWALK_COMMAND`.
  - `execute_rizin_command`: `rizin` not installed.
  - `open_binary` raw-binary analysis: no provider available. Diagnostics:
    Ghidra `not_configured` (`GHIDRA_INSTALL_DIR` unset) **and**
    `unsupported_host` (`platform=android`, `architecture=arm64`); Hopper
    `unsupported_host` android; IDA `not_configured`; Kuna `not_configured`.
  - REA's Ghidra provider rejects an Android/arm64 host even if Ghidra is
    installed there. On a PC, set `GHIDRA_INSTALL_DIR` to an extracted Ghidra
    12.1.x directory, or use standalone Ghidra headless.
- Local substitutes that worked: `clang` 21.1.8 + `llvm-objdump` from Termux.
  A raw Thumb container object was built:
  - `wrap.s`:
    ```asm
    .syntax unified
    .thumb
    .section .text
    .global _start
    _start:
    .incbin "micro-1.05.yichip.bin"
    ```
  - `clang --target=armv7m-none-eabi -mthumb -c wrap.s -o fw105.o`
  - `llvm-objdump -d --triple=thumbv7m-none-eabi fw105.o`
  - Output addresses are file offsets (base 0 → add `0x01018000` for VAs).
- No Ghidra GUI/headless was run here; function-level analysis is all TODO.

### REA Evidence recorded on this session
- `/home/8bitdo-micro/micro-1.05.dat` entropy (encrypted):
  `ev_52ecb383320a78220e2600733c89ab5b78a091e28d010d1cd20c96418fccb6d3`
  — file entropy 7.9979, one high-entropy run 0..77824, block size 4096.
- `/home/8bitdo-micro/micro-1.05.yichip.bin` entropy (decrypted):
  `ev_964af617cb70bc790d81598ac245ef47a03d20ba5099be47e1f749047b30a526`
  — file entropy 6.6889, no high/low runs.
  (These IDs are session-local; they may not resolve on the PC agent.)

---

## 3. Firmware acquisition

Source repo: https://github.com/fwupd/8bitdo-firmware
(commit `916353227845598e29a6cffb087316d22526a462`).
The repo's `releases/` directory has older controllers only — **no Micro**.
Its `8bitdo-firmware.py` fetches from 8BitDo's API: `http://dl.8bitdo.com:8080`.

The `releases/` layout is not needed. Enumerate with POST:
```bash
curl -sS -X POST -H 'Beta: 1' -H 'Type: 60' \
  http://dl.8bitdo.com:8080/firmware/select
```
Type 60 = **Micro**. (A sweep of type IDs 1..79 found 66 devices; full result was
saved to `~/8bitdo-firmware/firmware.results.json`.)
Download: `http://dl.8bitdo.com:8080<filePathName>`.

### Downloaded Micro builds

| Local file | Header version (`u32` @0) | API date | Size | API `fileSize` | `filePathName` |
|---|---|---|---|---|---|
| `micro-1.05.dat` | 105 → v1.05 | 2025-06-09 | 77,852 | 77852 | `/firmwareFile/upload/7619d664-7869-406f-868b-d01decd186a5.dat` |
| `micro-1.04.dat` | 104 → v1.04 | 2024-09-03 | 77,340 | 77340 | `/firmwareFile/upload/c7be2dbe-43cf-46e2-b65b-3c58525dd469.dat` |
| `micro-1.03.dat` | 103 → v1.03 | 2024-03-06 | 77,340 | 77340 | `/firmwareFile/upload/04e07e95-9b75-4dc6-8a6c-fd345d56a696.dat` |
| `micro-1.01.dat` **(= v1.02 factory)** | 102 → v1.02 | 2023-08-24 | 76,316 | 76316 | `/firmwareFile/upload/516c5580-47b4-4c0c-a53e-497237cdd684.dat` |

> **Naming caveat:** `micro-1.01.dat` was misnamed during download. Its header
> version is `102` and the API version is `1.01999998` × 100 → display `1.02`
> (factory firmware per the changelog). Treat it as **v1.02**.

### Hashes

| File | SHA-256 | MD5 |
|---|---|---|
| `micro-1.05.dat` | `74f0a12709758cc13a358e44adaa1d6193a3532aac2685db07e913c8e3609ce6` | `a08fbc8e7a9fcf83d64b23fb83c1b4d3` |
| `micro-1.04.dat` | `f991cee69b40fd29370a2c2d46239d9468225738c795ecbf8a8cb2b0f0385676` | `e7c153a789ca12996997d1f23889993e` |
| `micro-1.03.dat` | `2d2decd3de0f4cdfa5c98712861714c62c0ab56491ce5a7d99b5182874a287f4` | `57447f5732959bfc596164b8df537ecb` |
| `micro-1.01.dat` (v1.02) | `f9c138e43a9ec727f39994991c3eea5f2e522d575aeef54843b2189e1b09bd85` | `3b94b620d44dd2d1e4137c39c99fb6c2` |
| `micro-1.05.yichip.bin` (plaintext) | `e31c7f7656fb041ec6ede6603762d841783eb3d9b760321eaaa0c582aaa59233` | — |
| `micro-1.04.yichip.bin` (plaintext) | `50758dcc911479aba9df1f1ac93c4c663b00298b58e8e94177b3c4eda2100f61` | — |
| `micro-1.03.yichip.bin` (plaintext) | `8879c6c0a850f8bd95379816bd75f625cf4938a2e6143063aa2b7627036424fa` | — |

Note: the API's `md5` field does not match the actual file MD5s (and v1.03/v1.04
share the same API md5 while the files differ). Do not rely on it for integrity;
use the SHA-256s above / the size.

### Changelogs (from API, English field)

- **v1.05:** Added support for Switch 2. Fixed auto power-off failure after 15 minutes of no activity via Bluetooth connection.
- **v1.04:** Fixed abnormal Bluetooth disconnection. Fixed disabling sleep mode in Ultimate Software being ineffective.
- **v1.03:** Optimized input delay in Dinput mode over Bluetooth.
- **v1.02:** Factory firmware.

---

## 4. Container format (`.dat`)

Parsed per `fwupd/plugins/ebitdo/fu-ebitdo-firmware.c` and confirmed against all
four files: 28-byte header, little-endian, followed immediately by the payload
(`header_size + destination_len == file size`):

| Offset | Size | Field | Micro v1.05 | Micro v1.02–v1.04 |
|---|---|---|---|---|
| 0x00 | 4 | `version` (raw; display = raw/100) | `0x69` = 105 → 1.05 | 102, 103, 104 |
| 0x04 | 4 | destination address | `0x01018000` | `0x01018000` |
| 0x08 | 4 | `destination_len` (payload bytes) | `0x13000` = 77,824 | `0x12a00`/`0x12e00` |
| 0x0c | 4 | unknown (fwupd calls it PID-ish; 8cryptdo calls it `pid`) | `0x9020` | `0x9020` |
| 0x10 | 12 | zeros | — | — |

Header 0x1c..0x1f is the first 4 bytes of encrypted payload. fwupd's ebitdo
plugin sends the 28-byte header (`FW_UPDATE_HEADER`), then the payload in 32-byte
`FW_UPDATE_DATA` chunks, then `FW_SET_ENCODE_ID` from the device's verification ID
XOR `app_key_index[serial & 0xf]`, then `FW_UPDATE_OK`. The device is flagged
`FWUPD_DEVICE_FLAG_UNSIGNED_PAYLOAD` (no signature check in that path).

Payload sizes are an exact multiple of 512 bytes (152 × 0x200 for v1.05), and
ciphertext block-equality analysis between v1.03/v1.04 aligns to 0x1c + k×0x200,
consistent with a 128-word (512-byte) block cipher.

---

## 5. Payload encryption and decryption

- Cipher: **`yichip`** (YiChip YCM1310 XIP scheme), implemented in
  `~/8bitdo-micro/ref/8bitdo-ultimate-re/8cryptdo.py`
  (repo https://github.com/gomezluisj/8bitdo-ultimate-re, commit
  `e01b4c041af52d19cfa682f36cbed36c85ef198e`; `8cryptdo.py` is MIT, by AeroModes,
  https://github.com/aeromodes/8cryptdo). `8cryptdo.py` supports both GD32 and
  YiChip ciphers, section parsing, decrypt, encrypt and .dat rebuild.
- Cipher shape (for reference; use the script, don't reimplement): 512-byte blocks
  of 128 little-endian 32-bit words; each word is XORed with a keystream and then
  chained from the previous ciphertext word with `rotr(prev, 18)` per block, plus a
  keyless chaining layer; block key derived from a 256-entry 16-bit seed table with
  an index XOR transform; block base `block * 0x01200210 + (block >> 8)`; step
  `0xEE97FAFA`; `CHAIN_ROT=18`, `MASK_ROT=16`. BASE_ADDR = `0x01018000`.
- Commands that were run (working directory `~/8bitdo-micro/`):
  ```bash
  python3 ref/8bitdo-ultimate-re/8cryptdo.py decrypt micro-1.05.dat -c yichip -o micro-1.05.yichip.bin
  # -> Section 0/0: id=105 addr=0x01018000 pid=0x9020 payload_len=77824
  #    Wrote 19456 words (77824 bytes) using yichip
  ```
  Same for 1.03, 1.04. (`-c auto` is supported by the script if yichip ever
  needs re-detection. `micro-1.01.dat` (v1.02) was not decrypted yet but uses the
  same header/cipher.)
- Repacking/encryption syntax (see script `encrypt` subcommand and
  `build_section(payload, cipher, version, addr, length, pid)`):
  ```bash
  python3 ref/8bitdo-ultimate-re/8cryptdo.py encrypt payload.bin -c yichip \
      -v 105 -a 0x01018000 -l <payload_len> -p 0x9020 -o rebuilt.dat
  ```
  **Not yet tested** on Micro; verify round-trip first (decrypt → encrypt → compare
  `.dat` byte-for-byte, or at least encrypt(decrypt(x)) == payload and header equals
  original).
- After decryption: entropy 7.998 → 6.6889, all 4 images decode to plausible ARM
  Thumb code; first words of v1.05 at `0x01018000` are
  `59 48 00 47 00 f0 6f f8 4b e0 00 f0 6d f8 48 e0 …` =
  `ldr r0, [pc, #0x164]; bx r0; bl 0xe6; b 0xa2; …` (Thumb reset stub style).

---

## 6. Decrypted image layout (v1.05, current knowledge)

- File offset `0` ↔ VA `0x01018000` (payload destination / XIP base).
- Size 77,824 bytes (`0x13000`), so loaded range ends at `0x0102B000` exclusive.
- Architecture: ARM Thumb (Cortex-M class, little-endian). ARMv7-M Thumb
  disassembly with `llvm-objdump --triple=thumbv7m-none-eabi` is coherent.
- **Free flash assumption:** The reference 80NA (also YiChip YCM1310) uses an
  application region `0x01018000..0x01037FFF` = 128 KB. If the Micro shares the
  128 KB region, there is `0x0102B000..0x01037FFF` = 52,224 bytes above the
  v1.05 image. **Unverified for Micro** — confirm from bootloader/update code or
  by reading flash. Also unverified whether the flash erase size is 128 KB or
  smaller.
- Symbol/string table: no ELF symbol table, but many source-file names and debug
  format strings exist inline. Strings are plain ASCII, mostly around file
  offsets 0x000d00–0x012e00.
- Reference addresses (v1.05; VA = `0x01018000 + file_offset`):

| File off | VA | String / note |
|---|---|---|
| 0x00083c | 0x0101883c | `..\..\..\..\..\Librarier\sdk\yc_adc.c` (YiChip SDK source marker; slashes are `\`) |
| 0x000d0c | 0x01018d0c | `TempOpcode %d  SkipData(3)` |
| 0x0011d0 | 0x010191d0 | `hci_bt.opcode 0x%x PacketNum 0x%x` |
| 0x0015c8..0x001690 | 0x010195c8.. | `HCI_CMD_SET_SDP_SERVICE`, `HCI_CMD_RESET_FEATURES`, `HCI_CMD_SET_BT_SNIFF`, `HCI_CMD_WAKEUP_NS_CMD`, `HCI_CMD_BT_DISCONNECT` debug strings |
| 0x001830 | 0x01019830 | `HCI_EVENT_BLE_HID_CONNECT` |
| 0x00184c | 0x0101984c | `HCI_EVENT_BLE_ENC_INFO` |
| 0x001d38 | 0x01019d38 | `BT_ResetFeatrues : ` |
| 0x001e18 | 0x01019e18 | `BT_SendHidControlData : ` |
| 0x001f20 | 0x01019f20 | `Enable_WakeupNs : ` |
| 0x001fa0 | 0x01019fa0 | `BT_SetSDP_SERVICE SysTick_IsTimeOut` |
| 0x002e50 | 0x0101ae50 | `gamepad_hid.c` |
| 0x004e58 | 0x0101ce58 | `hw_config.c` |
| 0x0073d0 | 0x0101f3d0 | `IPC_get_available_size delay_ms(10)` |
| 0x0082c8 | 0x010202c8 | `btstack_app.c` |
| 0x0084a4 | 0x010204a4 | `SWITCH_PRO_M BT_SetSDP_SERVICE sucess` |
| 0x0084cc | 0x010204cc | `SWITCH_PRO_M BT_SetSDP_SERVICE failed` |
| 0x0084fc | 0x010204fc | `GAMEPAD_J_M BT_SetSDP_SERVICE sucess` |
| 0x008550 | 0x01020550 | `XINPUT_M BT_SetSDP_SERVICE sucess sdp len %d` |
| 0x0085ac | 0x010205ac | `MAC_M BT_SetSDP_SERVICE sucess sdp len %d` |
| 0x0085fc | 0x010205fc | `keyboard BT_SetSDP_SERVICE sucess sdp len %d` |
| 0x008650 | 0x01020650 | `SetbtName_suc` |
| 0x00b95a / 0x00b978 | 0x0102395a / 0x01023978 | `WakeUp_Switch :` (two occurrences, one without trailing space) |
| 0x00a7d7 | 0x010227d7 | `8BitDo Micro gamepad Config` |
| 0x00a934 | 0x01022934 | `8BitDo Micro gamepad Interface` |
| 0x00a9d8 / 0x00a9e0 | — | `8BitDo`, `Nintendo.Co.Ltd.` |
| 0x00c574 | 0x01024574 | `hci_power_control HCI_POWER_ON` |
| 0x00c6a4…0x00c9e0 | — | BTstack memory-pool / run-loop error strings |
| 0x01055f, 0x0105e7 | — | `BT4.2 Keyboard` (plus padded variant), `BT4.2 Keyboard` starts at 0x10581/0x10598 |
| 0x0106c4 | 0x010286c4 | `BT3.0 Keyboard` |
| 0x01063d? / 0x010863d-ish | — | `YiChip` (see note below) |
| 0x0107aa..0x010936 | — | Broadcom Bluetooth Wireless Keyboard / PnP Server strings |
| 0x0110ad8? | — | See "GPIO_*" block below |
| 0x011261 | 0x01029261 | `May 15 2015` (SDK build date string) |
| 0x01162c | 0x0102962c | `Handle_HidConnectStateCallback` |
| 0x01190e | 0x0102990e | `*SPP+LE Counter` |
| 0x0123a3 | 0x0102a3a3 | `Create_BtConnection` |
| 0x0123e4 | 0x0102a3e4 | `Reconnect_timer_handler` |
| 0x012a4b | 0x0102aa4b | `8BitDo Micro gamepad` |
| 0x012a63 | 0x0102aa63 | `8BitDo Micro gamepad debug` |
| 0x012a0c..0x012a78 | — | Shared model table: `Lite 2`, `Lite SE`, `Zero 2 gamepad`, `N64 Modkit` |
| 0x012b.. | — | `Wireless Gamepad`, `Nintendo`, PnP server, `sf30 Pro`, hex digits tables |

> Address-accuracy caution: the big string dump printed **VA**, the grep dump
> printed **file offset**. In the table above, offsets come from the string dump
> `0x01018000+a`. If a VA entry looks inconsistent (a few mid-table rows were
> hand-aligned), trust the formula VA = file_offset + 0x01018000 and regenerate
> the list with:
> ```python
> import re
> d=open("micro-1.05.yichip.bin","rb").read()
> for m in re.finditer(rb"[\x20-\x7e]{4,}", d):
>     print(hex(0x01018000+m.start()), m.group().decode("ascii","replace"))
> ```

Other notable strings present in v1.05 (file offsets from the full dump):
`GPIO_Config`, `GPIO_Init`, `TIM_Init`, `ADC_Init`, `SYSCTRL_EnterSleep`, etc.
(so a **YiChip SDK** peripheral API is linked and named); `HCI_CMD_*` handlers;
`SDP` service setup per mode; `Handle_HidConnectStateCallback`;
`Create_BtConnection`; `Reconnect_timer_handler`; `SetbtName_suc/fail`;
`Gamepad`/`Keyboard`/Nintendo/Sony/Microsoft emulation strings for the various
modes.

### Negative findings (important for feasibility)

Case-insensitive scans of the decrypted v1.05 found **zero** hits for:
`gatt`, `att_`, `smp`, `sm_`, `l2cap`, `hci_le`, `HCI_LE`, `le_connection`,
`advertis`, `scan`, `pair`, `bond`, `encryption`, `hogp`, `0x1812`,
`report map` / `report_map`, `protocol mode`, `boot keyboard`.
The only "BLE" hits were `HCI_EVENT_BLE_HID_CONNECT`, `HCI_EVENT_BLE_ENC_INFO`
and one `LE_` substring in `*SPP+LE Counter`. There are 5 occurrences of the
128-bit Bluetooth base UUID (file offsets 0x2864a, 0x28663, 0x29944, 0x2995f,
0x29975) — all in SDP/Classic service records near `*SPP+LE Counter`, not GATT.

This does **not** prove there is no LE host stack (silent vendor ROM/SDK code
or precompiled libraries may contain it). It does prove there is no obvious
HOGP/GATT HID service in the visible code/strings.

### Version deltas

- v1.04 → v1.05: plaintext 77,312 → 77,824 bytes (**+512 bytes**). Strings
  remain at the same relative order but shift: e.g., `SWITCH_PRO_M` +0x18 from
  its old offset, `Micro` strings +0xa4, `WakeUp_Switch` +0x80. Code was inserted
  early and propagated. v1.05 adds Switch 2 support and auto-power-off fix.
- v1.03 → v1.04: same size (77,312 plaintext), but plaintext differs (not just
  the header). v1.03 and v1.04 `.dat` differ despite API reporting the same MD5.
- v1.02 (factory) `.dat` size 76,316; not yet decrypted.

---

## 7. Why a BLE keyboard mode is plausibly doable

- **Repack is available:** `yichip` encryption is symmetric (decrypt/encrypt in
  `8cryptdo.py`) and the `.dat` header is understood; fwupd's `ebitdo` protocol
  treats payloads as unsigned.
- **Radio supports LE:** v1.05's headline feature (Switch 2 support) is understood
  on the sibling 80NA platform to use BLE advertising/radio IPC, and the Micro
  image contains BLE HCI event hooks.
- **Code space likely exists:** ~52 KB above the current image if the Micro
  shares the 80NA 128 KB application region.
- **Shared codebase:** the image carries a product model table (Micro, Lite 2,
  Lite SE, Zero 2, N64 Modkit), so sibling firmware served by the same API may
  contain reusable BLE HID or LE stack code. Checking siblings is the highest-value
  early task.
- **Existing keyboard mode to piggyback on:** `keyboard` SDP setup, `BT4.2
  Keyboard` / `BT3.0 Keyboard` advertising names, `Handle_HidConnectStateCallback`,
  and the key/report path in `gamepad_hid.c` already exist; the mod mostly needs a
  new BLE transport + HOGP GATT service feeding the same input reports.

### Why it is still a big project

- Keyboard mode is Classic BR/EDR HID (SDP records, BT 3.0/4.2 names), invisible
  to a BLE-only host.
- A BLE keyboard needs: LE advertising (HID service UUID 0x1812, appearance
  0x03C1), GATT HID service (HID Information 0x2A4A, Report Map 0x2A4B, Control
  Point 0x2A4C, Report 0x2A4D, Protocol Mode 0x2A4E, Boot Keyboard Input/Output
  reports, CCCDs), a HID report descriptor (maybe reusable from Classic side's
  report descriptor), SMP bonding/encryption, connection parameter handling, and
  radio coexistence with Classic BT.
- Current understanding of the Micro radio/HCI-vs-IPC layer is nil; that must be
  built from disassembly.
- No SWD debug port confirmed; testing requires flashing via the USB bootloader.
  Recovery: enter update mode and re-flash official v1.05. Do **not** test a
  modified image without first confirming official re-flash recovery works.

### Rough effort/token estimate (for planning, not measured)

| Phase | Low | Expected | High |
|---|---|---|---|
| 0. Tooling/harness (decrypt, wrapper ELF, Ghidra headless scripts, diff) | 0.3M | 0.8M | 2M |
| 1. BLE/LE stack triage | 1M | 3M | 8M |
| 2. Sibling firmware scan for HOGP/LE keyboard | 0.5M | 1.5M | 4M |
| 3. Map keyboard mode + report path | 1.5M | 3.5M | 8M |
| 4. Implement HOGP/GATT-HID + advertising | 4M | 10M | 25M+ |
| 5. Test loop/flash/hardware iteration | 1.5M | 4M | 10M |
| 6. Hardening (bonding, reconnect, power-off) + docs | 0.5M | 1.5M | 4M |
| **Total** | **~10M** | **~25M** | **60M+** |

Best case (sibling firmware has BLE HID profile ready to port): ~4–8M tokens.
Worst case (must implement ATT/GATT/SMP + HOGP from raw LE commands):
60–150M+ tokens; not recommended as an agent-only effort.
Practical first tranche: **0.5–1M tokens** on phases 0–2 to classify the project.

---

## 8. Recommended plan for the PC agent

### Step 0 — Reproduce and verify (cheap)
1. Copy or re-download `micro-1.05.dat` (SHA-256 `74f0a127…`) and the other three
   `.dat`s via the API URLs in §3.
2. Decrypt with `8cryptdo.py decrypt … -c yichip`; verify SHA-256s in §3.
3. Round-trip test: `encrypt` plaintext with `-c yichip -v 105 -a 0x01018000
   -l 0x13000 -p 0x9020`; confirm output `.dat` equals the official file
   byte-for-byte (header + payload). If not identical, compare with
   `parse_sections`/`build_section`; do not flash until the round trip is exact
   or explained.
4. Load `micro-1.05.yichip.bin` into Ghidra as raw binary, language
   `ARM:LE:32:v7` (or `ARM:LE:32:Cortex` if available), base `0x01018000`,
   entry `0x01018000`, Thumb. Better: run REA on a PC with
   `GHIDRA_INSTALL_DIR=<extracted Ghidra 12.1.x>` and call
   `open_binary({format:"raw-binary", architecture:"arm", entry_point:"0x01018000"})`.
   Then `binary_overview`, `search_strings`, `analyze_function`,
   `procedure_pseudo_code`, `xrefs`, `get_call_graph`.

### Step 1 — Triage the BLE/LE stack
- Xrefs to `HCI_EVENT_BLE_HID_CONNECT` (0x01019830), `HCI_EVENT_BLE_ENC_INFO`
  (0x0101984c), `HCI_CMD_WAKEUP_NS_CMD`, `Enable_WakeupNs`, `WakeUp_Switch`
  (0x0102395a/78), `IPC_get_available_size`, `hci_power_control`.
- Determine: is the radio driven by BTstack HCI commands, by a YiChip ROM/vendor
  API, or by IPC ops to a separate radio core? Find the LE init / advertising /
  connection-handle code (v1.05's Switch 2 code is the newest BLE-touching code
  and the best entry point).
- Enumerate any GATT/ATT/SMP/L2CAP-capable routines or ROM call tables
  (watch for import stubs/thunks into a ROM window, e.g., high addresses or
  `0x00xxxxxx` targets; function-pointer tables with periodic patterns).
- Search for HID-over-GATT UUIDs/constants as raw bytes anywhere in code
  (0x1812, 0x2A4A–0x2A4E, 0x2902, 0x2A19 battery, 0x180F, 0x180A), not just
  strings.

### Step 2 — Sibling firmware (high value, parallel)
- Decrypt and scan the other products sharing the 8BitDo firmware API, especially
  type IDs from the catalog for: **Lite 2 (47), Lite SE (46), Zero 2 (30),
  N64 Modkit (53), M30 Modkit (14), N30 Modkit (15), SN30 Modkit (16), S30
  Modkit (27), Dogbone Modkit (26), Pro 2 (33), Ultimate C Bluetooth (66),
  Retro Numpad (73)** and any other recent YiChip-based device.
- For each: header destination address (is it `0x01018000`?), cipher (`auto`),
  entropy after decrypt, presence of `0x1812` / HOGP strings / `keyboard` mode
  BLE code. Any device that already exposes a BLE keyboard is the shortcut.
- Also inspect the official **8BitDo Ultimate Software / Firmware Updater**
  desktop apps only if needed for protocol or SDK hints (out of scope for this
  session; respect licenses).

### Step 3 — Map the current keyboard mode
- Xrefs to `keyboard BT_SetSDP_SERVICE …` (0x010205fc), `BT4.2 Keyboard`,
  `BT3.0 Keyboard`, `Handle_HidConnectStateCallback`, `Create_BtConnection`,
  `Reconnect_timer_handler`, `gamepad_hid.c`.
- Recover the mode-selection table (`SWITCH_PRO_M`, `GAMEPAD_J_M`, `XINPUT_M`,
  `MAC_M`, `keyboard`), the HID report descriptor used for keyboard, and the
  function that packs key/button state into HID reports. The BLE path should feed
  the same report bytes.
- Map flash layout assumptions: stack top, RAM globals, free RAM, code cave
  addresses (verify the 128 KB flash region).

### Step 4 — Design & implement
- Prefer porting a BLE HID profile from a sibling or from vendor SDK over writing
  ATT/GATT/SMP from scratch.
- Add: LE advertising with HID UUID + appearance, GATT HID service + report map,
  CCCD handling, connection/bond callbacks, routing of input reports to
  notifications, pairing/bond storage, coexistence with Classic mode, mode entry
  hook (e.g., a new keyboard variant or changing keyboard mode to BLE).
- Keep patches as a diff/script against the official plaintext payload; never
  distribute 8BitDo's binary.
- Repack via `8cryptdo.py encrypt`, flash via 8BitDo Firmware Updater or fwupd
  `ebitdo-tool` if it supports Micro, or a direct USB bootloader implementation.
  (fwupd's ebitdo quirk list may not include Micro; the official updater is the
  reference flashing path.)

### Step 5 — Test & recover
- First milestone on hardware: flash an **unmodified** official image rebuilt with
  the tool, confirm device boots and re-flashes.
- Second: one-byte observable change (LED). Then BLE advertising scan from a
  BLE-only host. Then full HOGP.
- Have a recovery path in update mode verified before every risky flash.

---

## 9. Reference knowledge about the sibling 80NA / YiChip platform

From https://github.com/gomezluisj/8bitdo-ultimate-re (`docs/ARCHITECTURE.md`,
`README.md`), for the **Ultimate Bluetooth 80NA** (also YiChip YCM1310, firmware
1.11) — analogous but a *different* product; do not assume addresses or layout
carry over:

- Application flash region `0x01018000..0x01037FFF` (128 KB); XIP transparently
  decrypts on fetch using the yichip scheme.
- USB BOOT mode `VID 0x2DC8 : PID 0x3208`, USB HID; bootloader version metadata
  at `0x01017040`, model id at `0x01030E8C`.
- NV pairing storage at `0x0107E000`, 4 × 0x1C records.
- BLE wake burst uses radio IPC ops (e.g., `op 0x34 / ch 0x15`), BLE name override
  `"HH"`, Switch 2 manufacturer company ID `0x0553`, advertising; Classic BT
  reconnect uses Page Scan.
- `8cryptdo.py` GD32 seed table is also in the script; the `gd32` cipher targets
  the older STM32/GD32 controllers (`BASE_ADDR 0x08003400`), not the Micro.
- The repo's `web/cryptdo.js` is a JS port of the yichip cipher, useful if a
  browser/JS rebuild path is ever wanted.

---

## 10. File inventory

Under `/data/data/com.termux/files/home/8bitdo-micro/` (Termux path; copy
elsewhere as needed):

| Path | What |
|---|---|
| `HANDOFF_REPORT.md` | This report |
| `micro-1.05.dat`, `micro-1.04.dat`, `micro-1.03.dat`, `micro-1.01.dat` | Official `.dat` files (the last is v1.02 factory; see §3) |
| `micro-1.05.yichip.bin`, `micro-1.04.yichip.bin`, `micro-1.03.yichip.bin` | Decrypted payloads at `0x01018000` |
| `wrap.s`, `fw105.o` | Clang wrapper ELF for llvm-objdump disassembly of v1.05 (base 0) |
| `ref/8bitdo-ultimate-re/` | Clone of the 80NA RE repo, including `8cryptdo.py` |
| `tools/disasm.py` | Capstone Thumb triage harness (func/str/xref/callers/find/stats) |
| `rebuilt-1.05.dat` | Round-trip re-encryption output (byte-identical to `micro-1.05.dat`) |
| `siblings/type*.dat` | 66 latest-per-type builds downloaded from the device API |
| `siblings/headers.tsv` | Header fields + file SHA-256 prefixes for all 66 builds |
| `siblings/dec/*.bin` | Decrypted sections (YiChip + GD32) of sibling images |
| `../8bitdo-firmware/` | Clone of fwupd/8bitdo-firmware plus `firmware.results.json` (66-device API enum) and this session's enumerated cache |

Repository commits:
- fwupd/8bitdo-firmware: `916353227845598e29a6cffb087316d22526a462`
- gomezluisj/8bitdo-ultimate-re: `e01b4c041af52d19cfa682f36cbed36c85ef198e`

Useful upstream references:
- https://github.com/fwupd/fwupd/blob/main/plugins/ebitdo/fu-ebitdo-firmware.c
- https://github.com/fwupd/fwupd/blob/main/plugins/ebitdo/fu-ebitdo-device.c
- https://github.com/fwupd/fwupd/blob/main/plugins/ebitdo/ebitdo.quirk
- https://github.com/fwupd/fwupd/blob/main/plugins/ebitdo/data/ (ebitdo structs)
- https://github.com/gomezluisj/8bitdo-ultimate-re
- https://github.com/aeromodes/8cryptdo
- https://ladis.cloud/blog/posts/firmware-update-8bitdo.html (API background)

---

## 11. Open questions / unknown checklist

- [ ] Is there an LE host stack (ATT/GATT/SMP) in ROM or vendor libraries?
- [~] How does the Micro's CPU talk to the Bluetooth radio: BTstack HCI,
      YiChip ROM API, or IPC ops? What commands start LE advertising?
      *(§13: vendor event/command protocol to a radio coprocessor; exact opcodes
      still to be mapped.)*
- [x] Does any sibling product firmware contain a BLE HID/HOGP keyboard profile?
      *No — see §13 Phase 2.*
- [ ] Is the Micro application flash region 128 KB (`0x01018000..0x01037FFF`)
      and how are erase pages sized?
- [ ] Where is free RAM / stack top and free flash for a code cave?
- [ ] Is the keyboard HID report descriptor in the Classic path reusable for BLE?
- [ ] Can the official updater / bootloader flash a repacked `yichip` image
      (round-trip check + hardware test)?
- [ ] What is the Micro's USB bootloader VID/PID and command set (fwupd ebitdo
      vs official updater capture)?
- [ ] Is SWD or any UART/debug pad exposed on the PCB for recovery/dev?
- [ ] Can a BLE-only host see a BLE advertising Micro at all in any current mode
      (sanity check of radio capability), e.g., via nRF Connect?

---

## 12. Constraints / legal

- Firmware files are 8BitDo's, distributed for device updating. Keep any custom
  work as scripts/patches against a user-supplied official image; do not
  redistribute the firmware binaries or the decrypted full image.
- `8cryptdo.py` is MIT by AeroModes; `8bitdo-ultimate-re` is MIT.
- Modifying your own device for interoperability may void warranty; hardware
  flashing carries brick risk. Confirm recovery before writing modified images.

---

## 13. Phase 0–2 execution results (added 2026-12-21)

All paths below are relative to `~/8bitdo-micro/` unless noted. New artefacts:
`tools/disasm.py`, `rebuilt-1.05.dat`, `siblings/` (66 `.dat` + `dec/` +
`headers.tsv`), and this updated report.

### Phase 0 — Tooling / harness

- **Capstone** 5.0.7 installed for Python 3.14 (`pip3 install capstone`).
- **Encrypt/repack round-trip: PASS (byte-identical).** Command:
  ```bash
  python3 ref/8bitdo-ultimate-re/8cryptdo.py encrypt micro-1.05.yichip.bin \
      -c yichip -v 105 -a 0x01018000 -l 0x13000 -p 0x9020 -o rebuilt-1.05.dat
  cmp rebuilt-1.05.dat micro-1.05.dat   # identical
  ```
  So decrypt → re-encrypt with the documented header reproduces the official
  v1.05 `.dat` exactly. (Not yet tested on hardware.)
- **Analysis harness:** `tools/disasm.py` (Capstone, Thumb, little-endian, base
  `0x01018000`). It seeds recursive traversal from entry 0x01018200 and from every
  Thumb function pointer found in image data, decodes direct `bl` calls, follows
  `bx` through literal loads, collects literal/`adr` references, and exposes:
  ```bash
  python3 tools/disasm.py micro-1.05.yichip.bin stats
  python3 tools/disasm.py micro-1.05.yichip.bin func 0x0101986c
  python3 tools/disasm.py micro-1.05.yichip.bin str 'HCI_EVENT_BLE|keyboard'
  python3 tools/disasm.py micro-1.05.yichip.bin str 'SWITCH_PRO_M|GAMEPAD_J_M'
  python3 tools/disasm.py micro-1.05.yichip.bin xref 0x01019830
  python3 tools/disasm.py micro-1.05.yichip.bin callers 0x0101cd6c
  python3 tools/disasm.py micro-1.05.yichip.bin find 1218
  ```
  Use `BASE=0x...` in the environment for other images. Wrapper ELF flow from §2
  (`wrap.s` → `fw105.o`) still works for `llvm-objdump`/Ghidra sanity checks.
- **Coverage / caveats of the harness:** v1.05 yields **1,042 functions, 22,626
  instructions, 2,328 literal/ADR loads** (~45 KB of code). It is a triage tool,
  not a decompiler:
  - Thumb-1 inline jump tables are data but get partially disassembled as code,
    producing 6 fake "external calls" (`0x00830076`, `0x0160ba7a`, `0x0174a080`,
    `0x01f6e498`, `0x0172834a`, `0x0081ec84`). Ignore those unless a real call site
    confirms them.
  - Functions reached only via indirect/switched calls may be missing; adding
    prologue scans or switching to Ghidra (recommended) will improve this.
  - Many debug format strings have **no literal reference** (dead/log-disabled
    strings or table-indexed). Do not infer code absence from string absence alone;
    confirm with numeric/event analysis (as done below).
  - ASCII keyword scans over state bytes can hit accidental `LE`/`ble` substrings
    (e.g. "Wireless Keyboard" contains "le…Keyboard"); treat regex hits on long
    strings as false positives unless they stand alone.

### Phase 1 — Micro BLE/LE stack triage

Method: function/call-graph triage with `tools/disasm.py`, literal-load analysis,
event-switch decoding, and cross-checks against sibling images. No decompiler was
available on this host.

**Boot / main flow (solid):**
- Entry `0x01018200`: `ldr r0,=0x2FF00; mov sp,r0; bl 0x01018364; ldr r0,=0x010261B1; bx r0`.
- `0x01018364`: C-runtime/init loop over a table of init records starting near
  `0x0102AA8C`, calls each function pointer, then falls into runtime helpers.
- Main is `0x010261B0` (reached through the literal at `0x0101820C`). It does
  one-time init calls (`0x0101C96C`, `0x01025C8C(0x016E3600)`, `0x010207F4`,
  `0x0101B638`, `0x01026314`, `0x01021748`, `0x01023354`) and then **loops forever
  calling `0x0101986C`**.

**App event loop `0x0101986C` (solid):**
- Pulls the next event code via `0x01018C70` (queue/state at `0x01020F94`).
- **Case `0xB0`** (matches `HCI_EVENT_BLE_HID_CONNECT` by name/number): path
  `0x01019B66` → `0x01019CA0` (drains a small byte payload via `0x0101C6B8`) →
  `0x01025FD8` → copies state `0x02017A` to `0x02017B`, sets `0x02017A = 2` →
  calls **`0x0101CD6C(2)`** ("Handle_HidConnectStateCallback").
- Other event codes `0xB1..0xBF` have jump-table handlers (the table bytes are
  what the Capstone linear walk misdecodes); `0xB1` corresponds to
  `HCI_EVENT_BLE_ENC_INFO` by name. The exact case→target map for every code is
  still to be tabulated in Ghidra.

**HID connect callback `0x0101CD6C` (solid structure):**
- Takes `r0 = state`; only called from `0x0101986C`.
- If `state == 3`: calls `0x0101F674`, checks `0x0101AA94`, `0x01020B1C`,
  `0x01023C68`, `0x0101FCE0`, `0x0101F654`, timer `0x010248E8`, `0x01025F14`,
  and logs via `0x01023B4C` (the logger takes file-name/line/format pointers).
- Else (including the `state = 2` BLE-connect path): `0x01020264`, `0x010202D8`,
  checks `[0x020179] == 3`, calls `0x01018B1C`, otherwise `0x01023184`,
  `0x01020A9C(2)`, `0x01020CE0`, `0x010248E8`, stores tick at `0x020158`.
  This is app-level connection state / LED / timer logic, not GATT/ATT
  attribute handling.

**`Create_BtConnection` wrapper `0x0101ADFC` (solid):**
- Sets byte `[0x02017A] = 1`, calls `0x01023184`, checks `[0x0201AF]`, calls
  `0x0101F66C` / `0x0101F674`, logs "Create_BtConnection" via `0x01023B4C`, and
  sets bit `0x80` in `[0x0201D4]`. Called from `0x0101E0D0` and `0x01025F14`.
  (The other logged names `Reconnect_timer_handler` at `0x010202B0` and
  `Handle_HidConnectStateCallback` at `0x0101CD6C` are easy anchors for Ghidra.)

**Radio/event protocol `0x01018E0C` (strong evidence, verify in Ghidra):**
- Called from `0x01018D2C` (which polls `0x0101F3FC` and then runs the event
  handler). It reads a packet from buffer/queue at `0x020025` (via `0x0101EFC8`)
  and switches on **byte `[1]`** as the event code.
- Event codes handled include: `0x10, 0x11, 0x14, 0x29, 0x2C, 0x2D, 0x2E, 0x2F,
  0x30, 0x31, 0x32, 0x33, 0x39, 0x3A, 0x3B`, the vendor range **`0xB0, 0xB1,
  0xB2, 0xB3..0xBF`** (jump-table dispatch).
- **Not handled: `0x3E` (HCI LE Meta event) and the core BTstack HCI event codes
  (`0x05` Disconnection Complete, `0x0E` Command Complete, `0x0F` Command Status,
  `0x13` Number Of Completed Packets).** This is not a standard BTstack `hci.c`
  host event loop; it is a vendor high-level event protocol from a radio
  coprocessor. The only literal-load/instruction constants near the switch are
  small event codes, not HCI LE commands.
- `0x01018E0C` also contains large debug-logging paths for HCI-like command names
  (`HCI_CMD_SET_SDP_SERVICE`, `HCI_CMD_RESET_FEATURES`, `HCI_CMD_SET_BT_SNIFF`,
  `HCI_CMD_WAKEUP_NS_CMD`, `HCI_CMD_BT_DISCONNECT`, `HCI_EVENT_BT_BASEBAND_CONNECT`)
  — these name *vendor* radio commands/events, not raw ACL/HCI packets.
- Initial literal-value sweep for LE HCI opcodes (`0x2006..0x204B`, advertising
  params/data/enable, create connection, etc.) in literal pools found **none**.

**Known SRAM/global anchors (from literal analysis):**
- Stack top `0x0002FF00`; main globals start at `0x00020000`.
- Packet/queue buffers: `0x02000C`, `0x020010`, `0x020025`, `0x020029`.
- App event queue/state: `0x020F94`; state bytes `0x020179`, `0x02017A`,
  `0x02017B` (app connection state), `0x0201AF`, `0x0201D4`, `0x020158`,
  `0x02015F`, `0x020039`; model flag checked against `0x20210624` in main init
  (looks like an OTP/ID-style constant compare).
- Peripheral MMIO literals: `0x0C4FE0` (often with `[... #3]`/`[... #0xf]`),
  `0x0F8520`, `0x0F8540`, `0x0F6020`, `0x0F8700`; SD/config region `0x000F0143`
  appears in startup table data.

**Conclusion for Phase 1:**
- 8BitDo Micro host firmware is a bare-metal event-driven app (main loop
  `0x010261B0` → `0x0101986C`) on a YiChip YCM1310 (ARM Thumb), with a Classic
  BTstack-derived stack.
- There is **no evidence of a host-side ATT/GATT/SMP/HOGP server**. BLE
  connections are handled by the radio coprocessor, which reports high-level
  vendor events (`0xB0` BLE HID connect, `0xB1` BLE ENC info, `0xB2` likely
  disconnect, …) and accepts vendor commands. The host app's BLE role is
  connection state machine + LED/timers/wake behavior.
- The `.dat` contains only the host-MCU image (`0x01018000`). **Adding a real
  HOGP/GATT server would require radio-coprocessor firmware changes unless the
  radio already exposes a BLE HID keyboard profile that can be selected by host
  commands.** That is the critical unknown for the custom-firmware goal.
- Next questions for Ghidra (Phase 3+): decode the radio command send path
  (host→radio frames, likely around `0x01018A54`/`0x01018A76` bit helpers,
  `0x01019F3C`-style frame builders, `0x01020A62` validation, and the queue at
  `0x020010`/`0x02000C`), enumerate all command opcodes/channels used by
  Micro and siblings (especially any "BLE HID/keyboard/advertise/connect" op),
  and find how `0xB0` is generated/consumed.

### Phase 2 — Sibling firmware scan

**Downloads:** downloaded all 66 latest-per-type builds from the API into
`siblings/` (7.8 MB total). Header table saved as `siblings/headers.tsv`
(filename, size, header_version, addr, payload_len, pid, first 16 hex of
SHA-256). Notes:
- `type61_Retro_Keyboard.dat` and `type62_Retro_Keyboard_Receiver.dat` have
  `KNLT` at offset 8 (plaintext Telink OTA), as expected.
- Three images are multi-section: `type23_M30` (sec0 GD32, sec1 YiChip),
  `type30_Zero_2_gamepad` (sec0 GD32, sec1 YiChip), `type33_Pro_2` (sec0 GD32,
  sec1 YiChip).

**YiChip (`addr = 0x01018000`) images — all decrypted with `yichip`:**

| Type | Product | Header ver | PID | Plaintext len | Decrypted output |
|---|---|---|---|---|---|
| 37 | Pro2 Wired | 105 | `0x3010` | 73,728 | `siblings/dec/type37_Pro2_Wired.sec0.bin` |
| 41 | Ultimate | 111 | `0x6007` | 104,960 | `.../type41_Ultimate.sec0.bin` |
| 45 | Ultimate Wired | 108 | `0x3011` | 68,608 | `.../type45_Ultimate_Wired.sec0.bin` |
| 46 | Lite SE | 107 | `0x5111` | 81,408 | `.../type46_Lite_SE.sec0.bin` |
| 47 | Lite 2 | 106 | `0x5112` | 81,408 | `.../type47_Lite_2.sec0.bin` |
| 60 | Micro (ref) | 105 | `0x9020` | 77,824 | `micro-1.05.yichip.bin` |
| 66 | Ultimate C Bluetooth | 107 | `0x3018` | 84,992 | `.../type66_Ultimate_C_Bluetooth.sec0.bin` |

Additional YiChip second sections (all decrypted, entropy ≈ 6.68–6.74):
`type23_M30.sec1` (71,168 B), `type30_Zero_2_gamepad.sec1` (73,216 B),
`type33_Pro_2.sec1` (128,512 B). The first (GD32 `0x08003400`) sections of those
devices were decrypted with the `gd32` cipher as well; several older GD32 images
also decode to entropy ≈ 6.7–6.9 and contain BTstack strings (`l2cap`, SDP,
`BTSTACK_EVENT_DISCOVERABLE_ENABLED`, `IO Capability Request …`), confirming the
`gd32` cipher coverage for that family.

**Keyword / UUID scan of every successfully decrypted section** (Micro included)
for: `gatt`, `att_`, `smp`, `l2cap`, `hci_le`, `hogp`, `report map`, `report_map`,
`protocol mode`, `boot keyboard`, `0x1812`, plus raw UUID bytes for `0x1812`
(HID), `0x2A4A–0x2A4E` (HID Information/Report Map/Control Point/Report/Protocol
Mode) and `0x2902` (CCCD); also free-text scan of strings containing
BLE/GATT/HOGP/keyboard.

Result:
- **No decrypted image contains `gatt`, `att_`, `hogp`, `report map`, `protocol
  mode`, `boot keyboard`, `hci_le`, or `0x1812` text, nor a meaningful cluster of
  HID GATT UUID literals.** No product has a visible host-side HOGP keyboard
  profile to port.
- YiChip images (including Micro) contain **no `l2cap` string**; some GD32 images
  do (`type09`, `type13–18`, `type24–28`, `type31`, `type53`, etc.), alongside
  Classic pairing strings. The `l2cap` hits are Classic L2CAP in older BTstack.
- The earlier "`kbd_ble`" hit is a **false positive**: the regex matched
  "Wireless Keyboard"/"Enable…Keyboard" substrings. The actual keyboard strings
  are Classic HID names (`BT3.0 Keyboard`, `BT4.2 Keyboard`, Broadcom PnP
  keyboard) and the Classic SDP log (`keyboard BT_SetSDP_SERVICE …`).
- Products sharing the Micro's exact codebase/strings (Lite SE 46, Lite 2 47,
  Ultimate C Bluetooth 66, Ultimate 41, plus M30/Zero 2/Pro 2 second sections)
  are the most useful reference set for radio-protocol comparison. They contain
  extra BLE-related debug strings that Micro v1.05 lacks (`received %d bytes ble
  infon`, `HCI_EVENT_BT_BASEBAND_CONNECT enable_wakeup_ns_flag %d`), so their
  BLE-related routines may be larger/richer than Micro's and are good places to
  see how the radio is driven.
- Raw-string scan of plaintext `type61_Retro_Keyboard.dat` shows only Telink
  product strings (different SoC/instruction set; not directly portable).

**Phase 2 conclusion:** there is no ready-made BLE keyboard/HOGP implementation in
the 8BitDo API catalogue to transplant. The project remains feasible only if the
radio coprocessor already supports a BLE HID/HOGP keyboard role that host
commands can activate (or if radio-side firmware can somehow be updated, which is
not in the `.dat` container). That shrinks the likely effort toward "reverse the
radio command protocol and find/construct the right op sequence" rather than
"write a GATT server on the host MCU".

### Suggested immediate next actions on the PC (with Ghidra)

1. Import `micro-1.05.yichip.bin` as raw ARM Thumb LE, base `0x01018000`; run
   auto-analysis; rename the functions/addresses listed in Phase 1.
2. Enumerate all radio command/response structures: start from `0x01018E0C`,
   `0x01018D2C`, `0x0101986C`, `0x0101EFC8`, `0x01020A62`, `0x0101F314`, and
   the `0x0101xxxx` handlers that read/write `0x020025`/`0x020010`.
3. Decompile `0x0101CD6C`, `0x01019CA0`, `0x0101986C`, then compare the same
   addresses/functions across Lite 2 / Lite SE / Ultimate C Bluetooth / Ultimate
   (align with string references or function signatures) to find BLE-related ops
   present in siblings but unused/absent in Micro.
4. Search every YiChip sibling for the command opcode that triggers a BLE HID
   keyboard role if one exists; test on hardware via a modified host command only
   after confirming official-image flashing works.
5. Only if the radio has no HOGP role: investigate whether radio firmware can be
   updated separately (USB bootloader commands, vendor updater captures) — this is
   outside the current `.dat`-only scope.

---

## 14. Phase 3 execution results — Ghidra decompilation, radio protocol & BLE flow (added 2026-12-21, PC session)

All VAs below are for `micro-1.05.yichip.bin`, base `0x01018000` (file offset = VA − `0x01018000`). RAM is at `0x020000..0x02FFFF`.

### 14.1 Tooling (now working on the PC)

- **Ghidra 12.2** at `/opt/ghidra`, run headless with **Java 25**
  (`JAVA_HOME=/usr/lib/jvm/java-25-openjdk`; the default `java` on the host is 21,
  which Ghidra 12.2 rejects).
- Reusable scripts added under `tools/`:
  - `tools/ghidra_scripts/DecompileList.java` — decompiles all functions or a
    list of VAs to `DECOMP_OUT` / stdout.
  - `tools/ghidra_scripts/SetThumbContext.java` — pre-analysis script to set
    `TMode=1` over the image.
  - `tools/ghidra_scripts/CreateFuncsFromList.java` — creates/disassembles
    functions from a VA list. **Needed** because Ghidra's auto-analysis misses
    ~600 Thumb functions that are only reached through inline Thumb-1 switch
    tables (`__gnu_thumb1_case_uqi` and PC-relative halfword tables).
  - `tools/ghidra_analyze.sh` — import + decompile helper.
  - `tools/litdump.py` — annotated disassembly with resolved literal pools and
    data blobs.
  - `tools/decode_thumb1_switch.py` — decodes the two inline Thumb-1 jump-table
    forms.
- v1.05 decompilation result: **1,081 functions / ~42k decompiled lines** after
  adding the missed function starts (native Ghidra discovery only found 476).
  The temporary decompilation is in `/tmp/opencode/all105c.c` on this host
  (regenerate with `tools/ghidra_scripts`); do not redistribute it.
- `python3-capstone` 5.0.7 and `python3-pyghidra` 3.2.0 are installed on the host.

### 14.2 Radio IPC protocol (confirmed from decompiled wrappers + writers/readers)

The host MCU talks to the radio coprocessor through a shared-memory ring at
`0x000c0000`, managed by state structs at `0x020034` (write side) and
`0x020030` (read side). A separate 64-bit channel/pending bitfield lives at
`0x020010`.

**Framing:**
- **Host → radio command frame:** starts with type byte `0x01`, then opcode,
  then a length field, then payload.
  - Normal form (written by `FUN_0101f148` via `FUN_01020a14`, used by almost
    all wrappers): `[01][opcode][len_lo] + payload(len)` — 3-byte header.
  - Long form (written by `FUN_0101f230` via `FUN_01020a62`, used only by
    wrappers `0xa0` and `0xb0`): `[01][opcode][len_lo][len_hi] + payload(len)` —
    4-byte header.
- **Radio → host event frame:** `[02][event][len_lo] + payload(len)`, read by
  `FUN_0101efc8` and parsed by dispatcher `FUN_01018e0c`.
- **Channel/claim protocol:** every synchronous wrapper calls
  `FUN_01018a54(0x020010, channel)` to clear a bit, builds the frame, enqueues
  it, then polls `FUN_01018a76(0x020010, channel)` in a 500 ms timeout loop.
  Radio events that complete async commands call `FUN_01018aa4(0x020010, bit)`
  to set the corresponding bit. The second argument to `FUN_01018a54` is the
  **channel/bit index**, independent of the opcode byte.
- `FUN_01013d0` / `FUN_010213dc` are the tick/timeout helpers used by the poll
  loops.

### 14.3 Complete Micro v1.05 radio command table

VA = wrapper function; `ch` = bitfield channel (arg to `FUN_01018a54`);
frame `3` = 3-byte header, `4` = 4-byte header.

| Opcode | ch | Frame | Wrapper VA | Payload | Role / evidence |
|---|---|---|---|---|---|
| `0x00` | `0x00` | 3 | `0x0101a0c8` | 6 B ptr | **SetBtAddr** (Classic address; 80NA `0x101ac80` identical wrapper, logs `SetBtAddr_suc` / `SetVisibility sucess`) |
| `0x01` | `0x01` | 3 | `0x01019fc8` | 6 B ptr | **SetBleAddr** (80NA `0x101ab6c` identical wrapper, string `BT_SetBleAddr_suc`) |
| `0x02` | `0x02` | 3 | `0x0101a388` | 1 B | **radio_cfg** (80NA `0x101af70`: bit0 = arg1==1, bit1 = arg2==1, bit2 = arg3==1. **Micro's compiled wrapper overwrites args 2/3 with 1 and only uses arg0==1 for bit0 → it can only emit `0x06` or `0x07`**; callers still pass 3 args, so the init `(0,1,0)` vs `(0,0,0)` distinction is lost in v1.05) |
| `0x03` | `0x03` | 3 | `0x0101a11c` | var (0x1f) | **SetBtName** (called from `FUN_01020318` with 31-byte name; logs `SetbtName_suc/fail`) |
| `0x04` | `0x04` | 3 | `0x0101a074` | var (0x0e) | **SetBleName** (80NA `0x101ac24` identical wrapper; Micro init sends 14-byte block from `0x0102a3fc` = `"80EL"` + zero padding) |
| `0x05` | `0x05` | 3 | `0x01019e6c` | var (≤255) | Raw/user data send; called by app event `0x07` handler (`FUN_0101986c` → `0x010198be` → `FUN_01019e6c(payload,len)`) |
| `0x09` | `0x06` | 3 | `0x01019d58` | len 2..255 | Packet send used by `FUN_0101a6cc` (prefixes 2 bytes read from RAM at `DAT_0101a70c` + caller data; a slow-data/UART-style channel) |
| `0x0c` | `0x08` | 3 | `0x0101a2d8` | 1 B | **SetVisibility** (80NA `0x101aeb8` wrapper opcode 0x0c; init sends 1) |
| `0x11` | `0x0b` | 3 | `0x01018b1c` | none | **Switch 1 wake/connect primitive** (80NA `0x010191f0`; `op 0x11 / ch 0x0b`; called from `FUN_0101cd6c(2)` when `*0x020179 == 3`, from `FUN_0101b650`, `FUN_01025b24`, `FUN_01026cd0`, and app event `0xb9`) |
| `0x12` | `0x0c` | 3 | `0x01018ac8` | none | Query/keepalive command used during radio init (`FUN_0101fc20`) |
| `0x15` | `0x1d` | 3 | `0x0101a1d8` | 3 B | Mode-dependent 3-byte setting (likely BT Class of Device / appearance). Init sends from `0x02064a`, except keyboard mode (mode==2) sends from `0x02064d`; 80NA wrapper `0x101ada4` identical (payload from RAM `0x20556`) |
| `0x26` | `0x0d` | 3 | `0x0101a284` | var (0xaa) | **Send config page**: init reads `0xaa` bytes from flash `0x0107f000` into RAM `0x021f48` and sends them |
| `0x28` | `0x10` | 3 | `0x01018b70` | 1 B | HID info/handshake reply; app event `0x0e` calls it with payload `0x00`; 80NA `0x1019270` identical wrapper |
| `0x39` | `0x36` | 3 | `0x0101a01c` | 2 B | Init sends `0x00c8` (200); likely timing/sniff parameter |
| `0x42` | `0x0e` | 3 | `0x0101a330` | 1 B | Init sends `0x02`; radio config/mode byte |
| `0x70` | `0x35` | 3 | `0x01019ecc` | var (0x24) | **Enable_WakeupNs / WakeUp_Switch packet** (80NA `0x101aa6c`, string `Enable_WakeupNs : `; Micro `FUN_010238e4` builds 36-byte `0xC0 0x12 + MAC(6) + digest(16) + ...` and calls this; called from app events `0xb9/0xba/0xbb/0xbf` via `FUN_01021674`) |
| `0x76` | `0x1f` | 3 | `0x01018c1c` | none | BLE identity/config step before `0x77`/`0x78` (80NA `0x1019328`) |
| `0x77` | `0x20` | 3 | `0x010189f0` | var (0x11) | Sends 17-byte blob from RAM `0x02065a`; returns u16; 80NA `0x1019094` identical |
| `0x78` | `0x20` | 3 | `0x0101898c` | var (0x14) | Sends 20-byte blob from RAM `0x02066b`; response u16 stored at `0x020648`; 80NA `0x101902c` identical; event `0x08` matches that u16 and handles the returned payload |
| `0x79` | `0x37` | 3 | `0x0101a22c` | 2 B | Init sends `0x0400`; likely timing/interval parameter |
| `0xa0` | `0x32` | 4 | `0x01019f3c` | var (≤0x229) | **BT_SetSDP_SERVICE** — logs `BT_SetSDP_SERVICE SysTick_IsTimeOut`; mode-specific Classic SDP records |
| `0xa1` | `0x33` | 3 | `0x01019ce4` | var (8) | **BT_ResetFeatrues** — payload 8 bytes from image tables (`0x0102a38b` / `0x0102a393` etc.) |
| `0xa2` | `0x34` | 3 | `0x0101a174` | 3 B | Post-SDP mode config; init sends `00 00 00` except GAMEPAD_J sends `01 18 00` |
| `0xb0` | `0x05` | 4 | `0x01019e3c` | var | **HID input report TX** (long) via `FUN_010260f4`; main wireless report path. Called from `FUN_0101f7dc` (all modes, incl. keyboard mode 2), `FUN_01020de0`, `FUN_01020054`, `FUN_01020a3e`, `FUN_0102641c`; supports >255-byte payload |
| `0xb1` | `0x2c` | 3 | `0x01018bc8` | var (0x18) | **Set BLE pairing/ENC info**: `FUN_01023b4c` reads NV record `+6` (peer MAC 6 B) and `+0xc` (16 B LTK) and sends `MAC(6) + key(16) + 0x12c0` (0x18 B) |
| `0xb2` | `0x05` | 3 | `0x01019db8` | len 1..255 | **BT_SendHidControlData** — logs `BT_SendHidControlData : `; `FUN_0101edea` prepends report/control byte and sends via this |

Notes:
- `FUN_01019e3c` (0xb0) is 4-byte-header only because its payload can exceed 255 bytes; `0x19f3c` (0xa0) likewise for SDP records (up to 0x229).
- The receive dispatcher also calls `FUN_01020934` to copy forwarded frames into the app event queue at `0x020f94`; the main loop reads them via `FUN_01018c70` (pop) and `FUN_01019ca0` (read payload) / `FUN_0101ca0` (variant).

### 14.4 Radio → host event dispatch & app event loop

**Dispatcher `FUN_01018e0c`** (reads radio frames from ring; switch on byte 1):
- Handles/logs/forwards event codes: `0x10, 0x11, 0x14, 0x29, 0x2c, 0x2d, 0x2e, 0x2f, 0x30, 0x31, 0x32, 0x33, 0x39, 0x3a, 0x3b`, vendor `0xb0..0xbf` (jump table).
- `0x3a`: if byte at `FUN_010182dc(0x020029)` == 0 sets bit `0x28` in `0x020024`.
- `0x3b`: if that byte is 3 or 4 sets bit `0x29`.
- `0xb0/0xb1/0xb2/0xb6/0xb9/0xba/0xbb/0xbf`: forwarded into the app queue (header + payload).
- `0xb3`: logs `HCI_EVENT_BLE_HID_CONNECT` only (`FUN_0101fece` is a no-op log stub) — not forwarded, no state change.
- `0xb4`: logs `HCI_EVENT_BLE_ENC_INFO` only — not forwarded.
- `0x39/0x31/0xb5/0xb7/0xb8` etc. are consumed/logged via `hci_bt.opcode ...` paths (logs disabled in v1.05).
- `FUN_01018c70` has a special check: popped events `0,2,3,5,0x2c,0x2d,0x34,0x36,0x10` log `TempOpcode %d SkipData(3)` and skip 3 bytes.

**App event loop `FUN_0101986c`** (two inline jump tables: table at `0x0101988c` for events `< 0xb0`, index `event+1`; table at `0x010198ac` for events `0xb1+`):

| Event | Handler (code addr) | Behaviour |
|---|---|---|
| `0x00,0x01,0x04,0x06,0x09..0x0c,0x0f,0x12,0x13,0x15` | `0x01019a72` / `0x01019c64` path | drain payload only |
| `0x02` | `0x01019a70` → `0x01019af6` | drain; sets `*0x020682 = 2`; calls `FUN_0101cca4`, `FUN_0102443c` |
| `0x03` | `0x01019a6e` → `0x01019b10` | drain; maybe-reconnect checks; if state `0x02017a == 2` clears `*0x020654`; calls `FUN_0101cd6c(3)` (disconnect); if `FUN_0101f654()` calls `FUN_0101b904(0)` |
| `0x05` | `0x01019a6c` → `0x01019b52` | drain; sets `*0x020682 = 3`; `FUN_0101cca4` |
| `0x07` | `0x010198be` | drain; forwards payload via opcode `0x05` (`FUN_01019e6c`) |
| `0x08` | `0x010198ec` | drain; reads u16 at payload+2, if == `*(u16*)0x020648` (from opcode `0x78`) handles response (`payload[4]==4` → `FUN_010255fc`), `FUN_01023c88` |
| `0x0d` | `0x01019a6a` → `0x01019bc4` | drain; writes payload to config flash via `FUN_01020680` (`0xaa` B to `0x0107f000`) |
| `0x0e` | `0x01019a68` → `0x01019be4` | drain; calls opcode `0x28` with `0` (`FUN_01018b70`) — HID info handshake |
| `0x10` | `0x01019a66` → `0x01019c06` | drain only |
| `0x11` | `0x01019a64` → `0x01019c04` | no-op |
| `0x14` | `0x01019a62` → `0x01019c20` | drain; if len==2 compares u16 to `1,0x80,0x101,0x180` (no visible effect; placeholder/debug) |
| `0xb0` | `0x01019b66` | drain; `FUN_01025fd8` (resets HID report state: writes `a1 30 00 00 80 80 9e` etc.); `*0x02017b = *0x02017a`; `*0x02017a = 2`; `FUN_0101cd6c(2)` (HID connected) |
| `0xb1` | `0x010199d6` | decrements `*0x020650`; drain; if `FUN_0101f674()!=0` → `FUN_0101b626(0)`; else check wake flag/timer and maybe `FUN_01025f14(0)` / `FUN_0101b904(0)` |
| `0xb2` | `0x01019936` | drain; dispatch payload by `*0x0201ac` via `FUN_0101ef78(payload,len,2)`: mode 0 → `FUN_01020ef0`, mode 1 → `FUN_0101b43c`, mode 5 → `FUN_01023a48`; **mode 2 (keyboard) has no branch** |
| `0xb3,0xb4` | default drain | (dispatcher normally does not forward these) |
| `0xb5` | `0x01019a36` | drain 0x1c bytes → `FUN_0102069c`: save pairing record to NV; checks record bytes 0..2 == `D8 17 E4` (8BitDo OUI) and sets flag |
| `0xb6` | `0x01019b86` (via `0x01019a7a`) | `*0x02017b = *0x02017a`; `*0x02017a = 3`; `FUN_0101cd6c(3)`; maybe `FUN_0101b904(0)` |
| `0xb7` | `0x01019a84` | `*0x02017b = *0x02017a`; `*0x02017a = 2`; `*0x0201d4 = 0`; drain up to 128 B. No callback call in Micro v1.05 (newer siblings log `received %d bytes ble infon` here) |
| `0xb8` | `0x01019a76` → `0x01019aae` | drain; u16 at payload+4 (endian: byte4 | byte5<<8) × `0x271`(625) / 1000 = ms; store at `0x020680`; `FUN_0101cc60(ms+5)` (timer) |
| `0xb9,0xba,0xbb,0xbf` | `0x01019998`, `0x01019978`, `0x01019988`, `0x01019952` | drain then `FUN_01021674`: read NV pairing record, compare stored MAC, `FUN_0101a388(0,0)` (radio_cfg), `FUN_010238e4(mac,key)` → builds WakeUp_Switch packet `C0 12 MAC6 digest16`, sends opcode `0x70` (Enable_WakeupNs); `0xb9` additionally handles wake flag `*0x02067f` and increments `*0x020650` |
| `0xbc,0xbd,0xbe` | default drain | ignored |

### 14.5 Connection state callback `FUN_0101cd6c(state)` and BLE flow

- `state == 2` (entered from events `0xb0`, and in newer siblings `0xb7`):
  - `FUN_01020264()`, `FUN_010202d8()` (timer cleanup)
  - if `*0x020179 == 3` and `*0x0201af == 0` → sends opcode **`0x11`** (`FUN_01018b1c`, Switch 1 wake primitive)
  - else → `FUN_01023184()`, `FUN_01020a9c(2)`, `FUN_01020ce0()`, stores tick at `0x020158`.
- `state == 3` (entered from event `0xb6` and event `0x03`):
  - if `FUN_0101f674() != 0` → `FUN_0101b626(0)` → `FUN_0101a388(0,0)` (radio_cfg)
  - else: if `FUN_0101aa94()` → `FUN_01020b1c()`, `FUN_01023c68()`; `FUN_0101fce0()`; if `FUN_0101f654()==0` then reconnect timer `FUN_01025f14(0)` / log `Handle_HidConnectStateCallback` / `FUN_0101fff4()`; else `FUN_0101b904(0)` → `FUN_0101a388(1,1,0)` (radio_cfg bit0 set).
- **BLE identity init** (`FUN_0101a710`, called from init chain `FUN_0101a8b8` → `FUN_0101a8d0`):
  1. Copies 16-byte factory block at `0x0102a3fc` (`"80EL\0..."`) → sends `0x04` **SetBleName** with 14 bytes.
  2. Builds 6-byte address via `FUN_0101c81c` (reads 6 bytes from flash config/token 2 via `FUN_0102632c`, XOR-folds them, forces bytes 3..5 = `D8 17 E4`; mode-specific fold: mode 2 inverts byte 2, mode 0 mixes bytes 0/1, mode 4/5 mix differently).
  3. `0x01` **SetBleAddr** with that 6-byte address.
  4. `FUN_0101e15c`-like helper `FUN_0101c808` = `FUN_0101c81c(&addr, *0x0201ac)` again, then `0x00` **SetBtAddr** with it.
  5. `0x0c` **SetVisibility(1)**.
  6. `0x15` with 3-byte RAM blob at `0x02064a` (keyboard mode uses `0x02064d`).
  7. `0x39(200)`, `0x79(0x400)`.
  8. `FUN_01020318(*0x0201ac)` mode setup (Classic SDP records):
     - mode 0 = `SWITCH_PRO_M`: SDP record at RAM `0x020370`, len `0x229`; no reset features; `0xa2(0,0,0)`.
     - mode 1 = `GAMEPAD_J_M`: SDP blob `0x01029991`, len `0x1fb`; `0xa1(*,8)`; `0xa2(1,0x18,0)`.
     - mode 2 = **keyboard**: SDP blob `0x0102a13f`, len `0x1fd` (log `keyboard BT_SetSDP_SERVICE sucess sdp len %d`); `0xa1(*,8)`; `0xa2(0,0,0)`.
     - mode 4 = `MAC_M`: SDP blob `0x01029e64`, len `0x22b`; `0xa1(*,8)`; `0xa2(0,0,0)`.
     - mode 5 = `XINPUT_M`: SDP blob `0x01029b8b`, len `0x229`; `0xa1(*,8)`; `0xa2(0,0,0)`.
     - Common: `0x03` **SetBtName** with 31-byte name buffer at stack.
  9. Reads `0xaa` bytes from flash `0x0107f000` to RAM `0x021f48`; `0x26` sends it to radio.
  10. `0x02` radio_cfg: if `*0x0201af != 0` calls `(0,1,0)` else `(0,0,0)` (compiled wrapper emits 6 vs 7 — bit0 toggled only in Micro).
  11. `0x76`, `0x77(RAM 0x02065a, 0x11)`, `0x78(RAM 0x02066b, 0x14)`; result u16 → `0x020648`; `0x42(2)`.
  12. `FUN_0101a900()` starts timer `0x0101a91c/20`.
- **BLE pairing record flow:**
  - Event `0xb5` delivers 0x1c bytes = `[local BLE addr 6][peer MAC 6][LTK/digest 16]` (verified by `FUN_0102069c` 0x1c save + OUI check on bytes 0..2 and `FUN_01023b4c` reading `+6` as peer MAC and `+0xc` as 16-byte key).
  - Host stores per-mode record in NV flash (`0x0107f000` config region; helper `FUN_010262e8`/`FUN_010243ac`). On connection setup (`FUN_01023b4c`, called from `FUN_0101adfc` `Create_BtConnection` path and `FUN_01025f14(1)`), host sends `0xb1` with `peer MAC(6) + key(16) + 0x12c0`.
  - NV record layout used by host at RAM `0x021ef4` (mode index × `0x1c`): `+0..5` local addr, `+6..0xb` peer MAC, `+0xc..0x1b` 16-byte key. `FUN_0102069c` copies the 0x1c-byte event record into a 0x54-byte NV page buffer at offset `mode*0x1c`, then checks record bytes `0..2` == `D8 17 E4` (8BitDo OUI) and sets the flag at `0x020728`.

### 14.6 Keyboard mode assets & HID report path

- Classic keyboard SDP record/blob: VA **`0x0102a13f`**, length **`0x1fd`** (file offset `0x1213f`). It starts with standard SDP/HID record bytes (`04 00 11 01 ...`) and contains a **complete standard keyboard HID report descriptor** at blob offset `0xd7` = VA **`0x0102a216`** (file offset `0x12216`):
  ```
  05 01 09 06 a1 01 85 01 05 07 19 e0 29 e7 15 00 25 01 75 01 95 08 81 02
  95 01 75 08 81 03 95 05 75 01 05 08 19 01 29 05 91 02 95 01 75 03 91 03
  95 06 75 08 15 00 26 ff 00 05 07 19 00 29 ff 81 00 c0 ...
  ```
  followed by consumer-control (`05 0c ...`) and system-control (`05 01 09 80 ...`) report descriptors (report ID 4 etc). This descriptor can be reused as the HOGP Report Map if the radio side can be made to expose a BLE HID service.
- **Input-report path (all modes, including keyboard):** `FUN_0101f7dc` is the per-poll HID report builder. It reads:
  - `*0x0201ac` = product mode (`0` = SWITCH_PRO_M, `1` = GAMEPAD_J_M, `2` = keyboard, `4` = MAC_M, `5` = XINPUT_M)
  - `*0x02017a` = connection state (`2` = connected, set by events `0xb0`/`0xb7`; `3` = disconnected, set by events `0xb6`/`0x03`)
  - `*0x0201af` = wake/USB-ish flag; when mode != 2 and this is 0, joystick axes are transformed by `FUN_0101abec`.
  - In keyboard mode with connected state, it builds the 10-byte keyboard HID report via **`FUN_0101e89c`** using button→keycode table `DAT_0101e9d8` (each of 16 button bits maps to up to 4 key usages; modifier bits `0xE0..0xE7` set the modifier byte; the report starts with `0xA1 0x01` prefix when `param_5 == 2`, then modifier/0/keycode array). The report is sent to the radio with **opcode `0xb0`** (`FUN_010260f4`). If `*0x020658 != 0` it instead builds an 11-byte gamepad-format report via `FUN_0101e25c` and also sends it with `0xb0`.
  - The USB-wired report path is separate: `FUN_0101b914`/`FUN_0101b938` → `FUN_0101b024` queues to endpoint-like handles `0x81`/`0x82`.
- **HID control-data path:** `FUN_0101edea` → opcode `0xb2` (`BT_SendHidControlData`) with a 0x40-byte report buffer `[report/control byte][payload...]`; callers `FUN_0101ed74`, `FUN_0101ed9c`, `FUN_0101edce`, `FUN_0101ee24` (used to reply/respond to host HID control requests on modes 0/1/4/5; `FUN_010188d2`/`FUN_01018940` handle received event `0xb2` payloads).
- **No host-side GATT/ATT/SMP/HOGP code exists**; all BLE protocol work is in the radio coprocessor. The host only configures BLE identity/advertising and exchanges BLE bond info. The keyboard report builder is already present and transport-agnostic at the `0xb0` radio-command boundary — if the radio has a BLE HOGP role, the host already sends keyboard reports through its normal HID report command.

### 14.6.1 Initialized RAM defaults & BLE UUID blobs (decompressed from image)

The startup table at `0x0102aa8c` has two init records:
1. `0x0102aaac` → RAM `0x020000`, decompressed length `0x794` by the custom RLE/LZ routine at `0x010183ca` (Thumb decompressor: 3-bit literal length with 0=extra byte, 4-bit back-reference length with 0=extra byte, bit 3 = copy/zero flag, copy length = `back_len + 2`, copy offset byte).
2. `0x0102ae50` → RAM `0x020794`, zero-filled length `0x244c` (`FUN_01023d22`).

Useful initial values recovered from the decompressed RAM image:
- `0x0201ac` = `0x06` initial mode byte (runtime modes handled are 0/1/2/4/5; 6 is the unset/default value before mode selection).
- `0x020179` = `0x00`, `0x02017a` = `0x00`, `0x0201af` = `0x00`.
- `0x020648` (u16) = `0x002a` initial request/response id used by opcode `0x78` / event `0x08`.
- `0x02064a` = `08 25 00` → **Bluetooth Class of Device 0x002508 (Gamepad)**.
- `0x02064d` = `40 25 00` → **Bluetooth Class of Device 0x002540 (Keyboard)**. This proves opcode `0x15` is **SetClassOfDevice**, and keyboard mode switches the CoD to the keyboard value.
- `0x02065a` (17 B sent by opcode `0x77`) = `10` + 16-byte UUID `FB 34 9B 5F 80 00 00 80 00 10 00 00 10 FF 00 00` = **Bluetooth base UUID with 16-bit alias `0xFF10`** (`0000ff10-0000-1000-8000-00805f9b34fb`).
- `0x02066b` (20 B sent by opcode `0x78`) = `18 10` + 16-byte UUID `FB 34 9B 5F 80 00 00 80 00 10 00 00 13 FF 00 00` = **Bluetooth base UUID alias `0xFF13`** + trailing `01 00`. These look like 8BitDo vendor BLE service/characteristic UUID records for the radio, not HID-over-GATT UUIDs.
- Other strings/initial data in the same RAM block include the legacy product-name table (`Wireless Gamepad`, `Wireless Gamepad PnP Server`, `8Bitdo SF30 Pro`, etc.).

### 14.7 Sibling comparison (Ghidra decompilation of type41, t66, t46, t23m30)

- `siblings/dec/type41_Ultimate.sec0.bin` (Ultimate BT 80NA) is the **same 80NA firmware lineage** as the reference repo docs: functions sit at the documented fw111 addresses and match the same protocol:
  - `0x0101ab6c` = opcode `0x01` **SetBleAddr** (6 B; 80NA log `BT_SetBleAddr_suc`)
  - `0x0101ac24` = opcode `0x04` **SetBleName** (name + len)
  - `0x0101ac80` = opcode `0x00` **SetBtAddr** (6 B; logs `SetBtAddr_suc` / `SetVisibility sucess`)
  - `0x0101af70` = opcode `0x02` **radio_cfg** (bit0=arg1, bit1=arg2, bit2=arg3)
  - `0x010191f0` = opcode `0x11` **Switch 1 wake primitive**
  - `0x0101aa6c` = opcode `0x70` **Enable_WakeupNs**
  - `0x0101a978` = opcode `0xb2` **BT_SendHidControlData**
  - `0x0101ada4` = opcode `0x15` (3-byte config)
  - `0x0101a5d0` / `0x0101a6dc` = opcodes `0xb0` / `0xa0`
  - `0x01019328/0x01019094/0x0101902c` = opcodes `0x76/0x77/0x78`
  This confirms the Micro command mapping above (Micro's wrappers are the same SDK with recompiled addresses and a slightly different radio_cfg wrapper).
- Newer siblings (t66 Ultimate C BT, t46 Lite SE, t47 Lite 2, t23_M30 sec1) contain the **same command set** (plus no new BLE HID/GATT opcode); their only differences are extra debug/log strings: `received %d bytes ble infon` (events `0xb5`/`0xb7`/`0xb8` handlers), `HCI_EVENT_BT_BASEBAND_CONNECT enable_wakeup_ns_flag %d`, `HCI_EVENT_BT_HID_CONNECT`/`DISCONNECT`, `HCI_REQ_SET_REPORT`, and `IPC_GLOBAL_PAIR_FLAG` in t66. No product in the catalog has host-side GATT/HOGP or a BLE keyboard profile to port.

### 14.8 Phase 3 conclusion & next steps

1. **The host MCU cannot implement HOGP by itself** — no GATT/ATT/SMP code, only vendor commands to the radio. The only viable path for a BLE HID keyboard is if the radio coprocessor already has a BLE HID/HOGP role selectable/activated by the host commands (or radio firmware can be replaced/updated separately).
2. **Evidence the radio has a BLE peripheral stack with bonding:** BLE address/name/visibility configuration (`0x01/0x04/0x0c`), BLE advertising control (`0x02`), raw BLE wake packet (`0x70`), BLE bond record event `0xb5` and LTK restore command `0xb1`, and event names `HCI_EVENT_BLE_HID_CONNECT` / `HCI_EVENT_BLE_ENC_INFO` in the dispatcher. This is stronger than Phase 1 suggested, but those two named events are only logged by the host and never acted upon; there is still no host command that uploads a GATT database or HID report map.
3. **Cheapest next experiments (hardware, after verifying official re-flash recovery):**
   - Patch the host in keyboard mode (or a test mode) to force `radio_cfg`/advertising on and set a recognizable BLE name/address; scan with nRF Connect / BlueZ. Determine whether the radio advertises at all, with what AD structure, and whether a GATT HID service (`0x1812`, report map `0x2A4B`, etc.) appears. The keyboard SDP blob and report descriptor at `0x0102a216` are available for comparison/reuse.
   - Compare radio behavior after sending `0x15` with keyboard-mode bytes (`0x02064d`) vs gamepad bytes, and after `0x04` name / `0x01` address / `0x0c` visibility / `0x42(2)` init commands; the mode selection that might switch the radio's BLE profile is not exposed as a separate host "start BLE HID" command in v1.05.
   - Check whether any sibling radio responds to BLE HID/GATT commands not present in host wrappers (needs radio fuzzing or a newer vendor SDK/updater capture).
   - Concrete host-side experiment hooks: `FUN_0101b904(0)` sends `radio_cfg` payload `0x07` (bit0 set; the only toggle Micro's wrapper exposes), `FUN_0101b626(0)` sends payload `0x06`; `FUN_0101b1c()` sends the no-payload opcode `0x11` (Switch wake primitive); `FUN_010238e4(mac6,key16)` builds and sends the `WakeUp_Switch` packet via opcode `0x70`. Forcing/observing these in keyboard mode (mode byte `*0x0201ac == 2`) while scanning for BLE advertising/HID UUIDs is the shortest static-to-hardware test path.
4. **If the radio has no HOGP role:** the only remaining route is radio-side firmware RE/update (out of `.dat` scope; investigate vendor updater captures, bootloader commands, or SWD/UART pads). Host-only patching cannot create a BLE GATT HID service.
5. **Artifacts to reuse:** Micro command/wrapper table (§14.3), event handler map (§14.4), keyboard report descriptor (`0x0102a216`), 80NA reference binary `type41_Ultimate.sec0.bin` with named wrappers (§14.7), and Ghidra scripts under `tools/ghidra_scripts/`.

---

## 15. Windows updater RE — software jump-to-bootloader found (added 2026-12-21, hardware session)

`8BitDo_Firmware_Updater_Win.zip` was unpacked and analyzed. The updater is a
.NET executable (`8BitDo Firmware Updater.exe`, v2.51) with a native C++ helper
DLL (`8BitDoFirmwareUpdaterTools.dll`, hidapi-based). Its own logs in
`data/debugLog.txt` show the sequence:

```
send jump BOOT CMD vid: 2dc8 pid:9020 error
...
find boot device
Open_Hid \\?\hid#vid_2dc8&pid_3208 ...
StartUpdate
```

Findings:
- The updater **does try a software jump-to-boot command** before asking for a
  manual button combo (`jump boot device`, `SwitchMode to->boot`,
  `dinputBoot`, `DS4Boot`, then `find boot device`).
- `8BitDoFirmwareUpdaterTools.dll` uses hidapi (`hid_write`, `hid_read_timeout`).
- In the .NET IL (dumped with `monodis`), `DinputHid::DinputNewBoot(vid,pid)` is
  called for `Const::micro` = **0x9020** and `Const::microKeyboard` = **0x9021**
  (the user’s normal USB keyboard-mode PID). It:
  - takes the static 64-byte `changeDinput_CMD` (initialized to
    `81 05 00 51 02 00 00 ...`),
  - sets byte 4 to `0x40`,
  - calls `WriteHidAdvance(buf, 0x40)` five times.
  The native `WriteHidAdvance@8` copies `len` bytes into a zeroed 64-byte buffer
  and calls `hid_write(handle, buf, 0x40)`.
- Resulting 64-byte HID interrupt-OUT report:
  `81 05 00 51 40 00 00 ... 00` (59 zero bytes).
- The updater’s bootloader device is `VID 2DC8 PID 3208` with endpoints
  `0x01` OUT / `0x82` IN (seen in `updateLog.txt`: `UsbUpdateProcessV2`,
  `Open_Hid ... pid_3208`, erase/write/reset), matching the 80NA reference
  bootloader tool in `ref/8bitdo-ultimate-re/boot/boot_linux.c`.

A Linux implementation is provided at **`tools/jump_to_boot.py`**:
```bash
sudo python3 tools/jump_to_boot.py --vid 2dc8 --pid 9021   # keyboard mode
sudo python3 tools/jump_to_boot.py --vid 2dc8 --pid 9020   # Micro gamepad mode
```
It enumerates `/dev/hidraw*` via sysfs `HID_ID`, writes the 64-byte report five
times, then watches `lsusb` for the PID to change. `--dry-run` prints the report
without touching hardware.

Status: **viable but not yet hardware-verified.** The updater logs show the
software jump failing for at least one older device, so the physical button
combo from the 8BitDo Micro manual remains the fallback. Once the device
appears as `2dc8:3208`, use the existing HID bootloader protocol to flash and
verify official firmware before attempting modified images.

### 15.1 Update-mode button combination (from updater resources)

The updater's `S_Strings` methods used for gamepad type `0x3c` (both `Mirco`
PID 0x9020 and `MircoKeyboard` PID 0x9021) give the official manual procedure:

1. `HomeKEY()`: unplug USB first, then hold **HOME** for 3 seconds to turn the
   controller off.
2. `SN30Modkit1()`: hold **L + R + START** while turning the controller on;
   the LED will blink.
3. `zero23()`: connect to PC via USB cable.

So the boot/update combo is **L + R + START held while powering on** (after
powering off with HOME). If the Micro's central buttons are labeled differently,
the updater's HOME/START labels refer to the two small center buttons.

### 15.2 Hardware verification results (PC session)

- The user put the Micro into USB boot mode with the manual combo; `lsusb`
  showed `2dc8:3208` "8BitDo Boot".
- The C bootloader tool `ref/8bitdo-ultimate-re/boot/boot_linux.c` works on the
  Micro (compiled locally to `boot_linux`):
  - `identify`: identify response OK, version metadata `0x69` = v1.05.
  - `backup 0x20000`: full 128 KB flash read back; saved to
    `backups/micro-v105-stock-full.bin` (SHA-256 `26360e43…`).
  - `flashe firmware/micro-1.05-enc-body.bin micro-1.05.yichip.bin`: erase +
    write 77,824 encrypted bytes + readback verify 77,824/77,824 + reset all
    succeeded. After reset `lsusb` showed `2dc8:9021` (normal keyboard mode),
    confirming the full stock restore / recovery path.
- The Python software jump tool `tools/jump_to_boot.py` did **not** work on this
  hardware; the user asked not to fix it. Use the manual combo
  (power off with HOME, hold L+R+START while powering on, then USB) instead.

### 15.3 Linux BLE scan of diagnostic image — MAJOR RESULT (2026-12-21)

After flashing a diagnostic image (BLE name `8BDO-MICRO`, possibly also the
`radio_cfg=0x07` patch) and powering on wirelessly in keyboard mode, BlueZ on
Linux discovered the controller over **BLE**:
```
Device E4:17:D8:1D:2F:38 8BDO-MICRO
  Appearance: 0x03c1 (input-keyboard)
  Connectable: yes
  Paired/Bonded: yes
  UUIDs: 1800 (GAP), 1801 (GATT), 0000ff10-... (vendor)
```
`btgatt-client -i hci0 -d E4:17:D8:1D:2F:38 -t public` connected and enumerated
the GATT database:
```
1801: 2A05 Service Changed (+ CCCD 2902)
1800: 2A00 Device Name, 2A01 Appearance, 2A04 Connection Params
FF10: FF13 (props 0x18 = WRITE + NOTIFY), CCCD 2902
```
**No `0x1812` HID-over-GATT service and no `2A4A`–`2A4E` characteristics.**
This proves:
- The radio coprocessor runs a BLE peripheral stack with a fixed GATT database
  containing GAP/GATT plus a single 8BitDo vendor service `FF10`/`FF13`.
- The appearance is keyboard (`0x03C1`) but the HID GATT service is absent, so
  a BLE-only host cannot use this as a standard HOGP keyboard.
- `FF13` (write + notify) is the only vendor data channel and matches the UUID
  blobs the host sends via opcodes `0x77` (`FF10`) / `0x78` (`FF13`). It may be
  the 8BitDo proprietary configuration/data channel worth probing next.
- The original open question “does a BLE-only host see a BLE advertising Micro?”
  is now answered **yes** — at least with the diagnostic image that sets the
  name `8BDO-MICRO`; need to re-test stock v1.05 to determine whether stock also
  advertises (likely with a different/default name).

The user confirmed the scanned firmware was **`micro-ble7`** (BLE name +
`radio_cfg` forced to `0x07`). Next isolation tests:
1. Flash `firmware/micro-ble-name*` (name-only, stock radio_cfg) and re-scan —
   determines whether the `0x07` patch was required for advertising.
2. Flash stock v1.05 and re-scan — determines whether stock advertises at all
   and what name it uses (likely `80EL` / default identity).
3. Probe vendor GATT characteristic `FF13` (handle `0x000E`) read-only:
   `read-value 0x000e`, `register-notify 0x000e`, then press buttons on the
   controller. If notifications correlate with keys, `FF13` may carry
   proprietary HID data; otherwise it is just the 8BitDo config channel.

### 15.4 Isolation scan results (user, 2026-12-21)

- Flashing the **name-only** variant (`micro-ble-name`) still produced a BLE
  advertiser named `8BDO-MICRO`; therefore the `radio_cfg=0x07` patch is **not**
  required for BLE advertising.
- Flashing **stock v1.05** also produced a BLE advertiser, named `80EL`, which
  the user believes is configuration-only. This definitively answers the old
  open question: **a BLE-only host can see the Micro advertising in stock
  firmware.**
- GATT enumeration on both diagnostic and stock shows only `1800`, `1801`, and
  vendor `FF10` with characteristic `FF13` (props `0x18` = WRITE + NOTIFY, not
  READ). `read-value 0x000e` therefore returns nothing — expected.
- `register-notify 0x000e` succeeds, but no notifications were observed in the
  short window. `btgatt-client` disconnects after ~5 s of inactivity, so probing
  needs a kept-open stdin (pipe with `sleep`) and/or rapid commands.

**Conclusion after hardware verification:** the radio coprocessor implements a
BLE peripheral GATT database with GAP/GATT + one 8BitDo vendor config service
(`FF10`/`FF13`). It advertises with keyboard appearance `0x03C1`, but there is
no HID-over-GATT service (`0x1812`) and no Report Map/Report characteristics.
A host-only firmware patch therefore **cannot** turn this into a standard HOGP
keyboard. The remaining software avenue is to characterize/probe the `FF13`
proprietary config channel; otherwise the BLE HID feature would require
radio-side firmware, which is not in the `.dat` container.

A helper script was added at `tools/probe_ff13.sh` to keep `btgatt-client`'s
stdin open long enough to collect notifications while subscribing to `FF13` and
optionally writing probe bytes:
```bash
sudo -v
HOLD=20 tools/probe_ff13.sh E4:17:D8:1D:2F:38        # subscribe, press buttons
HOLD=10 tools/probe_ff13.sh E4:17:D8:1D:2F:38 01     # probe write 0x01
```
`FF13` props `0x18` = WRITE + NOTIFY (no READ), so an empty `read-value 0x000e`
is expected. The 8BitDo BLE service is therefore a write/notify config channel;
whether it can carry HID data is still unknown.

First `probe_ff13.sh` run showed the commands were issued before GATT discovery
finished (`GATT client not initialized`), and no `Registered notify handler!`
line appeared. The script was fixed to wait 2 s for discovery before
`read-value`/`register-notify`, and to periodically read handle `0x0007` during
the hold window to keep the link alive.

`FF13` probe results (user, 2026-12-21):
- With fixed timing, `register-notify 0x000e` succeeds (`Registered notify
  handler with id: 2` / `Registered notify handler!`).
- `write-value 0x000e 01` succeeds, but spamming all controller buttons
  produces **no notifications** on `FF13`.
- Keepalive reads of readable handle `0x0007` return the patched name
  `38 42 44 4f 2d 4d 49 43 52 4f ...` = `8BDO-MICRO`; appearance handle `0x0009`
  returns `c1 03` = `0x03c1` keyboard.
- Next probe: encrypted link (`SEC=2`, `set-security 2`) in case the vendor
  channel requires pairing/bonding-level security before emitting responses.

Final `FF13` probe (user, 2026-12-21) with encrypted link (`SEC=2`), writes
`0x01`, `0x02`, `0x03`:
- `set-security 2` succeeds; notification registration succeeds; all writes
  report `Write successful`.
- No notifications arrive on `FF13`, and the GATT service list never changes —
  still only `1800`, `1801`, `FF10/FF13`. No `0x1812` appears.
- The controller advertises appearance `0x03C1` (keyboard) but exposes no HID
  GATT service and emits no HID data on the vendor channel.

**Final verdict:** stock and patched Micro firmware both expose BLE advertising
with a keyboard appearance, but the radio GATT database contains only GAP/GATT
plus the 8BitDo vendor config service `FF10`/`FF13`. There is no HOGP service,
and the vendor channel does not stream HID input for these probes. A host-only
firmware patch therefore cannot add standard BLE HID keyboard support. Further
work on `FF13` would amount to reverse engineering 8BitDo's proprietary BLE
configuration protocol (a separate project) and would still not create a
standard HID GATT service. The realistic options are radio-side firmware work
or using different hardware with a radio that already implements HOGP.

### 15.5 Radio-side route: flash-tail analysis (read-only)

The 128 KB flash backup contains a 20 KB high-entropy region at
`0x0102b000..0x0102ffff`, immediately after the host image, followed by erased
flash (`0xff`) to `0x01038000`. Analysis:
- Entropy ~7.9 bits/byte, 789 unique 16-byte blocks out of 1280, many blocks
  appearing exactly twice — looks like encrypted/structured records.
- No 32-bit words resembling flash addresses (`0x010xxxxx`) or Thumb code
  pointers; no ASCII strings; no yichip-encrypted-zeros match.
- Only three host literals point into the wider tail area and they are in the
  erased part, likely unused/magic constants.

Conclusion: this blob is not plaintext radio firmware and cannot be analyzed
further without its key/format. The next bounded step is read-only probing of
other bootloader-readable address ranges (needs boot mode again), or hardware
debug access (SWD/UART) to the radio core.

### 15.6 Extended bootloader flash probe (read-only, boot mode)

With the controller back in boot mode, `boot_linux dump` was used to probe
other address ranges:
- readable: `0x01017000` (bootloader metadata), `0x01018000..0x0107ffff`,
  `0x01040000`, `0x01070000`, and `0x00000000`;
- not readable (bad read resp): `0x01000000`, `0x01010000`, `0x01080000`,
  `0x01100000`, `0x02000000`.

The full range `0x01038000..0x0107ffff` (0x48000 bytes) was dumped:
`backups`-style artifact `/tmp/opencode/micro-flash-extended.bin` (SHA-256 to be
recorded if needed). It is almost entirely erased `0xff`, with only small
nonzero regions at `0x01074000`, `0x0107d000`, `0x0107e000`, `0x0107f000`
(NV/config pages), matching the 80NA layout. There is **no hidden radio
firmware image** in the bootloader-readable flash.

Therefore the radio-side route is blocked without hardware debug access
(SWD/UART/JTAG to the radio core) or vendor firmware/tools. The `0x0102b000`
20 KB blob remains an encrypted/config record with no known key/format.

### 15.7 Final user decision

User elected to **restore stock v1.05 and stop** hardware testing. The BLE-keyboard
goal is therefore closed as infeasible via host firmware on this hardware: the
radio exposes no HOGP service and no radio-firmware image is available in the
bootloader-readable flash or `.dat`. A future attempt would require hardware
debug access or a different radio with HOGP support.

---

## 16. Related work found on the internet — REVISES the final verdict (2026-12-21)

I searched GitHub/GitHub API and the web. Two directly relevant projects exist:

1. **`tetramo-labs/glassly-8bitdo-micro`** (archived, MIT-style research repo):
   "8BitDo Micro custom firmware investigation and BLE controller support".
   This project **successfully flashes host firmware that streams all 16 buttons
   over BLE using the radio's existing `FF10`/`FF13` GATT service**, and verified
   it on hardware:
   - all 16 physical press/release pairs, A+B and L2+R2 chords;
   - reconnect produces a fresh baseline;
   - battery/K-mode connection stayed up 314 s with 279 s idle and no keepalives.
   - protocol: subscribe to `FF13`, write `A1` to start/reset, `A0` to stop;
     8-byte notifications `47 05 | seq | flags | raw-mask-LE32`;
     raw mask bits in `protocol.json`, all 16 buttons mapped.
   - code cave at `0x0102ae50` (432-byte stock-cleared tail), 88 bytes state in
     an OEM pool block at `0x225dc`, hooks at file offsets
     `0x1930`, `0x1b06`, `0x42a4`, `0xc59e`.
   - It does **not** add a standard HID GATT service (`0x1812`). Its own
     Glassly app driver subscribes to the custom stream and maps buttons.

2. **`DinuPhan/8bitdo-micro-focus-switch`** (Rust desktop tool): auto-remaps
   Micro/Zero 2 button profiles by active window and has a "native hardware
   flasher" that reads/writes Micro onboard memory over BLE GATT directly
   (`ble write <profile>`, `ble reset`). This is the config-protocol path the
   user asked not to pursue, so no further work done on it.

Other related repos found: `ClosetPie107/8bitdo-u2w-custom-firmware` (Telink
TLSR8258 Ultimate 2 Wireless, native Switch 2 BLE Pro Controller) and
`lanstalor/8bitdo-u2w-switch2` — different hardware/SoC, so not directly
portable to Micro's YCM1310.

**Revised conclusion:** my earlier statement "a host-only patch cannot add BLE
input" was too strong. It cannot add **standard HOGP / HID-over-GATT**, but a
host-firmware patch CAN generate BLE button notifications through the existing
vendor service, as Glassly proves. For the main goal, the practical path is:

- flash `firmware/micro-glassly-buttons-probe.dat` (built locally from our exact
  pinned v1.05 stock — SHA-256 `72713359…`);
- on a BLE-only Linux host, run a small GATT client that subscribes to `FF13`,
  writes `A1`, parses `47 05` packets, maps the raw mask to keys, and injects
  them via `uinput`.

That yields a **working BLE keyboard with a companion daemon** (not a
standard HID device that works with zero software). I built the image offline
from our stock file; the build is reproducible and its files are in `firmware/`.

The previous "infeasible" verdict stands only for a *standard, driverless HOGP
keyboard*. It is now feasible for a custom-BLE keyboard with a host daemon.

Probing with `probe_ff13.sh` was racy: `btgatt-client` processed commands before
GATT discovery finished (`GATT client not initialized`, failed appearance read),
and `write-value a1` was rejected because the value needs `0xa1` (strtol base 0).
A robust driver `tools/ff13_driver.py` was added: it waits for the prompt and
`GATT discovery procedures complete` before read/register/write, and keeps the
link alive with periodic readable-characteristic reads.

### 16.1 Hardware verification of the button stream (user, 2026-12-21)

Flashed `firmware/micro-glassly-buttons-probe.dat` via `boot_linux flashe`
(readback verified) and ran `tools/ff13_driver.py` with `0xa1` over BLE.
Result: **the button stream works on this exact controller**.

Observed notifications (`Handle Value Not/Ind: 0x000e`):
- baseline: `47 05 00 02 00 20 00 00`
- sequenced press/release pairs with increasing seq byte, e.g.
  `47 05 06 00 00 20 00 00` (A), `47 05 08 00 00 40 00 00` (Right),
  `47 05 14 00 00 80 00 00` (Left), `47 05 15 00 00 c0 00 00` (L+R chord),
  matching the Glassly `protocol.json` raw-mask mapping.

The vendor stream is therefore live and usable. The only remaining piece for a
BLE keyboard is a Linux host daemon that subscribes to FF13, sends `0xa1`,
parses `47 05` packets, maps the 16-bit raw mask to key events, and injects
them via `uinput`. Driver was also fixed to terminate btgatt-client explicitly
(no `exit` command exists).

---

## 17. LED behaviour under the custom BLE stream (analysis, 2026-12-22)

The user reports the LED flashes while connected to the custom BLE stream,
whereas Classic BT keyboard mode keeps the LED solid.

Host LED control is in the SDK GPIO layer:
- `FUN_0101c0f8(port, bitmask)` turns selected GPIO bits **on** (clears output bit).
- `FUN_0101c1c4(port, bitmask)` turns selected GPIO bits **off** (sets output bit).
- `FUN_01023c94(which, pattern)` is the high-level LED pattern setter; pattern
  `0` means all selected LEDs on, `7` means all off. Most blink patterns call
  `FUN_01023c94(7, x)` or call `FUN_0101c0f8`/`FUN_0101c1c4` directly.

The Glassly button-stream firmware does not override the stock LED state
machine: it clears idle and cancels the watchdog during an active session, but
stock LED/off calls still run, causing the blink.

**Feasibility: yes.** The custom stream has a known state block at `0x0225dc`:
- `+12` = `enabled` flag (set by `A1`, cleared by `A0`/disconnect),
- `+14` = initialized.

A small patch in the remaining ~80 bytes of the audited code cave at
`0x0102ae50` can:
1. At the start of `FUN_0101c1c4` (LED-off), return immediately if
   `*0x0225e8 != 0` (custom stream enabled) and `*0x02017a == 2` (connected).
2. On `A1` start, force LEDs on once via `FUN_01023c94(7,0)` /
   `FUN_0101c0f8(2,4)`.
3. On `A0`/disconnect, restore stock LED control automatically (because the
   enabled flag clears).

This leaves Classic BT LED behaviour unchanged (enabled flag = 0). Which exact
physical LED is affected is to be confirmed visually; forcing all selected
host LED outputs on during the custom stream is the simplest first test.

### 17.1 LED-solid variant built (2026-12-22)

Implemented in `tools/led_solid.s` + `tools/build_led_solid.py`, layered on the
verified Glassly button-stream plaintext:
- `0x0101c1c4` (LED-off `FUN_0101c1c4`) first 4 bytes replaced with `b.w stub`.
- stub at `0x0102afb0` (64 bytes in the free tail):
  - if custom stream enabled (`*0x0225e8 != 0`) and connected (`*0x02017a == 2`),
    calls `FUN_01023c94(7,0)` and `FUN_0101c0f8(2,4)` to force host LED outputs
    on, then returns directly to the LED-off caller;
  - otherwise restores `r0/r1`, `mov r6,r0` (relocated 2nd original insn), and
    branches to `0x0101c1c8` to run the stock LED-off function unchanged.
- Only 62 bytes differ from the button-stream baseline (hook + stub ranges).

Generated files:
- `firmware/micro-glassly-led-solid.dat`
  (SHA-256 `49231c99555023f5e292c9487ad980f93ffa55c57d646d4ead8dd4a58b90036f`)
- `firmware/micro-glassly-led-solid-enc-body.bin`
- `firmware/micro-glassly-led-solid-plain.bin`
  (SHA-256 `0c7d2ef8cb0ad1c5f529b117c0470d3a6f449c92a0448b482b8ca1c424ae6e25`)

Not yet hardware-tested.

### 17.2 LED-solid variant FAILED — rolled back (2026-12-22)

The LED-solid patch used `clang -mcpu=cortex-m3` and emitted a Thumb-2 `b.w`
branch at `0x0101c1c4` plus other ARMv7-M-only encodings. The YCM1310 host core
is **Cortex-M0 (ARMv6-M, Thumb-1 only)**, so `b.w` is undefined there and caused
an immediate HardFault during early LED-off calls: no LED, no runtime USB, no
BLE. Bootloader mode still worked (separate boot ROM).

Recovery: flashed the verified known-good
`firmware/micro-glassly-buttons-probe*` image via `boot_linux flashe`; erase,
write and full 77,824-byte readback verification all passed. Broken artefacts
renamed `firmware/micro-glassly-led-solid-BROKEN*` — **do not flash**.

A future LED-solid attempt must be assembled with `-mcpu=cortex-m0` and avoid
Thumb-2 instructions; because the free tail is >2 KB away from `0x0101c1c4`,
a Thumb-1-only long-branch trampoline (or a different choke point) is required.

### 17.3 Cortex-M0-safe LED-solid variant (2026-12-22)

Replaced the failed ARMv7-M hook with a Thumb-1-only approach:
- `tools/led_solid_m0.s` assembled with `-mcpu=cortex-m0` (no `b.w`, no Thumb-2).
- `tools/build_led_solid_m0.py` redirects all **8** Thumb-1 `BL FUN_0101c1c4`
  call sites (`0x101bcf0`, `0x101dbf2`, `0x1020010`, `0x102147a`, `0x102321c`,
  `0x1023cb0`, `0x1023cd6`, `0x1023cfa`) via 32-bit Thumb-1 `BL` (±4 MB) to a
  64-byte stub at `0x0102afb0`.
- Because call-site `BL` preserves `lr` correctly, the stub can either:
  - force LEDs on (`FUN_01023c94(7,0)` + `FUN_0101c0f8(2,4)`) and return, or
  - tail-call the original `FUN_0101c1c4` (`bx r2`) with the caller's `lr`
    intact.
- Guard condition unchanged: custom stream enabled (`*0x0225e8 != 0`) and
  connected (`*0x02017a == 2`), so Classic BT is unaffected.
- Verified all 8 patched BL encodings decode to `0x0102afb0`; 89 bytes differ
  from the button-stream baseline (8 BL sites + 64-byte stub).

Generated (hardware untested):
- `firmware/micro-glassly-led-solid-m0.dat`
  (SHA-256 `baa454eb9cd79a68e17b605ac42b620d6c0ab2ea26833cc5298eb511f9176080`)
- `firmware/micro-glassly-led-solid-m0-enc-body.bin`
- `firmware/micro-glassly-led-solid-m0-plain.bin`

### 17.4 M0 LED-solid variant FAILED — LR clobber hang; rolled back (2026-12-22)

The Cortex-M0 build fixed the instruction set but had a fatal logic bug in the
stub at `0x0102afb0`:

- The force-on path executed `blx r2`, which overwrites `lr` with the return
  address inside the stub (`0x0102afb0+0x1a`).
- `lr` had been pushed, but Thumb-1 `POP` cannot restore `lr`; the stub popped
  only `{r0-r3}` then did `bx lr`, i.e. jumped back into itself just after the
  `blx` and looped forever.
- Result: whenever the custom stream was enabled+connected, the first LED-off
  call trapped the CPU in the stub. Runtime USB/BLE died. Stock/Classic BT was
  unaffected because that path never took the `blx`.
- The 8 redirected `BL FUN_0101c1c4` sites were verified to be genuine
  instruction starts, so call-site selection was correct; only the stub body was
  wrong.

Recovery: flashed `firmware/micro-glassly-buttons-probe*` again via
`boot_linux flashe`; full 77,824-byte readback verified; device reset to
`2dc8:9021` normal keyboard mode. M0 artifacts renamed
`firmware/micro-glassly-led-solid-m0-BROKEN*` — **do not flash**.

Any future stub that calls functions must preserve `lr` in a low register
(e.g. `push {r4, lr}` / move lr to r4 / `pop {r4, pc}`), or avoid calls
entirely (e.g. just `bx lr` to skip LED-off while streaming).

### 17.5 Root cause of "LED flashes on custom BLE stream" — static investigation (2026-12-22)

No further firmware was flashed. Current controller runs the verified known-good
`firmware/micro-glassly-buttons-probe*` image (restored and readback-verified).

The flashing is the stock firmware's **"BLE link up but HID not connected"**
status blink, not a stray LED-off call that the earlier patches targeted.

Relevant state bytes:
- `0x020682`: BLE link state. Set to `2` by radio event case at
  `0x01019af6` (`movs r0,#2; strb` at `0x01019b00`, followed by the stock BLE
  connect handler `0x0101cca4` — the site Glassly hooks at `0x01019b06`).
  Glassly's poll uses exactly this byte (`Lble = 0x00020682`) and requires
  `== 2` to transmit the FF13 stream.
- `0x02017a`: HID/application connection state. Set to `2` by the special
  radio event `0xb0` at `0x01019b66..0x01019b84` (the event associated with
  `HCI_EVENT_BLE_HID_CONNECT`), and also via radio command callback
  `FUN_01023648` case `param_3[1] == 0x1c` (`*0x02017a = 2`).
- `0x0201af`: secondary HID/ready flag, set to `1` in `FUN_01023648` case
  `param_3[1] == 0x1f`, cleared in `FUN_01023354`.

LED state machine (`FUN_0101db70`, called from `FUN_0101c4a0`):
```
if (*0x201af == 0 || *0x2017a != 2) {      // not "HID connected"
    if (tick condition && FUN_0101f674()==0) {
        if (*0x2017a == 2) FUN_0101a9b8(100,0);
        else { FUN_0101c0f8(2,4);             // LED on  (port 2, mask 4)
               FUN_01024bb0(500); }           // 500-tick delay
        if (*0x206b2 == 0) { FUN_0101c1c4(2,4); // LED off -> BLINK
                             FUN_01023c88(); }
        else FUN_0102079a();                  // hold-key animation
    }
} else {
    FUN_01023c88();                           // connected: stay solid
}
```
`FUN_01023c88` only clears the blink timer at `*0x0201e4`; it does not turn the
LED on. `FUN_01023184` selects the LED timing values based on
`(*0x2017a == 2 || *0x20682 == 2)`.

Why it blinks with the custom stream:
- The custom FF13 vendor stream only establishes the BLE link
  (`*0x020682 == 2`). The stock GATT has no HID service (`0x1812`), so the
  radio never fires the HID-connect event `0xb0` that sets `*0x02017a = 2`
  (and `0x1f` that sets `*0x0201af = 1`).
- Therefore `FUN_0101db70` continuously takes the "not connected" branch and
  toggles `FUN_0101c0f8(2,4)` / `FUN_0101c1c4(2,4)` every cycle on top of any
  stock LED pattern.

Implication for a future fix (not applied):
- Hooking `FUN_0101c1c4` globally was the wrong level: it intercepts normal
  blink patterns and the LED pattern setter `FUN_01023c94`, and it broke stock
  behaviour or hung.
- Correct target: make the LED state machine treat an active custom stream
  session (`*0x0225e8 != 0` and `*0x020682 == 2`) as connected, e.g. at
  `FUN_0101db70`'s condition / `FUN_01023184`, and restore stock control when
  the `A0`/disconnect clears the Glassly state. Avoid touching `*0x02017a`
  unless proven safe, since other stock state machines read it.
- Any patch must be Thumb-1/Cortex-M0-compatible if the core really is
  ARMv6-M; note that stock code should be re-checked for Thumb-2 usage before
  assuming that. In any case, no patch should call functions without saving
  `lr` into a low register.

### 17.6 Safe LED-solid patch prepared (not flashed) — 2026-12-22

Replaced the failed shared-primitive hook with a single-call-site wrapper.

- Source: `tools/led_stream_solid.s`
- Builder: `tools/build_led_stream_solid.py`
- Outputs (unflashed): `firmware/micro-glassly-led-stream-solid.dat`,
  `...-enc-body.bin`, `...-plain.bin`
- Base: known-good `firmware/micro-glassly-buttons-probe-plain.bin`
  (SHA-256 `9e54738d54ae4dcb57a65f8306edefb660604c41c065f83948599a8132c2cf5e`).

What it patches:
- Only the sole BL to `FUN_0101db70` at `0x0101c4a4` (inside
  `FUN_0101c4a0`) is redirected to a 60-byte Thumb-1 wrapper at
  `0x0102afb0` in the free zero tail. All other bytes are unchanged.
- Wrapper (`push {r4,lr}` / literal `blx r2` / `pop {r4,pc}`, no Thumb-2):
  if Glassly state `0x0225dc + 12 != 0` and `*0x020682 == 2`, force main LED
  on (`FUN_0101c0f8(2,4)`) and clear blink timer (`FUN_01023c88`), then return.
  Otherwise call the stock `FUN_0101db70` unchanged.
- `lr` and `r4` are saved/restored correctly; `blx r2` target has Thumb bit set.
- `FUN_01023184` needs no patch: its `*0x020682 == 2` test already handles link
  state, and it does not drive the main LED.

Static verification done:
- Only diff ranges: patched BL at `0x0101c4a4..7` and stub/literals at
  `0x0102afb0..0x0102afeb`.
- `llvm-objdump` of the `-mcpu=cortex-m0` object confirms Thumb-1-only
  instructions plus allowed 32-bit `bl`/`blx`; no `b.w`/Thumb-2.
- Encrypted body is 77,824 bytes and matches `.dat[28:]`.
- **Not flashed.** Device remains on known-good button-stream firmware.

## 18. Final solution and complete technical handoff — 2026-12-22

The earlier `led-stream-solid` path superseded. The verified final image is
`firmware/micro-glassly-led-status-autoff*` (SHA-256 plain
`31b99b7279bb6559243ed9c5c53f5eb77ba6440ecb4686f235c0112be2bb52e3`,
enc-body `e4016c095430e3145da15379af14ce52c8ed61ae71feb38e85716e9267ea2a74`).
It hooks all 32 `BL FUN_01023c94` call sites to force the visible status LED
pattern `(7,4)` (channel 2 steady on) while the Glassly stream is active and
BLE-connected, and latches stream activity in reserved RAM `0x00022640` so a
later BLE disconnect calls stock power-off `FUN_01023c68` instead of blinking.

The complete final report — final artifacts/hashes, flashing, BLE FF13
protocol, button/GPIO maps, Glassly layout/hooks, LED and power-state internals,
timer/state variables, ESP32-S3 e-ink host notes, verified hardware results,
and known limits — is in **`FINAL_REPORT.md`** at the repo root. Use that as
the primary handoff document; this section is only the pointer.
