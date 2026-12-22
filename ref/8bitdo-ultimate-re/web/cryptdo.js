// 1:1 JS port of the YiChip cipher from 8cryptdo.py (MIT License, AeroModes)
// Keeps exact unsigned 32-bit semantics using Math.imul and >>> 0.

export const BLOCK = 128;
export const HEADER_SIZE = 28;
export const YICHIP_BASE_ADDR = 0x01018000;

const SEED_TABLE = new Uint16Array([
  0xf428, 0x50c3, 0x3071, 0x722a, 0x848d, 0x0dd7, 0x5b3e, 0x56ef, 0x3ad3,
  0x510a, 0x0147, 0x417a, 0x886c, 0x12ae, 0x3c9c, 0x5dd3, 0x2d6e, 0x615b,
  0xd68b, 0x5bcc, 0xd3e3, 0x2d48, 0xc15b, 0xa342, 0x5e54, 0x4d90, 0xaf30,
  0x7a74, 0x05a8, 0x5e0b, 0x53b4, 0xc56a, 0xdb56, 0x6f88, 0x367e, 0x3814,
  0x4e53, 0x184e, 0x2227, 0x0024, 0x7705, 0x4fd0, 0x42ae, 0x71c5, 0x5004,
  0xbff0, 0x1e71, 0x3330, 0xf02a, 0x470b, 0x4142, 0x2ea0, 0x56ec, 0x424f,
  0x7982, 0x1361, 0xd7c3, 0x0dc8, 0x1552, 0x5537, 0xa2b9, 0x4e96, 0x7243,
  0xa00a, 0xc620, 0xed93, 0xe24f, 0x82dc, 0x0be4, 0x240b, 0x7118, 0xdd34,
  0xf0d2, 0xe406, 0x7f07, 0xf800, 0x327b, 0xdb9c, 0x547a, 0xfcc2, 0x8835,
  0x539a, 0x320d, 0xf492, 0xe6ec, 0x26bc, 0x6fc3, 0xa9c8, 0x00e9, 0xc11b,
  0xd224, 0x199a, 0x2484, 0x1f47, 0xce36, 0x2f14, 0x9972, 0x6801, 0x6c86,
  0x5c33, 0x8274, 0x0e1f, 0xf5f6, 0x885f, 0x02b3, 0x9605, 0x39bc, 0xdbbd,
  0x9e2d, 0xed7d, 0x5968, 0xe436, 0xa8dd, 0x1981, 0x5b9a, 0x93f4, 0x91d5,
  0x4cbe, 0x5cfc, 0x8fc3, 0x1484, 0x101c, 0x4251, 0x17bf, 0xfb91, 0xf156,
  0x0b4a, 0x2205, 0x949f, 0x1e4e, 0xc9f0, 0xb66c, 0xaccf, 0x5c44, 0xe3bb,
  0x5bfd, 0xf3ec, 0xa47c, 0x6bc8, 0x46b3, 0xb5cd, 0xd223, 0x7022, 0x046f,
  0xb7c8, 0x0b51, 0xd416, 0x5041, 0x95d1, 0xb7f0, 0x456f, 0xec16, 0xe119,
  0x8bd4, 0x43ad, 0xc04f, 0x16b2, 0x802d, 0xd7e2, 0x16ac, 0x833f, 0x1660,
  0x993e, 0xd4f4, 0x9ac7, 0xe9a1, 0x12a5, 0x0504, 0x931e, 0xecc2, 0x157d,
  0xe013, 0x8562, 0x8693, 0x9237, 0xd7f7, 0xc59d, 0xeac2, 0x7cd0, 0xba88,
  0x5bd1, 0x09b5, 0x9c15, 0xacc0, 0xaa02, 0x0fde, 0x434d, 0xe9e5, 0x8be7,
  0x601e, 0x8b55, 0x2e39, 0x1c1d, 0x0cdc, 0x1e81, 0xe405, 0x82af, 0xf6c2,
  0x53e9, 0x3e0a, 0x09dd, 0x173e, 0xa207, 0xd23d, 0x5ddf, 0x182e, 0x1a62,
  0xc02e, 0xedb9, 0x0d6a, 0x6687, 0x37b4, 0x1edc, 0xeacd, 0xc515, 0x495b,
  0x39b2, 0x9972, 0x9e49, 0xac4e, 0xd364, 0x96b7, 0xbbb5, 0x412e, 0x8bb7,
  0xa647, 0x3a9c, 0x93cf, 0x0ad3, 0x388c, 0x9c1c, 0x8268, 0x0bcd, 0xc814,
  0x6521, 0x608a, 0x7120, 0xdbca, 0xd2d0, 0xfa37, 0xc9a5, 0x56c8, 0x2066,
  0xf8c9, 0x1872, 0x352b, 0x1908, 0x991e, 0xa478, 0x45a3, 0x0e8c, 0x2486,
  0xe293, 0x8d55, 0x2912, 0x2129,
]);

const YICHIP_STEP = 0xee97fafa;
const YICHIP_CHAIN_ROT = 18;
const YICHIP_MASK_ROT = 16;
const YICHIP_A_MUL = 0x01200210;
const MIRROR_XOR = 0xf9;
const INDEX_XOR = [
  [0x00, 0x82, 0x83, 0x81, 0x03, 0x81, 0x83, 0x81],
  [0x86, 0x83, 0x81, 0x82, 0x03, 0x05, 0x82, 0x82],
];

function rotr32(x, r) {
  const shift = r & 31;
  const u = x >>> 0;
  return shift === 0 ? u : ((u >>> shift) | (u << (32 - shift))) >>> 0;
}

function seedIndex(e) {
  return (e ^ INDEX_XOR[e >>> 7][e & 7]) & 0xff;
}

function yichipBlockBase(block) {
  return (Math.imul(block, YICHIP_A_MUL) + (block >>> 8)) >>> 0;
}

function yichipBlockKey(block) {
  const e = (block + (block >>> 8)) & 0xff;
  return (((SEED_TABLE[seedIndex(e)] << 16) >>> 0) | SEED_TABLE[seedIndex(e ^ MIRROR_XOR)]) >>> 0;
}

function yichipKeystream(block, pos) {
  const counter = (yichipBlockBase(block) + Math.imul(pos, YICHIP_STEP)) >>> 0;
  const mask = rotr32(yichipBlockKey(block), YICHIP_MASK_ROT * pos);
  return (counter ^ mask) >>> 0;
}

export function encryptYichipBody(plainBytes) {
  const blockBytes = BLOCK * 4;
  if (!(plainBytes instanceof Uint8Array) || plainBytes.length === 0 || plainBytes.length % blockBytes !== 0) {
    throw new Error(`Payload length (${plainBytes?.length ?? 0}) must be a positive multiple of ${blockBytes} bytes`);
  }
  const nWords = plainBytes.length >>> 2;
  const viewIn = new DataView(plainBytes.buffer, plainBytes.byteOffset, plainBytes.byteLength);
  const out = new Uint8Array(plainBytes.length);
  const viewOut = new DataView(out.buffer);
  const cWords = new Uint32Array(nWords);

  for (let i = 0; i < nWords; i++) {
    const block = (i / BLOCK) | 0;
    const pos = i % BLOCK;
    const p = viewIn.getUint32(i * 4, true);
    const dechained = (p ^ yichipKeystream(block, pos)) >>> 0;
    const c = pos === 0 ? dechained : (dechained ^ rotr32(cWords[i - 1], YICHIP_CHAIN_ROT)) >>> 0;
    cWords[i] = c;
    viewOut.setUint32(i * 4, c, true);
  }
  return out;
}

export function decryptYichipBody(encBytes) {
  const blockBytes = BLOCK * 4;
  if (!(encBytes instanceof Uint8Array) || encBytes.length === 0 || encBytes.length % blockBytes !== 0) {
    throw new Error(`Encrypted length (${encBytes?.length ?? 0}) must be a positive multiple of ${blockBytes} bytes`);
  }
  const nWords = encBytes.length >>> 2;
  const viewIn = new DataView(encBytes.buffer, encBytes.byteOffset, encBytes.byteLength);
  const out = new Uint8Array(encBytes.length);
  const viewOut = new DataView(out.buffer);
  const cWords = new Uint32Array(nWords);

  for (let i = 0; i < nWords; i++) {
    cWords[i] = viewIn.getUint32(i * 4, true);
  }
  for (let i = 0; i < nWords; i++) {
    const block = (i / BLOCK) | 0;
    const pos = i % BLOCK;
    const dechained = pos === 0 ? cWords[i] : (cWords[i] ^ rotr32(cWords[i - 1], YICHIP_CHAIN_ROT)) >>> 0;
    const p = (dechained ^ yichipKeystream(block, pos)) >>> 0;
    viewOut.setUint32(i * 4, p, true);
  }
  return out;
}

export function buildYichipSection(plainBytes, { version = 111, addr = YICHIP_BASE_ADDR, pid = 0 } = {}) {
  const encBody = encryptYichipBody(plainBytes);
  const roundtrip = decryptYichipBody(encBody);
  for (let i = 0; i < plainBytes.length; i++) {
    if (roundtrip[i] !== plainBytes[i]) {
      throw new Error(`YiChip roundtrip verification mismatch at byte ${i}`);
    }
  }
  const dat = new Uint8Array(HEADER_SIZE + encBody.length);
  const hdr = new DataView(dat.buffer);
  hdr.setUint32(0, version >>> 0, true);
  hdr.setUint32(4, addr >>> 0, true);
  hdr.setUint32(8, encBody.length >>> 0, true);
  hdr.setUint32(12, pid >>> 0, true);
  dat.set(encBody, HEADER_SIZE);
  return { encDat: dat, encBody };
}
