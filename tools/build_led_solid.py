#!/usr/bin/env python3
"""Build an LED-solid variant on top of the Glassly button-stream plaintext.

Reads a stock v1.05 plaintext (or the built Glassly buttons-probe plaintext),
applies the LED-off hook from tools/led_solid.s, verifies only the expected
offsets changed, and emits encrypted .dat + enc-body + plaintext files.
"""
import argparse
import hashlib
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = 0x01018000
HOOK_VA = 0x0101c1c4
HOOK_ORIG = bytes.fromhex("70b50646")  # push {r4,r5,r6,lr}; mov r6,r0
STUB_VA = 0x0102afb0
STUB_OFF = STUB_VA - BASE
CRYPTO = "ref/8bitdo-ultimate-re/8cryptdo.py"


def text_section(elf_bytes: bytes) -> bytes:
    # Minimal ELF32 section parser for .text (same approach as Glassly elf_text.py)
    assert elf_bytes[:4] == b"\x7fELF"
    e_shoff = struct.unpack_from("<I", elf_bytes, 0x20)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", elf_bytes, 0x2e)
    shstr_off = struct.unpack_from("<I", elf_bytes, e_shoff + e_shstrndx * e_shentsize + 0x10)[0]
    for i in range(e_shnum):
        sh = e_shoff + i * e_shentsize
        name_off, _, _, _, off, size = struct.unpack_from("<IIIIII", elf_bytes, sh)
        end = elf_bytes.index(b"\x00", shstr_off + name_off)
        name = elf_bytes[shstr_off + name_off:end]
        if name == b".text":
            return elf_bytes[off:off + size]
    raise ValueError(".text not found")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-plain", default="build/buttons-probe/yichip.bin",
                    help="Glassly button-stream plaintext (77,824 B)")
    ap.add_argument("--asm", default="tools/led_solid.s")
    ap.add_argument("--out-prefix", default="firmware/micro-glassly-led-solid")
    args = ap.parse_args()

    base = bytearray(Path(args.base_plain).read_bytes())
    assert len(base) == 0x13000, f"unexpected base size {len(base):#x}"
    assert base[HOOK_VA - BASE:HOOK_VA - BASE + 4] == HOOK_ORIG, "LED-off hook bytes changed"
    assert not any(base[STUB_OFF:]), "stub tail is not zero"

    with tempfile.NamedTemporaryFile(suffix=".o", delete=False) as tf:
        obj = tf.name
    subprocess.run([
        "clang", "--target=armv7m-none-eabi", "-mcpu=cortex-m3", "-mthumb",
        "-c", args.asm, "-o", obj,
    ], check=True)
    code = text_section(Path(obj).read_bytes())
    Path(obj).unlink()

    assert len(code) <= 0x12e50 + 432, "code exceeds stock-cleared tail"
    # Copy only hook + stub ranges, leaving the rest of the base intact.
    patched = bytearray(base)
    hook_end = HOOK_VA - BASE + 4
    patched[HOOK_VA - BASE:hook_end] = code[HOOK_VA - BASE:hook_end]
    patched[STUB_OFF:len(code)] = code[STUB_OFF:len(code)]

    plain = Path(args.out_prefix + "-plain.bin")
    plain.write_bytes(patched)
    dat = Path(args.out_prefix + ".dat")
    subprocess.check_call([
        sys.executable, CRYPTO, "encrypt", str(plain), "-c", "yichip",
        "-v", "105", "-a", "0x01018000", "-l", "0x13000", "-p", "0x9020",
        "-o", str(dat),
    ])
    Path(args.out_prefix + "-enc-body.bin").write_bytes(dat.read_bytes()[28:])
    print("plain", plain, hashlib.sha256(patched).hexdigest())
    print("dat  ", dat, hashlib.sha256(dat.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
