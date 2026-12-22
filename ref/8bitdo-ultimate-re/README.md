# Switch 2 Shake-to-Wake for 8BitDo Ultimate Bluetooth (Gen 1)

Adds **Nintendo Switch 2 shake-to-wake** and automatic Bluetooth reconnection to the **original 8BitDo Ultimate Bluetooth Controller (`80NA`, firmware `1.11`)**.

> **Tested on real hardware:** Verified on multiple Nintendo Switch 2 consoles (flashed via CLI on **macOS** and **Windows 11 + WSL2 Ubuntu**, and via the **WebHID Browser Flasher** on **macOS Chrome**, using both Left and Right Joy-Con 2 BLE addresses).

---

## Easiest Way: WebHID Browser Flasher (Beta — No Terminal Required)

Open **[https://gomezluisj.github.io/8bitdo-ultimate-re/](https://gomezluisj.github.io/8bitdo-ultimate-re/)** in **Google Chrome**, **Microsoft Edge**, or **Brave** (Safari and Firefox do not support WebHID):

1. Find your Joy-Con 2 / Pro Controller 2 Bluetooth MAC address (see **Step 2** below).
2. Unplug your 8BitDo controller, hold **`LB + RB`**, and plug in USB-C.
3. Follow the 4 on-screen steps (**Connect & Identify → Read & Download Backup → Enter Wake MAC → Patch & Flash**). Everything runs 100% locally in your browser with the exact same byte-for-byte firmware verified by CI.

> **Beta status:** End-to-end flashing and wake have been verified on **macOS Chrome**. **Windows Chrome/Edge** and **Linux Chrome** testing is welcome (start with Steps 1–2 *Connect & Backup*, which are 100% read-only; Linux users should install `boot/99-8bitdo-boot.rules` first). If you prefer the command line, use the CLI guide below.

---

## Does This Work With My Controller?

- **YES:** Original **8BitDo Ultimate Bluetooth Controller** (Gen-1 Switch version, model `80NA`) updated to official **firmware `1.11`**.
- **NO:** Do **not** use on Ultimate 2 Bluetooth, Ultimate 2C, Ultimate C, or any other model/firmware version. *(The installer checks your controller's model and version before erasing anything.)*

### Good to Know Before You Start
- **Replaces Switch 1 shake-to-wake:** While patched, shaking wakes a Switch 2 instead of a Switch 1. You can revert to your original firmware anytime with one command.
- **No copyrighted files included:** The script reads the official `1.11` firmware directly from your own controller, saves a clean backup on your computer, patches it locally, and flashes it back.
- **Keep the controller steady when pairing to a new console:** If you later hold Pair to switch to another console, avoid shaking the controller until pairing finishes.
- **8BitDo Ultimate Software & virgin controllers:** Button remapping/profiles and never-paired controllers are untouched by design, though community confirmation on those two cases is still welcome.

---

## What You Need

1. Your **8BitDo Ultimate Bluetooth (Gen 1)** already updated to **official firmware `1.11`** and **paired to your Switch 2** in Bluetooth (Switch) mode.
2. A **USB-C data cable** (not a charge-only cable).
3. A computer running **macOS** or **Linux** *(no native Windows app yet, though Windows 11 + WSL2 Ubuntu via USB/IP works)*.
   - **macOS:** If Terminal asks to install Command Line Tools (or if compilation fails), run `xcode-select --install` once. If macOS asks for **Input Monitoring** permission for Terminal, allow it.
   - **Linux:** Run with `sudo`, or install the included `udev` rule once so you don't need `sudo`:
     ```bash
     sudo cp boot/99-8bitdo-boot.rules /etc/udev/rules.d/
     sudo udevadm control --reload-rules && sudo udevadm trigger
     ```
4. **One of your Switch 2 Joy-Con 2s (or a Switch 2 Pro Controller)** and a way to read its Bluetooth address once (Android phone, Windows PC, or Linux PC — see Step 2).

---

## Step-by-Step Setup — Command Line (4 Steps)

### Step 1: Download this project & open Terminal in its folder
- **Without Git:** Click the green **`<> Code`** button at the top of this page → **`Download ZIP`**, then unzip it.
  - **macOS tip:** Open **Terminal**, type `cd ` (with a space after `cd`), **drag the unzipped folder onto the Terminal window**, and press **Enter**.
- **With Git:**
  ```bash
  git clone https://github.com/gomezluisj/8bitdo-ultimate-re.git
  cd 8bitdo-ultimate-re
  ```

### Step 2: Find the Bluetooth MAC address of one Joy-Con 2 (or Pro Controller 2)
Switch 2 only wakes from a Bluetooth address belonging to a Joy-Con 2 or Switch 2 Pro Controller already paired to that console (even 8BitDo's official Ultimate 2 firmware clones a Joy-Con 2 behind the scenes).

1. Put your Switch 2 to sleep (or detach one Joy-Con 2).
2. Press any button on that Joy-Con 2 / Pro Controller 2 and read its **Bluetooth MAC address** (`AA:BB:CC:DD:EE:FF`):
   - **Android (easiest):** Install **nRF Connect**, tap **Scan**, and look for your controller's MAC address (`AA:BB:CC:DD:EE:FF`).
     - *Tip for busy areas/apartments:* Open the scanner filter → set **Company ID** to `0x0553` (or **Raw advertising data** to `5305`) to filter out everything except your Joy-Con 2s.
     - *Note:* **iPhone / iPad and macOS hide real Bluetooth MAC addresses**, so nRF Connect on iOS will not show the `AA:BB:CC:DD:EE:FF` address.
   - **Windows:** Open **Bluetooth LE Explorer** (free on Microsoft Store) to see the real MAC address.
   - **Linux:** Run `bluetoothctl`, then type `scan on`.
3. Note whether the address came from your **Left Joy-Con 2**, **Right Joy-Con 2**, or **Pro Controller 2**.

### Step 3: Put your 8BitDo controller into USB BOOT mode
With the controller unplugged, **hold `LB + RB`** firmly and plug the USB-C cable into your computer. (The LEDs stay off — this is normal.)

### Step 4: Back up, patch, and flash (one command)
Run the matching command below, replacing `AA:BB:CC:DD:EE:FF` with the address from Step 2:

```bash
# If you used your LEFT Joy-Con 2:
./boot/flash-firmware.sh --wake-mac AA:BB:CC:DD:EE:FF

# If you used your RIGHT Joy-Con 2:
./boot/flash-firmware.sh --wake-mac AA:BB:CC:DD:EE:FF --wake-pid joycon-r

# If you used a Switch 2 Pro Controller:
./boot/flash-firmware.sh --wake-mac AA:BB:CC:DD:EE:FF --wake-pid pro2
```

The script automatically:
1. Verifies your controller is an `80NA` on firmware `1.11` in BOOT mode.
2. Saves a verified backup of your original firmware to `backups/pre-flash-stock-v2.bin`.
3. Builds and verifies your patched `v22` firmware locally.
4. Asks you to type **`YES`** before writing.
5. Flashes the controller, verifies every byte (`131072/131072`), and resets it.

**Do not unplug the USB cable while flashing.** Once it says `Done`, unplug USB, put your Switch 2 to sleep, and **shake the controller** to wake it!

---

## How to Revert to Stock Firmware Anytime

Put the controller in USB BOOT mode (`LB + RB` while plugging USB) and run:

```bash
./boot/flash-firmware.sh --restore backups/pre-flash-stock-v2.bin
```

---

## Troubleshooting

- **`no 8BitDo Boot (VID 2dc8 PID 3208) device found`:**
  - Unplug USB, hold **`LB + RB`** firmly, and plug it back in using a **data** USB-C cable.
  - Controllers can occasionally exit BOOT mode if left idle between commands — just unplug and re-plug with **`LB + RB`**.
  - Check USB detection: `ioreg -p IOUSB -l | grep -i -E "8BitDo|3208"` (macOS) or `lsusb | grep -i 2dc8` (Linux).
  - On macOS, check **System Settings → Privacy & Security → Input Monitoring** and allow Terminal. On Linux, use `sudo` or install `boot/99-8bitdo-boot.rules`.
- **`controller bootloader version does not report (main=111)`:**
  - Update your `80NA` controller to official firmware `1.11` via 8BitDo's official updater first — or stop if you have a different controller model.
- **Controller wakes Switch 2, but doesn't connect:**
  - Re-pair the controller once on your Switch 2 (**Controllers → Change Grip/Order**).
  - Make sure your Joy-Con 2s aren't accidentally attached on the wrong sides of the Switch 2.
- **Error mid-flash / verify failed:**
  - **Do NOT unplug USB.** The controller stays in BOOT mode on errors — immediately re-run the flash command or run `--restore backups/pre-flash-stock-v2.bin`.

---

## Advanced / For Developers

<details>
<summary>Manual CLI commands, offline self-test & checksums</summary>

```bash
# Identify controller / save a manual backup / offline build check:
./boot/flash-firmware.sh --identify
./boot/flash-firmware.sh --backup backups/pre-flash-stock-v2.bin
./boot/flash-firmware.sh --build-only --wake-mac AA:BB:CC:DD:EE:FF

# Offline self-test (no firmware dump or hardware required):
python3 build_v22.py --selftest

# Build plaintext + encrypted firmware images directly:
python3 build_v22.py -i backups/pre-flash-stock-v2.bin --wake-mac AA:BB:CC:DD:EE:FF --wake-pid joycon-l

# Direct bootloader CLI (macOS: ./boot/boot_macos, Linux: ./boot/boot_linux):
./boot/boot_macos identify
./boot/boot_macos backup backups/my-dump.bin
./boot/boot_macos flashe v22_enc_body.bin fw111_v22.bin
```

`build_v22.py` automatically runs ARM Thumb disassembly verification (`311` instructions + `13` hooks, `0` invalid) when an ARM-capable `objdump` is available, alongside its built-in encoder bounds checks and `8cryptdo.py` encrypt/decrypt roundtrip check.

| File | Size | SHA-256 |
|---|---|---|
| Clean stock `80NA fw 1.11` (`0x01018000`) | `131072` B | `934ff2a60637ab517ce434affb274d68c065242801ac068e0ede42f35a315d3c` |
| `fw111_v22.bin` / `v22_enc_body.bin` | `131072` B | *Unique per `--wake-mac` / `--wake-pid`; verified by Thumb check + `8cryptdo.py` roundtrip* |

</details>

### Repository Layout & Technical Docs
- [`build_v22.py`](build_v22.py) — `v22` firmware patcher, `8cryptdo` image builder, and `--selftest`.
- [`thumb_asm.py`](thumb_asm.py) — Minimal ARM Thumb-1/2 encoder and single-pass assembler.
- [`8cryptdo.py`](8cryptdo.py) — 8BitDo YiChip/GD32 firmware encryption/decryption tool (MIT License, AeroModes).
- [`boot/`](boot/) — USB HID bootloader tools ([`boot_proto.h`](boot/boot_proto.h), [`boot_macos.c`](boot/boot_macos.c), [`boot_linux.c`](boot/boot_linux.c), [`flash-firmware.sh`](boot/flash-firmware.sh), [`99-8bitdo-boot.rules`](boot/99-8bitdo-boot.rules)).
- [`web/`](web/) — Zero-dependency **WebHID browser flasher** (`index.html`, `app.js`, `boot_webhid.js`, `cryptdo.js`, auto-generated `patch_v22.js`, `gen_patch_js.py`, and `test_parity.mjs` bit-for-bit parity test).
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — Full technical specification of `v22` (memory map, hooks, BLE `0x0553` payload, state machine, hardware findings).
- [`docs/research-log/`](docs/research-log/README.md) — Chronological reverse-engineering notes (`01`–`09`, Spanish).
- [`.github/workflows/ci.yml`](.github/workflows/ci.yml) — Cross-platform CI (`ubuntu-latest` + `macos-latest`: `-Werror` C builds, `bash -n`, `--selftest`, and Python/JS parity).
- [`.github/workflows/pages.yml`](.github/workflows/pages.yml) — Automated GitHub Pages deployment for `web/`.
- [`LICENSE`](LICENSE) — MIT License.

---

## Credits & Disclosures

- **Third-party credits:**
  - [`8cryptdo.py`](8cryptdo.py) — MIT License, by AeroModes (https://github.com/aeromodes/8cryptdo).
  - USB HID bootloader protocol in [`boot/`](boot/) — based on `Alan-Gomes/8bitdo-macos`.
- **Security, Data & Monetization:** 100% free and open-source (MIT License, no monetization). Everything runs locally and offline on your machine with zero telemetry or data collection, and no copyrighted 8BitDo firmware binaries are distributed.
- **Generative AI Disclosure:** Reverse-engineering analysis, ARM Thumb patch authoring/verification, host tooling hardening, and documentation were developed with the assistance of generative AI coding tools, with final `v22` firmware behavior verified on physical hardware.
