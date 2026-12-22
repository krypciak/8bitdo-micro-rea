#!/usr/bin/env python3
"""Generate web/patch_v22.js deterministically from build_v22.py.

Usage:
  python3 web/gen_patch_js.py          # writes web/patch_v22.js
  python3 web/gen_patch_js.py --check  # exits non-zero if web/patch_v22.js is out of date
"""
import argparse
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import build_v22  # noqa: E402
from thumb_asm import assemble, assemble_raw, t_bl  # noqa: E402


def render_patch_js():
    sentinel_mac = "02:11:22:33:44:55"
    sentinel_pid = 0x2066
    pool = build_v22.build_pool(sentinel_mac, sentinel_pid)
    mod_bytes, labels = assemble(build_v22.BASE, build_v22.prog, pool)

    # Verify exact offsets of MAC_W0, MAC_W1, and wake_pid inside the assembled 824-byte module
    mac_w0_bytes = struct.pack("<I", pool["MAC_W0"])
    mac_w1_bytes = struct.pack("<I", pool["MAC_W1"])
    adv_w3_bytes = struct.pack("<I", pool["ADV_W3"])

    off_mac_w0 = mod_bytes.find(mac_w0_bytes)
    off_mac_w1 = mod_bytes.find(mac_w1_bytes)
    off_adv_w3 = mod_bytes.find(adv_w3_bytes)

    assert off_mac_w0 >= 0 and mod_bytes.count(mac_w0_bytes) == 1, "MAC_W0 offset not unique"
    assert off_mac_w1 == off_mac_w0 + 4 and mod_bytes.count(mac_w1_bytes) == 1, "MAC_W1 offset mismatch"
    assert off_adv_w3 >= 0 and mod_bytes.count(adv_w3_bytes) == 1, "ADV_W3 offset not unique"

    # Cross-check by changing MAC & both bytes of PID and asserting ONLY those exact bytes change
    pool2 = build_v22.build_pool("AA:BB:CC:DD:EE:FF", 0x3412)
    mod2, _ = assemble(build_v22.BASE, build_v22.prog, pool2)
    diffs = [i for i in range(len(mod_bytes)) if mod_bytes[i] != mod2[i]]
    expected_diffs = sorted(
        list(range(off_mac_w0, off_mac_w0 + 6)) + list(range(off_adv_w3, off_adv_w3 + 2))
    )
    assert diffs == expected_diffs, f"Unexpected diff offsets: {diffs} != {expected_diffs}"

    # Zero out the 6 MAC bytes in the committed template so no MAC sits in source
    tpl = bytearray(mod_bytes)
    tpl[off_mac_w0:off_mac_w0 + 6] = b"\x00" * 6

    hooks_js = []
    for hook_addr, expected_old_target, new_target, name in build_v22._build_hooks(labels):
        off = hook_addr - 0x01018000
        exp_bl, _ = assemble_raw(hook_addr, [t_bl(expected_old_target)], {})
        new_bl, _ = assemble_raw(hook_addr, [t_bl(new_target)], {})
        hooks_js.append(
            f"  {{ name: {name!r}, off: 0x{off:05x}, "
            f"expectedOld: [{', '.join(f'0x{b:02x}' for b in exp_bl)}], "
            f"patchBl: [{', '.join(f'0x{b:02x}' for b in new_bl)}] }},"
        )

    hex_lines = []
    for i in range(0, len(tpl), 16):
        chunk = tpl[i:i + 16]
        hex_lines.append("  " + ", ".join(f"0x{b:02x}" for b in chunk) + ",")

    return f"""// AUTO-GENERATED from build_v22.py by web/gen_patch_js.py — DO NOT EDIT BY HAND.
// Regenerate with: python3 web/gen_patch_js.py

export const EXPECTED_STOCK_SHA256 = "{build_v22.EXPECTED_STOCK_SHA256}";
export const FLASH_BASE = 0x01018000;
export const FLASH_LEN = 131072;
export const MODEL_MARKER_OFF = 0x18e8c;
export const CAVE_OFF = 0x{build_v22.BASE - 0x01018000:05x};
export const OFF_MAC_LE = {off_mac_w0};
export const OFF_WAKE_PID = {off_adv_w3};

export const WAKE_PID_ALIASES = {{
  "joycon-l": 0x2066,
  "joycon-r": 0x2067,
  "pro2": 0x2069,
}};

const MODULE_TEMPLATE = new Uint8Array([
{chr(10).join(hex_lines)}
]);

const HOOKS = [
{chr(10).join(hooks_js)}
];

export function parseMac(macStr) {{
  const cleaned = String(macStr ?? "").trim().replace(/[:\\-\\s]/g, "");
  if (!/^[0-9a-fA-F]{{12}}$/.test(cleaned)) {{
    throw new Error(`Invalid BLE MAC address: "${{macStr}}" (expected AA:BB:CC:DD:EE:FF)`);
  }}
  const be = new Uint8Array(6);
  for (let i = 0; i < 6; i++) {{
    be[i] = parseInt(cleaned.slice(i * 2, i * 2 + 2), 16);
  }}
  const allZero = be.every((b) => b === 0x00);
  const allFF = be.every((b) => b === 0xff);
  if (allZero || allFF) {{
    throw new Error(`Refusing blank/broadcast BLE MAC address: "${{macStr}}"`);
  }}
  const le = new Uint8Array(6);
  for (let i = 0; i < 6; i++) {{
    le[i] = be[5 - i];
  }}
  const canonical = Array.from(be, (b) => b.toString(16).padStart(2, "0").toUpperCase()).join(":");
  return {{ be, le, canonical }};
}}

export function parsePid(pidInput) {{
  if (typeof pidInput === "number") {{
    if (!Number.isInteger(pidInput) || pidInput < 0 || pidInput > 0xffff) {{
      throw new Error(`--wake-pid out of 16-bit range: ${{pidInput}}`);
    }}
    return pidInput;
  }}
  const s = String(pidInput ?? "0x2066").trim().toLowerCase();
  if (Object.prototype.hasOwnProperty.call(WAKE_PID_ALIASES, s)) {{
    return WAKE_PID_ALIASES[s];
  }}
  const val = s.startsWith("0x") || /^[0-9a-f]{{4}}$/.test(s) ? parseInt(s, 16) : Number(s);
  if (!Number.isInteger(val) || val < 0 || val > 0xffff) {{
    throw new Error(`Invalid wake PID: "${{pidInput}}"`);
  }}
  return val;
}}

export function verify80naMarker(bytes) {{
  if (!(bytes instanceof Uint8Array) || bytes.length !== FLASH_LEN) {{
    throw new Error(`Expected ${{FLASH_LEN}} B firmware image, got ${{bytes?.length ?? 0}} B`);
  }}
  const expected = [0x38, 0x30, 0x4e, 0x41, 0x00, 0x00]; // "80NA\\0\\0"
  for (let i = 0; i < expected.length; i++) {{
    if (bytes[MODEL_MARKER_OFF + i] !== expected[i]) {{
      throw new Error("Missing 80NA model identifier at offset 0x18E8C");
    }}
  }}
}}

export function patchStockImage(stockBytes, wakeMac, wakePid = 0x2066) {{
  if (!(stockBytes instanceof Uint8Array) || stockBytes.length !== FLASH_LEN) {{
    throw new Error(`Expected ${{FLASH_LEN}} B stock dump, got ${{stockBytes?.length ?? 0}} B`);
  }}
  const {{ le: macLe, canonical }} = parseMac(wakeMac);
  const pid = parsePid(wakePid);

  const out = new Uint8Array(stockBytes);
  for (let i = 0; i < MODULE_TEMPLATE.length; i++) {{
    if (out[CAVE_OFF + i] !== 0xff) {{
      throw new Error("Code cave not clean 0xFF!");
    }}
  }}

  for (const h of HOOKS) {{
    for (let i = 0; i < 4; i++) {{
      if (out[h.off + i] !== h.expectedOld[i]) {{
        throw new Error(`Original instruction mismatch at 0x${{(FLASH_BASE + h.off).toString(16)}} (${{h.name}})`);
      }}
    }}
    out.set(h.patchBl, h.off);
  }}

  const mod = new Uint8Array(MODULE_TEMPLATE);
  mod.set(macLe, OFF_MAC_LE);
  mod[OFF_WAKE_PID] = pid & 0xff;
  mod[OFF_WAKE_PID + 1] = (pid >> 8) & 0xff;
  out.set(mod, CAVE_OFF);

  return {{
    patched: out,
    canonicalMac: canonical,
    wakePid: pid,
    moduleSize: mod.length,
    hookCount: HOOKS.length,
  }};
}}
"""


def main():
    parser = argparse.ArgumentParser(description="Generate or verify web/patch_v22.js from build_v22.py")
    parser.add_argument("--check", action="store_true", help="Fail if web/patch_v22.js differs from generated output")
    args = parser.parse_args()

    out_path = os.path.join(ROOT, "web", "patch_v22.js")
    content = render_patch_js()

    if args.check:
        if not os.path.isfile(out_path):
            sys.stderr.write(f"ERROR: {out_path} does not exist.\n")
            sys.exit(1)
        with open(out_path, "r", encoding="utf-8") as f:
            current = f.read()
        if current != content:
            sys.stderr.write("ERROR: web/patch_v22.js is out of sync with build_v22.py! Run: python3 web/gen_patch_js.py\n")
            sys.exit(1)
        print("web/patch_v22.js is in sync with build_v22.py")
        return

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Wrote {out_path} ({len(content)} chars)")


if __name__ == "__main__":
    main()
