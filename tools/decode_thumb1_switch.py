#!/usr/bin/env python3
"""Decode Thumb-1 inline jump tables used in the 8BitDo Micro firmware.

Two forms are supported:

1. `__gnu_thumb1_case_uqi`-style helper (BL to helper; bytes immediately after
   the BL are `[count][offset_byte ...]`, branch target = base + 1 + 2*offset):
       python3 tools/decode_thumb1_switch.py <image.bin> helper <table_va> [--event-base N]
   (`table_va` is the address of the byte immediately after the BL.)

2. PC-relative halfword table (`lsls r3,r0,#1; add r3,pc; ldrh r3,[r3,#4]`):
       python3 tools/decode_thumb1_switch.py <image.bin> pcrel <table_va> <base_pc_va> <count>

VA = 0x01018000 + file offset.
"""
import struct
import sys


def load(path):
    data = open(path, "rb").read()
    return data, 0x01018000


def decode_helper(data, base, table_va):
    off = table_va - base
    cnt = data[off]
    print(f"table@{table_va:#x}: count/default={cnt}")
    for i in range(cnt + 1):
        e = data[off + 1 + i]
        tgt = base + off + 1 + e * 2
        print(f"  idx {i:#04x} -> raw {tgt:#x} (code {tgt - 1:#x})")
    return cnt


def decode_pcrel(data, base, table_va, base_pc_va, count):
    off = table_va - base
    for i in range(count):
        val = struct.unpack_from("<H", data, off + i * 2)[0]
        tgt = base_pc_va + val * 2
        print(f"  idx {i:#04x} -> {tgt:#x}")


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return
    data, base = load(sys.argv[1])
    mode = sys.argv[2]
    if mode == "helper":
        decode_helper(data, base, int(sys.argv[3], 0))
    elif mode == "pcrel":
        if len(sys.argv) < 6:
            print(__doc__)
            return
        decode_pcrel(data, base, int(sys.argv[3], 0), int(sys.argv[4], 0), int(sys.argv[5], 0))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
