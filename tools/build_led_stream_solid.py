#!/usr/bin/env python3
"""Build the Cortex-M0-safe solid-LED variant of the Glassly button-stream image.

Instead of hooking the shared LED-off primitive, this redirects only the single
call to the stock main-LED state machine FUN_0101db70 (from FUN_0101c4a0) to a
Thumb-1 wrapper. When the Glassly custom stream session is active and the BLE
link is up, the wrapper holds the main LED on and clears the blink timer;
otherwise it tail-runs the stock state machine unchanged.
"""
import argparse
import hashlib
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = 0x01018000
DB70 = 0x0101db70
CALL_SITE = 0x0101c4a4       # BL FUN_0101db70 inside FUN_0101c4a0
STUB_VA = 0x0102afb0
STUB_OFF = STUB_VA - BASE
CRYPTO = "ref/8bitdo-ultimate-re/8cryptdo.py"
DEFAULT_BASE = "firmware/micro-glassly-buttons-probe-plain.bin"


def text_section(elf: bytes) -> bytes:
    e_shoff = struct.unpack_from("<I", elf, 0x20)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", elf, 0x2e)
    shstr_off = struct.unpack_from("<I", elf, e_shoff + e_shstrndx * e_shentsize + 0x10)[0]
    for i in range(e_shnum):
        sh = e_shoff + i * e_shentsize
        name_off, _, _, _, off, size = struct.unpack_from("<IIIIII", elf, sh)
        end = elf.index(b"\x00", shstr_off + name_off)
        if elf[shstr_off + name_off:end] == b".text":
            return elf[off:off + size]
    raise ValueError(".text not found")


def encode_bl(addr: int, target: int) -> bytes:
    """Encode a Thumb BL to target (with Thumb bit set)."""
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-plain", default=DEFAULT_BASE)
    ap.add_argument("--asm", default="tools/led_stream_solid.s")
    ap.add_argument("--out-prefix", default="firmware/micro-glassly-led-stream-solid")
    args = ap.parse_args()

    base = bytearray(Path(args.base_plain).read_bytes())
    assert len(base) == 0x13000
    assert not any(base[STUB_OFF:]), "tail stub space not zero"

    off = CALL_SITE - BASE
    if decode_bl_target(BASE, off, base) != DB70:
        raise SystemExit(f"unexpected call target at {CALL_SITE:#x}")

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
    patched[off:off + 4] = encode_bl(CALL_SITE, STUB_VA)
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
    print("patched call site", hex(CALL_SITE), "->", hex(STUB_VA))
    print("stub bytes", len(stub), "plain", plain, hashlib.sha256(patched).hexdigest())
    print("dat  ", dat, hashlib.sha256(dat.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
