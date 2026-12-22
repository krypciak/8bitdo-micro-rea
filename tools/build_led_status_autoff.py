#!/usr/bin/env python3
"""Build the final Cortex-M0-safe status-LED-solid + auto-power-off variant.

The visible status LED during the custom BLE stream is driven through
FUN_01023c94(port_mask, pattern_mask) by the stock LED animation engine (timer
0x22034 callback FUN_01025104). While the Glassly stream session is active and
the BLE link is up, every BL to FUN_01023c94 is redirected to a Thumb-1 wrapper
that forces (7, 4) = channel 2 steady on (the same pattern the stock animation
engine uses for an HID-connected link). The wrapper also latches that a stream
link was active in reserved RAM at 0x00022640; once the BLE link leaves state 2
(disconnect), it calls the stock power-off routine FUN_01023c68 instead of
returning to blinking/advertising.

FUN_0101db70 and the rest of the stock timer/LED state machine are untouched.
"""
import argparse
import hashlib
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = 0x01018000
TARGET = 0x01023C94
STUB_VA = 0x0102AFB0
STUB_OFF = STUB_VA - BASE
CRYPTO = "ref/8bitdo-ultimate-re/8cryptdo.py"
DEFAULT_BASE = "firmware/micro-glassly-buttons-probe-plain.bin"


def text_section(elf: bytes) -> bytes:
    e_shoff = struct.unpack_from("<I", elf, 0x20)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", elf, 0x2E)
    shstr_off = struct.unpack_from("<I", elf, e_shoff + e_shstrndx * e_shentsize + 0x10)[0]
    for i in range(e_shnum):
        sh = e_shoff + i * e_shentsize
        name_off, _, _, _, off, size = struct.unpack_from("<IIIIII", elf, sh)
        end = elf.index(b"\x00", shstr_off + name_off)
        if elf[shstr_off + name_off:end] == b".text":
            return elf[off:off + size]
    raise ValueError(".text not found")


def encode_bl(addr: int, target: int) -> bytes:
    delta = (target | 1) - (addr + 4)
    if not (-0x400000 <= delta < 0x400000):
        raise ValueError(f"BL out of range: {addr:#x} -> {target:#x}")
    imm = delta & 0x3FFFFF
    s = (imm >> 24) & 1
    i1 = (imm >> 23) & 1
    i2 = (imm >> 22) & 1
    imm10 = (imm >> 12) & 0x3FF
    imm11 = (imm >> 1) & 0x7FF
    j1 = 1 ^ (i1 ^ s)
    j2 = 1 ^ (i2 ^ s)
    h0 = 0xF000 | (s << 10) | imm10
    h1 = 0xD000 | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<HH", h0, h1)


def decode_bl_target(base: int, off: int, data: bytes) -> int:
    h0, h1 = struct.unpack_from("<HH", data, off)
    if (h0 & 0xF800) != 0xF000 or (h1 & 0xD000) != 0xD000:
        raise ValueError(f"not a BL at {base + off:#x}")
    s = (h0 >> 10) & 1
    imm10 = h0 & 0x3FF
    j1 = (h1 >> 13) & 1
    j2 = (h1 >> 11) & 1
    imm11 = h1 & 0x7FF
    i1 = 1 - (j1 ^ s)
    i2 = 1 - (j2 ^ s)
    imm = (s << 24) | (i1 << 23) | (i2 << 22) | (imm10 << 12) | (imm11 << 1)
    if s:
        imm -= 1 << 25
    return (base + off + 4 + imm) & ~1


def find_bl_sites(base: bytes, target: int) -> list[int]:
    sites = []
    for off in range(0, len(base) - 4, 2):
        try:
            if decode_bl_target(BASE, off, base) == target:
                sites.append(BASE + off)
        except ValueError:
            continue
    return sites


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-plain", default=DEFAULT_BASE)
    ap.add_argument("--asm", default="tools/led_status_autoff.s")
    ap.add_argument("--out-prefix", default="firmware/micro-glassly-led-status-autoff")
    args = ap.parse_args()

    base = bytearray(Path(args.base_plain).read_bytes())
    assert len(base) == 0x13000
    assert not any(base[STUB_OFF:]), "tail stub space not zero"

    sites = find_bl_sites(base, TARGET)
    if len(sites) != 32:
        raise SystemExit(f"unexpected BL site count: {len(sites)}")

    with tempfile.NamedTemporaryFile(suffix=".o", delete=False) as tf:
        obj = tf.name
    subprocess.run([
        "clang", "--target=armv7m-none-eabi", "-mcpu=cortex-m0", "-mthumb",
        "-c", args.asm, "-o", obj,
    ], check=True)
    full = text_section(Path(obj).read_bytes())
    Path(obj).unlink()
    assert not any(full[:STUB_OFF]), "unexpected bytes before stub origin"
    stub = full[STUB_OFF:]
    assert len(stub) <= 0x50, f"stub too large: {len(stub)}"

    patched = bytearray(base)
    for site in sites:
        off = site - BASE
        patched[off:off + 4] = encode_bl(site, STUB_VA)
    patched[STUB_OFF:STUB_OFF + len(stub)] = stub

    plain = Path(args.out_prefix + "-plain.bin")
    plain.write_bytes(patched)
    dat = Path(args.out_prefix + ".dat")
    subprocess.check_call([
        sys.executable, CRYPTO, "encrypt", str(plain), "-c", "yichip",
        "-v", "105", "-a", "0x01018000", "-l", "0x13000", "-p", "0x9020",
        "-o", str(dat),
    ])
    Path(args.out_prefix + "-enc-body.bin").write_bytes(dat.read_bytes()[28:])
    print("patched", len(sites), "BL sites ->", hex(STUB_VA))
    print("stub bytes", len(stub), "plain", plain, hashlib.sha256(patched).hexdigest())
    print("dat  ", dat, hashlib.sha256(dat.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
