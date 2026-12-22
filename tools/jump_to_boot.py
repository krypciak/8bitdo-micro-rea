#!/usr/bin/env python3
"""Send the 8BitDo updater's software jump-to-bootloader HID command from Linux.

Reverse engineered from `8BitDo Firmware Updater.exe` v2.51:
  - `DinputHid::DinputNewBoot(vid,pid)` is called for `Const::micro` (0x9020)
    and `Const::microKeyboard` (0x9021).
  - It sets `changeDinput_CMD[4] = 0x40` and calls `WriteHidAdvance(buf, 0x40)`
    five times. The native DLL writes a 64-byte HID interrupt-OUT report via
    hidapi `hid_write`, so on Linux this is a plain write() to /dev/hidrawN.

Resulting 64-byte report:
    81 05 00 51 40 00 00 ... 00

Usage:
  sudo python3 tools/jump_to_boot.py --vid 2dc8 --pid 9021
  python3 tools/jump_to_boot.py --dry-run   # just print the report

If the device does not re-enumerate, fall back to the manual button combo from
the 8BitDo Micro manual. Always have a way to restore official firmware first.
"""
import argparse
import glob
import os
import subprocess
import sys
import time

REPORT = bytes([0x81, 0x05, 0x00, 0x51, 0x40]) + bytes(64 - 5)


def hidraw_devices():
    for syspath in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        uevent_path = os.path.join(syspath, "device", "uevent")
        try:
            with open(uevent_path) as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        hid_id = None
        for line in lines:
            if line.startswith("HID_ID="):
                hid_id = line.split("=", 1)[1]
                break
        if not hid_id:
            continue
        parts = hid_id.split(":")
        if len(parts) != 3:
            continue
        try:
            vid = int(parts[1], 16)
            pid = int(parts[2], 16)
        except ValueError:
            continue
        dev = "/dev/" + os.path.basename(syspath)
        yield dev, vid, pid, syspath


def lsusb_lines(vid, pid=None):
    try:
        out = subprocess.check_output(["lsusb"], text=True, stderr=subprocess.DEVNULL)
    except Exception:
        return []
    needle = f"{vid:04x}:"
    if pid is not None:
        needle = f"{vid:04x}:{pid:04x}"
    return [l for l in out.splitlines() if needle.lower() in l.lower()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vid", type=lambda x: int(x, 16), default=0x2DC8)
    ap.add_argument("--pid", type=lambda x: int(x, 16), default=0x9021)
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--delay", type=float, default=0.2)
    ap.add_argument("--timeout", type=float, default=10.0)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    print("jump report:", REPORT.hex())
    if args.dry_run:
        return 0

    before = lsusb_lines(args.vid)
    print("before:", before or ["(no matching lsusb line)"])

    matches = [(d, v, p) for d, v, p, _ in hidraw_devices()
               if v == args.vid and p == args.pid]
    if not matches:
        print(f"no /dev/hidraw device for {args.vid:04x}:{args.pid:04x}", file=sys.stderr)
        print("try --pid 9020, or check permissions / udev rules", file=sys.stderr)
        return 1

    ok = False
    for dev, v, p in matches:
        try:
            fd = os.open(dev, os.O_RDWR | os.O_CLOEXEC)
        except OSError as e:
            print(f"open {dev}: {e}", file=sys.stderr)
            continue
        for i in range(args.repeat):
            try:
                n = os.write(fd, REPORT)
                if n != len(REPORT):
                    print(f"short write {n}/{len(REPORT)} on {dev}", file=sys.stderr)
                    break
            except OSError as e:
                print(f"write {dev}: {e}", file=sys.stderr)
                break
            time.sleep(args.delay)
        os.close(fd)
        print(f"sent {args.repeat} reports to {dev} ({v:04x}:{p:04x})")
        ok = True
        break
    if not ok:
        return 1

    deadline = time.time() + args.timeout
    last = before
    while time.time() < deadline:
        time.sleep(0.5)
        last = lsusb_lines(args.vid)
        if any(f"{args.vid:04x}:{args.pid:04x}" not in line for line in last):
            break
    print("after:", last or ["(no matching lsusb line)"])
    print("If PID did not change, use the manual update-mode button combo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
