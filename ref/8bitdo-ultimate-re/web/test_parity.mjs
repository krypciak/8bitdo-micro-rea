#!/usr/bin/env node
// Offline bit-for-bit parity test between Python build_v22.py/8cryptdo.py and JS web/patch_v22.js + web/cryptdo.js.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { crc16Modbus, normalizeInputReport } from "./boot_webhid.js";
import { buildYichipSection, decryptYichipBody } from "./cryptdo.js";
import {
  CAVE_OFF,
  FLASH_LEN,
  MODEL_MARKER_OFF,
  parseMac,
  parsePid,
  patchStockImage,
  verify80naMarker,
} from "./patch_v22.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.dirname(__dirname);

function sha256(bytes) {
  return createHash("sha256").update(bytes).digest("hex");
}

function runPyBuild(stockPath, wakeMac, wakePid, outDir) {
  execFileSync(
    "python3",
    [
      path.join(ROOT, "build_v22.py"),
      "-i",
      stockPath,
      "-o",
      outDir,
      "--wake-mac",
      wakeMac,
      "--wake-pid",
      String(wakePid),
      "--allow-unknown-stock",
    ],
    { stdio: "pipe" }
  );
  return {
    plain: new Uint8Array(fs.readFileSync(path.join(outDir, "fw111_v22.bin"))),
    body: new Uint8Array(fs.readFileSync(path.join(outDir, "v22_enc_body.bin"))),
    dat: new Uint8Array(fs.readFileSync(path.join(outDir, "v22_enc.dat"))),
  };
}

function buildSyntheticStock(tmpDir) {
  const synthPath = path.join(tmpDir, "synth_stock.bin");
  execFileSync(
    "python3",
    [
      "-c",
      `
import sys
sys.path.insert(0, ${JSON.stringify(ROOT)})
import build_v22
from thumb_asm import assemble, assemble_raw, t_bl
_, labels = assemble(build_v22.BASE, build_v22.prog, build_v22.build_pool("02:11:22:33:44:55", 0x2066))
synth = bytearray(b"\\xff" * 131072)
synth[0x18e8c:0x18e92] = b"80NA\\x00\\x00"
for hook_addr, expected_old_target, _, _ in build_v22._build_hooks(labels):
    off = hook_addr - 0x01018000
    bl, _ = assemble_raw(hook_addr, [t_bl(expected_old_target)], {})
    synth[off:off + 4] = bl
with open(${JSON.stringify(synthPath)}, "wb") as f:
    f.write(synth)
`,
    ],
    { stdio: "pipe" }
  );
  return { path: synthPath, bytes: new Uint8Array(fs.readFileSync(synthPath)) };
}

function testParityAgainstStock(stockPath, stockBytes, label) {
  const tmpOut = fs.mkdtempSync(path.join(os.tmpdir(), "v22-parity-"));
  try {
    verify80naMarker(stockBytes);
    const vectors = [
      { mac: "02:11:22:33:44:55", pid: "joycon-l" },
      { mac: "AA:BB:CC:DD:EE:01", pid: "joycon-r" },
      { mac: "12:34:56:78:9A:BC", pid: "pro2" },
    ];
    for (const v of vectors) {
      const py = runPyBuild(stockPath, v.mac, v.pid, tmpOut);
      const jsPatch = patchStockImage(stockBytes, v.mac, v.pid);
      const jsEnc = buildYichipSection(jsPatch.patched, { version: 111, pid: 0 });

      assert.equal(sha256(jsPatch.patched), sha256(py.plain), `${label} plain SHA mismatch for ${v.mac}/${v.pid}`);
      assert.equal(sha256(jsEnc.encBody), sha256(py.body), `${label} body SHA mismatch for ${v.mac}/${v.pid}`);
      assert.equal(sha256(jsEnc.encDat), sha256(py.dat), `${label} dat SHA mismatch for ${v.mac}/${v.pid}`);
      assert.equal(sha256(decryptYichipBody(jsEnc.encBody)), sha256(py.plain), `${label} decrypt roundtrip mismatch`);
    }
    console.log(`[ok] bit-for-bit Python == JS parity on ${label} (${vectors.length} MAC/PID vectors)`);
  } finally {
    fs.rmSync(tmpOut, { recursive: true, force: true });
  }
}

function testNegativeGuards(synthBytes) {
  assert.throws(() => parseMac("00:00:00:00:00:00"), /blank\/broadcast/);
  assert.throws(() => parseMac("FF:FF:FF:FF:FF:FF"), /blank\/broadcast/);
  assert.throws(() => parseMac("not-a-mac"), /Invalid BLE MAC/);
  assert.equal(parsePid("joycon-l"), 0x2066);
  assert.equal(parsePid("joycon-r"), 0x2067);
  assert.equal(parsePid("pro2"), 0x2069);

  assert.throws(() => patchStockImage(new Uint8Array(64), "02:11:22:33:44:55"), /Expected 131072/);

  const badMarker = new Uint8Array(synthBytes);
  badMarker[MODEL_MARKER_OFF] = 0x00;
  assert.throws(() => verify80naMarker(badMarker), /80NA/);

  const badCave = new Uint8Array(synthBytes);
  badCave[CAVE_OFF] = 0x00;
  assert.throws(() => patchStockImage(badCave, "02:11:22:33:44:55"), /Code cave not clean/);

  const badHook = new Uint8Array(synthBytes);
  badHook[0x0101b880 - 0x01018000] ^= 0xff;
  assert.throws(() => patchStockImage(badHook, "02:11:22:33:44:55"), /Original instruction mismatch/);

  // Verify CRC-16/Modbus against known test vector "123456789" -> 0x4B37
  const ascii = new TextEncoder().encode("123456789");
  assert.equal(crc16Modbus(ascii), 0x4b37, "CRC16 Modbus mismatch");

  // Verify WebHID inputreport normalization for standard 63B (no leading 00/05) and 64B (with 00 05)
  const raw62 = new Uint8Array(62);
  raw62[0] = 0x00; raw62[1] = 0x00; raw62[2] = 0x04; raw62[3] = 0x00;
  const n1 = normalizeInputReport(5, raw62);
  assert.equal(n1[0], 0x00);
  assert.equal(n1[1], 0x05);
  assert.equal(n1[4], 0x04);

  const raw64 = new Uint8Array(64);
  raw64[0] = 0x00; raw64[1] = 0x05; raw64[4] = 0x03;
  const n2 = normalizeInputReport(5, raw64);
  assert.equal(n2[4], 0x03);

  console.log("[ok] negative guards, CRC-16/Modbus, and WebHID input normalization");
}

const tmpSynth = fs.mkdtempSync(path.join(os.tmpdir(), "v22-synth-"));
try {
  const synth = buildSyntheticStock(tmpSynth);
  testNegativeGuards(synth.bytes);
  testParityAgainstStock(synth.path, synth.bytes, "synthetic-128KB");

  // Optional --stock <path> for local verification against a real stock 1.11 dump
  const stockIdx = process.argv.indexOf("--stock");
  if (stockIdx !== -1 && process.argv[stockIdx + 1]) {
    const p = process.argv[stockIdx + 1];
    const b = new Uint8Array(fs.readFileSync(p));
    assert.equal(b.length, FLASH_LEN);
    testParityAgainstStock(p, b, path.basename(p));
  }
} finally {
  fs.rmSync(tmpSynth, { recursive: true, force: true });
}
