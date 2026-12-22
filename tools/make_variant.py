#!/usr/bin/env python3
"""Build small diagnostic firmware variants of 8BitDo Micro v1.05.

Usage examples:
  python3 tools/make_variant.py \
      --input micro-1.05.yichip.bin --output /tmp/opencode/ble7.dat \
      --ble-name 8BDO-MICRO --force-radio-cfg7

Patches operate on the decrypted v1.05 image (base 0x01018000) and then
re-encrypt with ref/8bitdo-ultimate-re/8cryptdo.py (yichip, v105, pid 0x9020).

Options:
  --ble-name NAME       Replace the 14-byte BLE-name payload at file offset
                        0x123fc (VA 0x0102a3fc). Max 13 ASCII chars (NUL-padded).
                        This is the block sent by opcode 0x04 SetBleName in init.
  --force-radio-cfg7    Patch FUN_0101a388 (wrapper opcode 0x02 radio_cfg) at
                        file offset 0x239a: change `bne` to `nop`, so every
                        radio_cfg call emits payload 0x07 instead of 0x06.
  --debug-string        Change an unreferenced debug string byte at 0x8650
                        ('c' -> 'X') as a harmless modification smoke test.
"""
import argparse
import os
import subprocess
import sys
import tempfile

BASE = 0x01018000
BLE_NAME_VA = 0x0102a3fc
BLE_NAME_LEN = 14
RADIO_CFG_PATCH_VA = 0x0101a39a
RADIO_CFG_ORIG = bytes.fromhex("04d1")  # bne +4
RADIO_CFG_NOP = bytes.fromhex("00bf")   # nop
DEBUG_STR_VA = 0x01020650


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="micro-1.05.yichip.bin")
    ap.add_argument("--output", required=True)
    ap.add_argument("--plain-out", help="also write the patched plaintext image here")
    ap.add_argument("--ble-name")
    ap.add_argument("--force-radio-cfg7", action="store_true")
    ap.add_argument("--debug-string", action="store_true")
    ap.add_argument("--cryptdo", default="ref/8bitdo-ultimate-re/8cryptdo.py")
    args = ap.parse_args()

    data = bytearray(open(args.input, "rb").read())
    if len(data) != 0x13000:
        print(f"warning: expected 0x13000 bytes for v1.05, got {len(data):#x}", file=sys.stderr)

    def off(va):
        return va - BASE

    changed = False
    if args.ble_name is not None:
        name = args.ble_name.encode("ascii")
        if len(name) > BLE_NAME_LEN - 1:
            ap.error(f"--ble-name max {BLE_NAME_LEN - 1} ASCII chars")
        data[off(BLE_NAME_VA):off(BLE_NAME_VA) + BLE_NAME_LEN] = name + b"\x00" * (BLE_NAME_LEN - len(name))
        print(f"patched BLE name @{BLE_NAME_VA:#x}: {name!r} ({BLE_NAME_LEN} B)")
        changed = True

    if args.force_radio_cfg7:
        o = off(RADIO_CFG_PATCH_VA)
        if bytes(data[o:o + 2]) != RADIO_CFG_ORIG:
            print(f"error: unexpected bytes at {RADIO_CFG_PATCH_VA:#x}: {bytes(data[o:o+2]).hex()}")
            return 1
        data[o:o + 2] = RADIO_CFG_NOP
        print(f"patched radio_cfg bne->nop @{RADIO_CFG_PATCH_VA:#x}")
        changed = True

    if args.debug_string:
        o = off(DEBUG_STR_VA)
        if data[o:o + 13] != b"SetbtName_suc":
            print(f"error: unexpected debug string at {DEBUG_STR_VA:#x}: {bytes(data[o:o+13])!r}")
            return 1
        data[o + 11] = ord("X")
        print(f"patched debug string @{DEBUG_STR_VA:#x}")
        changed = True

    if not changed:
        print("no patches selected")

    if args.plain_out:
        open(args.plain_out, "wb").write(data)
        print("wrote plaintext", args.plain_out)

    with tempfile.NamedTemporaryFile(delete=False, suffix=".bin") as tf:
        tf.write(data)
        tmp = tf.name
    try:
        cmd = [
            sys.executable, args.cryptdo, "encrypt", tmp, "-c", "yichip",
            "-v", "105", "-a", f"{BASE:#x}", "-l", f"{len(data):#x}",
            "-p", "0x9020", "-o", args.output,
        ]
        print("running:", " ".join(cmd))
        subprocess.check_call(cmd)
        print("wrote", args.output)
    finally:
        os.unlink(tmp)


if __name__ == "__main__":
    sys.exit(main())
