#!/usr/bin/env python3
"""Tiny ARM Thumb static-analysis harness for the decrypted 8BitDo images.

Usage:
  python3 tools/disasm.py <image.bin> func <hex_va> [--full]
  python3 tools/disasm.py <image.bin> str <substring>
  python3 tools/disasm.py <image.bin> xref <hex_va>
  python3 tools/disasm.py <image.bin> stats
  python3 tools/disasm.py <image.bin> callers <hex_va>
  python3 tools/disasm.py <image.bin> find <hexbytes-or-ascii>

Addresses are virtual; base defaults to 0x01018000 (override with BASE=...).
"""
import sys, os, re, struct, collections, json
import capstone
from capstone import CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN, CS_OP_IMM, CS_OP_MEM, CS_OP_REG
from capstone.arm import ARM_REG_PC

BASE = int(os.environ.get("BASE", "0x01018000"), 0)
_image_cache = {}


class Image:
    def __init__(self, path, base=BASE):
        self.path = path
        self.data = open(path, "rb").read()
        self.base = base
        self.end = base + len(self.data)
        self.md = capstone.Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
        self.md.detail = True
        self.funcs = {}          # start -> dict
        self.lit_loads = {}      # insn addr -> (reg, value)
        self.insn_text = {}
        self.insns = {}
        self._analyze()

    # ---- helpers -------------------------------------------------------
    def in_range(self, a):
        return self.base <= a < self.end

    def off(self, a):
        return a - self.base

    def word(self, a):
        o = self.off(a)
        if 0 <= o <= len(self.data) - 4:
            return struct.unpack_from("<I", self.data, o)[0]
        return None

    def disasm_from(self, a, maxn=4):
        o = self.off(a)
        return list(self.md.disasm(self.data[o:o + 4 * maxn], a))

    def lit_target(self, insn):
        """If insn is ldr reg,[pc,#imm] return (reg, value, target_disp)."""
        if insn.id != capstone.arm.ARM_INS_LDR or len(insn.operands) < 2:
            return None
        dst, src = insn.operands[0], insn.operands[1]
        if src.type != CS_OP_MEM or src.mem.base != ARM_REG_PC:
            return None
        ea = ((insn.address + 4) & ~3) + src.mem.disp
        val = self.word(ea)
        if val is None:
            return None
        reg = dst.reg if dst.type == CS_OP_REG else None
        return reg, val, ea

    # ---- analysis ------------------------------------------------------
    def _analyze(self):
        # Step 1: recursive traversal from entry to discover functions.
        entries = [self.base]
        # Thumb function pointers stored anywhere in the image (tables, structs).
        for i in range(0, len(self.data) - 3, 2):
            w = struct.unpack_from("<I", self.data, i)[0]
            if (w & 1) and self.in_range(w - 1):
                entries.append(w - 1)
        seen_funcs = set()
        queue = collections.deque(entries)
        # seed: also scan for classic thumb prologues? no; keep entry-driven first
        while queue:
            start = queue.popleft()
            if start in seen_funcs or not self.in_range(start):
                continue
            seen_funcs.add(start)
            work = [start]
            seen = set()
            reglit = {}
            while work:
                a = work.pop()
                if a in seen or not self.in_range(a):
                    continue
                seen.add(a)
                o = self.off(a)
                if o + 2 > len(self.data):
                    continue
                code = self.data[o:o + 4]
                ins = None
                for cand in self.md.disasm(code, a, count=1):
                    ins = cand
                if ins is None:
                    continue
                self.insn_text[a] = f"{ins.mnemonic} {ins.op_str}".strip()
                ll = self.lit_target(ins)
                if ll:
                    reg, val, ea = ll
                    self.lit_loads[a] = (reg, val, ea)
                    if reg is not None:
                        reglit[reg] = val
                elif ins.mnemonic == "adr" and len(ins.operands) >= 2 and ins.operands[1].type == CS_OP_IMM:
                    reg = ins.operands[0].reg if ins.operands[0].type == CS_OP_REG else None
                    val = ins.operands[1].imm
                    self.lit_loads[a] = (reg, val, None)
                    if reg is not None:
                        reglit[reg] = val
                nxt = a + ins.size
                m = ins.mnemonic
                # calls
                if m in ("bl",) and ins.operands and ins.operands[0].type == CS_OP_IMM:
                    t = ins.operands[0].imm
                    if self.in_range(t) and t not in seen_funcs:
                        queue.append(t)
                    if nxt not in seen:
                        work.append(nxt)
                elif m in ("b",) and ins.operands and ins.operands[0].type == CS_OP_IMM:
                    t = ins.operands[0].imm
                    if self.in_range(t):
                        if t not in seen_funcs and (t < start or t > nxt):
                            queue.append(t)
                        work.append(t)  # may be intra-function tail
                    # else stop
                elif m.startswith("b") and m not in ("bkpt", "blx") and ins.operands and ins.operands[0].type == CS_OP_IMM:
                    # conditional branch
                    work.append(ins.operands[0].imm)
                    work.append(nxt)
                elif m in ("bx", "blx") and ins.operands and ins.operands[0].type == CS_OP_REG:
                    reg = ins.operands[0].reg
                    if m == "blx":
                        work.append(nxt)
                    elif reg in reglit:
                        t = reglit[reg] & ~1
                        if self.in_range(t) and t not in seen_funcs:
                            queue.append(t)
                elif m in ("pop", "ldr") and ins.op_str.endswith("pc}") or m == "pop" and "pc" in ins.op_str:
                    if m == "ldr" and ins.operands and ins.operands[0].type == CS_OP_REG and ins.operands[0].reg == ARM_REG_PC:
                        pass
                elif m == "pop" and "pc" in ins.op_str:
                    pass
                elif m in ("svc", "udf", "bkpt"):
                    pass
                else:
                    # normal / branch-with-link-reg etc.
                    if m == "ldr" and ins.operands and ins.operands[0].type == CS_OP_REG and ins.operands[0].reg == ARM_REG_PC:
                        pass
                    else:
                        work.append(nxt)
                        continue
                # after control flow handled above, explicit return cases stop
                if m in ("bx", "pop") and "pc" in ins.op_str:
                    continue
                if m == "ldr" and ins.operands and ins.operands[0].type == CS_OP_REG and ins.operands[0].reg == ARM_REG_PC:
                    continue
            for a in sorted(seen):
                self.insns.setdefault(a, start)
        self.funcs = {f: None for f in seen_funcs}

    # ---- queries -------------------------------------------------------
    def func_range(self, f):
        addrs = sorted(a for a, fn in self.insns.items() if fn == f)
        return (min(addrs), max(addrs)) if addrs else (f, f)

    def disasm_func(self, f, full=False):
        out = []
        addrs = sorted(a for a, fn in self.insns.items() if fn == f)
        for a in addrs:
            t = self.insn_text.get(a, "???")
            extra = ""
            ll = self.lit_loads.get(a)
            if ll:
                reg, val, ea = ll
                tag = ""
                if self.in_range(val):
                    s = self.data[self.off(val):self.off(val) + 40].split(b"\x00")[0]
                    if s and all(32 <= c < 127 for c in s):
                        tag = f'  ; "{s.decode("ascii", "replace")}"'
                    else:
                        tag = f"  ; data@{val:#x}"
                else:
                    tag = f"  ; ={val:#x}"
                extra = tag
            out.append((a, f"{a:08x}:  {t}{extra}"))
        return out

    def refs_to_value(self, val):
        return [a for a, (reg, v, ea) in self.lit_loads.items() if v == val]

    def func_of(self, a):
        return self.insns.get(a)

    def calls_in(self, f):
        calls = []
        for a in sorted(a for a, fn in self.insns.items() if fn == f):
            ins = None
            for cand in self.md.disasm(self.data[self.off(a):self.off(a) + 4], a, count=1):
                ins = cand
            if ins and ins.mnemonic in ("bl", "blx") and ins.operands and ins.operands[0].type == CS_OP_IMM:
                calls.append((a, ins.operands[0].imm))
        return calls

    def strings(self, minlen=4):
        for m in re.finditer(rb"[\x20-\x7e]{%d,}" % minlen, self.data):
            yield self.base + m.start(), m.group().decode("ascii", "replace")


def load(path):
    if path not in _image_cache:
        _image_cache[path] = Image(path)
    return _image_cache[path]


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return
    img = load(sys.argv[1])
    cmd = sys.argv[2]
    if cmd == "func":
        f = int(sys.argv[3], 16)
        if f not in img.funcs:
            # allow address inside function
            fn = img.func_of(f)
            if fn is None:
                print(f"{f:#x} is not inside a discovered function")
                return
            f = fn
        rows = img.disasm_func(f)
        print(f"; function {f:#010x}  (0x{len(rows)} insns)")
        for a, line in rows:
            print(line)
        calls = img.calls_in(f)
        if calls:
            print("; calls:", ", ".join(f"{t:#010x}" for _, t in calls))
        # literal refs to strings/data
        for a, line in rows:
            if " ; " in line and ("\"" in line or "data@" in line):
                pass
    elif cmd == "str":
        pat = sys.argv[3]
        r = re.compile(pat, re.I)
        for a, s in img.strings():
            if r.search(s):
                fns = sorted({img.func_of(x) for x in img.refs_to_value(a) if img.func_of(x)})
                fns = [f"{x:#x}" for x in fns if x]
                print(f"{a:#010x} +{img.off(a):05x}  {s[:100]!r}  xref_funcs={fns}")
    elif cmd == "xref":
        val = int(sys.argv[3], 16)
        addrs = img.refs_to_value(val)
        for a in addrs:
            f = img.func_of(a)
            print(f"insn {a:#010x} in func {f if f is None else hex(f)}: {img.insn_text.get(a)}")
        if not addrs:
            print("no literal refs")
    elif cmd == "callers":
        t = int(sys.argv[3], 16)
        for f in sorted(img.funcs):
            for a, dst in img.calls_in(f):
                if dst == t:
                    print(f"func {f:#010x} @ {a:#010x}")
    elif cmd == "find":
        needle = sys.argv[3]
        b = bytes.fromhex(needle) if re.fullmatch(r"[0-9a-fA-F]+", needle) and len(needle) % 2 == 0 else needle.encode()
        for m in re.finditer(re.escape(b), img.data):
            a = img.base + m.start()
            print(f"{a:#010x} (+{m.start():#x})")
    elif cmd == "stats":
        print("image", img.path, "base", hex(img.base), "size", len(img.data), "end", hex(img.end))
        print("funcs discovered:", len(img.funcs), "insns:", len(img.insns), "lit loads:", len(img.lit_loads))
        # calls outside image = ROM/import-like targets
        ext = collections.Counter()
        for f in img.funcs:
            for a, t in img.calls_in(f):
                if not img.in_range(t):
                    ext[t] += 1
        print("external call targets:", len(ext))
        for t, c in ext.most_common(25):
            print(f"  {t:#010x} x{c}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
