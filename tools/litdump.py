#!/usr/bin/env python3
"""Dump disassembly of functions with resolved literal loads and data blobs.

Usage: python3 tools/litdump.py <image.bin> <hex_va> [<hex_va> ...]
"""
import sys, re, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from disasm import Image


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return
    img = Image(sys.argv[1])
    for x in sys.argv[2:]:
        f = int(x, 16)
        if f in img.funcs:
            fn = f
        else:
            fn = img.func_of(f)
        if fn is None:
            print(f"\n=== {f:#010x} (not in any discovered function) ===")
            continue
        print(f"\n=== {fn:#010x} ===")
        for a in sorted(a for a, fn2 in img.insns.items() if fn2 == fn):
            t = img.insn_text.get(a, "???")
            ll = img.lit_loads.get(a)
            extra = ""
            if ll:
                reg, val, ea = ll
                extra = f"  ; {reg}=0x{val:x}"
                if img.in_range(val):
                    o = img.off(val)
                    b = img.data[o:o + 16]
                    asc = "".join(chr(c) if 32 <= c < 127 else "." for c in b)
                    extra += f" @img[{b.hex()}|{asc}]"
            print(f"  {a:#010x}: {t}{extra}")


if __name__ == "__main__":
    main()
