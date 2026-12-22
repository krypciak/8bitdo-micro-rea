// WebHID transport for 8BitDo Ultimate Bluetooth (80NA) USB BOOT mode (VID 0x2DC8, PID 0x3208)
// Protocol matches boot/boot_proto.h: Report ID 5, cmd 3=write, 4=erase, 5=read, 7=reset, 8=identify.

export const VENDOR_8BITDO = 0x2dc8;
export const BOOT_PID = 0x3208;
export const REPORT_ID_BOOT = 5;
export const REPORT_SIZE = 64;
export const PAYLOAD_OFFSET = 18;
export const WRITE_MAX = 46;
export const READ_MAX = REPORT_SIZE - PAYLOAD_OFFSET;

export function isWebHidSupported() {
  return typeof navigator !== "undefined" && "hid" in navigator;
}

export function crc16Modbus(data, offset = 0, len = data.length - offset) {
  let crc = 0xffff;
  for (let i = 0; i < len; i++) {
    crc ^= data[offset + i];
    for (let bit = 0; bit < 8; bit++) {
      crc = (crc & 1) ? ((crc >>> 1) ^ 0xa001) : (crc >>> 1);
    }
  }
  return crc & 0xffff;
}

function getU16(buf, off) {
  return buf[off] | (buf[off + 1] << 8);
}

function setU16(buf, off, v) {
  buf[off] = v & 0xff;
  buf[off + 1] = (v >>> 8) & 0xff;
}

function setU32(buf, off, v) {
  buf[off] = v & 0xff;
  buf[off + 1] = (v >>> 8) & 0xff;
  buf[off + 2] = (v >>> 16) & 0xff;
  buf[off + 3] = (v >>> 24) & 0xff;
}

export function hexSlice(bytes, maxLen = 24) {
  const n = Math.min(bytes.length, maxLen);
  return Array.from(bytes.slice(0, n), (b) => b.toString(16).padStart(2, "0")).join(" ");
}

function reportByteLength(reportInfo) {
  if (!reportInfo || !Array.isArray(reportInfo.items)) return 0;
  let totalBits = 0;
  for (const item of reportInfo.items) {
    totalBits += (item.reportSize || 0) * (item.reportCount || 0);
  }
  return Math.ceil(totalBits / 8);
}

export function inspectDeviceCollections(device) {
  const summary = [];
  let outReportId = 0;
  let outReportBytes = 64;
  let inReportId = 0;
  let hasKnownBootReport = false;

  for (const col of device.collections || []) {
    const outIds = (col.outputReports || []).map((r) => `${r.reportId}(${reportByteLength(r)}B)`);
    const inIds = (col.inputReports || []).map((r) => `${r.reportId}(${reportByteLength(r)}B)`);
    for (const r of col.outputReports || []) {
      const b = reportByteLength(r);
      if (r.reportId === REPORT_ID_BOOT) {
        outReportId = REPORT_ID_BOOT;
        outReportBytes = b > 0 ? b : 63;
        hasKnownBootReport = true;
      } else if (r.reportId === 0 && !hasKnownBootReport) {
        outReportId = 0;
        outReportBytes = b > 0 ? b : 64;
        hasKnownBootReport = true;
      }
    }
    for (const r of col.inputReports || []) {
      if (r.reportId === REPORT_ID_BOOT) {
        inReportId = REPORT_ID_BOOT;
      } else if (r.reportId === 0 && inReportId !== REPORT_ID_BOOT) {
        inReportId = 0;
      }
    }
    summary.push(
      `usagePage=0x${(col.usagePage || 0).toString(16)} usage=0x${(col.usage || 0).toString(16)} ` +
      `out=[${outIds.join(",")}] in=[${inIds.join(",")}]`
    );
  }
  return { summary, outReportId, outReportBytes, inReportId, hasKnownBootReport };
}

/**
 * Normalize WebHID inputreport payload into the exact 64-byte layout used by boot_proto.h:
 *   buf[0]=0x00, buf[1]=0x05, buf[2..3]=rcmd, buf[4..5]=rparam, buf[18..63]=payload
 */
export function normalizeInputReport(reportId, rawBytes) {
  if (rawBytes.length >= 64 && rawBytes[0] === 0x00 && rawBytes[1] === REPORT_ID_BOOT) {
    return rawBytes;
  }
  if (rawBytes.length >= 63 && rawBytes[0] === REPORT_ID_BOOT) {
    const out = new Uint8Array(rawBytes.length + 1);
    out[0] = 0x00;
    out.set(rawBytes, 1);
    return out;
  }
  // Numbered WebHID report where event.data starts immediately after reportId
  const out = new Uint8Array(rawBytes.length + 2);
  out[0] = 0x00;
  out[1] = (reportId || REPORT_ID_BOOT) & 0xff;
  out.set(rawBytes, 2);
  return out;
}

export class BootWebHidClient {
  constructor(device, { onLog = () => {}, outReportId = 0, outReportBytes = 64, inReportId = 0 } = {}) {
    this.device = device;
    this.onLog = onLog;
    this.outReportId = outReportId;
    this.outReportBytes = outReportBytes;
    this.inReportId = inReportId;
    this._waiter = null;
    this._loggedFirstRaw = false;
    this._onInputReport = (event) => {
      if (event.reportId !== this.inReportId) return;
      const raw = new Uint8Array(event.data.buffer, event.data.byteOffset, event.data.byteLength);
      if (!this._loggedFirstRaw) {
        this._loggedFirstRaw = true;
        this.onLog(`[webhid] first inputreport id=${event.reportId} rawLen=${raw.length} raw=${hexSlice(raw, 24)}`);
      }
      const norm = normalizeInputReport(event.reportId, raw);
      if (this._waiter) {
        const w = this._waiter;
        this._waiter = null;
        clearTimeout(w.timer);
        w.resolve(norm);
      }
    };
  }

  static async requestAndConnect(onLog = () => {}) {
    if (!isWebHidSupported()) {
      throw new Error("WebHID is not supported in this browser. Please use Chrome, Edge, or Brave.");
    }
    const devices = await navigator.hid.requestDevice({
      filters: [{ vendorId: VENDOR_8BITDO, productId: BOOT_PID }],
    });
    if (!devices || devices.length === 0) {
      throw new Error("No 8BitDo Boot device selected.");
    }

    let chosen = null;
    let chosenInfo = null;
    for (const dev of devices) {
      const info = inspectDeviceCollections(dev);
      onLog(
        `[found] VID ${dev.vendorId.toString(16).padStart(4, "0")} ` +
        `PID ${dev.productId.toString(16).padStart(4, "0")} "${dev.productName}" ` +
        `| collections(${info.summary.length}): ${info.summary.join(" ; ")}`
      );
      if (!chosen && info.hasKnownBootReport) {
        chosen = dev;
        chosenInfo = info;
      }
    }
    if (!chosen) {
      chosen = devices[0];
      chosenInfo = inspectDeviceCollections(chosen);
    }

    if (!chosen.opened) {
      await chosen.open();
    }
    const client = new BootWebHidClient(chosen, {
      onLog,
      outReportId: chosenInfo.outReportId,
      outReportBytes: chosenInfo.outReportBytes,
      inReportId: chosenInfo.inReportId,
    });
    chosen.addEventListener("inputreport", client._onInputReport);
    onLog(
      `[webhid] opened "${chosen.productName}" ` +
      `(outId=${client.outReportId}, outLen=${client.outReportBytes}B, inId=${client.inReportId})`
    );
    return client;
  }

  async close() {
    if (this._waiter) {
      clearTimeout(this._waiter.timer);
      this._waiter.reject(new Error("Device closed"));
      this._waiter = null;
    }
    if (this.device) {
      this.device.removeEventListener("inputreport", this._onInputReport);
      if (this.device.opened) {
        await this.device.close();
      }
    }
  }

  async bootCmd(cmd, params, len, crc, total, off, payload, waitMs) {
    const out = new Uint8Array(this.outReportBytes);
    let base = 0;
    if (this.outReportId === 0) {
      // Unnumbered 64-byte HID report: byte 0 carries wire tag 0x05 (matching boot_macos.c)
      out[0] = REPORT_ID_BOOT;
      base = 1;
    }
    setU16(out, base + 0, cmd);
    setU16(out, base + 2, params);
    setU16(out, base + 4, len);
    setU16(out, base + 6, crc);
    setU32(out, base + 8, total);
    setU32(out, base + 12, off);
    if (payload && payload.length > 0) {
      if (payload.length > WRITE_MAX) {
        throw new Error(`Payload too large: ${payload.length} > ${WRITE_MAX}`);
      }
      out.set(payload, base + 16);
    }

    let responsePromise = null;
    if (waitMs > 0) {
      responsePromise = new Promise((resolve, reject) => {
        const timer = setTimeout(() => {
          this._waiter = null;
          reject(new Error(`Timeout waiting for reply to cmd ${cmd} (${waitMs} ms)`));
        }, waitMs);
        this._waiter = { resolve, reject, timer };
      });
    }

    await this.device.sendReport(this.outReportId, out);
    return responsePromise ? await responsePromise : null;
  }

  _expectAck(resp, expectedCmd, label) {
    if (!resp || resp.length < 8) {
      throw new Error(`${label}: short ack (${resp?.length ?? 0} bytes)`);
    }
    const rcmd = getU16(resp, 2);
    const rparam = getU16(resp, 4);
    if (rcmd !== 0 || rparam !== expectedCmd) {
      throw new Error(`${label}: unexpected ack cmd=${rcmd} param=${rparam} raw=${hexSlice(resp, 20)}`);
    }
  }

  async identify() {
    const resp = await this.bootCmd(8, 0, 4, 4, 0, 0, null, 2000);
    this.onLog(`identify resp (${resp.length} B): ${hexSlice(resp, 24)}`);
    const vb = await this.bootReadChunk(0x01017040, 8);
    const mainVer = getU16(vb, 0);
    const betaVer = getU16(vb, 4);
    this.onLog(`version @0x01017040: ${hexSlice(vb, 8)} (main=${mainVer} beta=${betaVer})`);
    return { resp, versionBytes: vb, mainVer, betaVer };
  }

  async bootReadChunk(addr, len) {
    const want = Math.min(len, READ_MAX);
    const resp = await this.bootCmd(5, 0, want, want, want, addr, null, 2000);
    if (!resp || resp.length < PAYLOAD_OFFSET + want) {
      throw new Error(`short read @0x${addr.toString(16)}: got ${resp?.length ?? 0} want ${PAYLOAD_OFFSET + want}`);
    }
    const rcmd = getU16(resp, 2);
    const rparam = getU16(resp, 4);
    if (rcmd !== 0 || rparam !== 5) {
      throw new Error(`bad read resp @0x${addr.toString(16)}: cmd=${rcmd} param=${rparam}`);
    }
    return resp.slice(PAYLOAD_OFFSET, PAYLOAD_OFFSET + want);
  }

  async readFlash(addr = 0x01018000, len = 0x20000, onProgress = () => {}) {
    const out = new Uint8Array(len);
    let done = 0;
    while (done < len) {
      const want = Math.min(READ_MAX, len - done);
      const chunk = await this.bootReadChunk(addr + done, want);
      out.set(chunk, done);
      done += want;
      if ((done & 0xfff) < READ_MAX || done === len) {
        onProgress(done, len);
      }
    }
    return out;
  }

  async eraseFlash(addr = 0x01018000, len = 0x20000) {
    const ulen = (len + 0xfff) & ~0xfff;
    const resp = await this.bootCmd(4, 0, 0, 0, ulen, addr, null, 120000);
    this._expectAck(resp, 4, "erase");
  }

  async writeFlash(addr, encBytes, onProgress = () => {}) {
    const len = encBytes.length;
    let done = 0;
    while (done < len) {
      const chunkLen = Math.min(WRITE_MAX, len - done);
      const slice = encBytes.subarray(done, done + chunkLen);
      const crc = crc16Modbus(encBytes, done, chunkLen);
      const resp = await this.bootCmd(3, 0, chunkLen, crc, len, addr + done, slice, 3000);
      this._expectAck(resp, 3, "write");
      done += chunkLen;
      if ((done & 0xfff) < WRITE_MAX || done === len) {
        onProgress(done, len);
      }
    }
  }

  async verifyFlash(addr, expectedPlain, onProgress = () => {}) {
    const len = expectedPlain.length;
    let done = 0;
    while (done < len) {
      const want = Math.min(READ_MAX, len - done);
      const chunk = await this.bootReadChunk(addr + done, want);
      for (let i = 0; i < chunk.length; i++) {
        if (chunk[i] !== expectedPlain[done + i]) {
          throw new Error(`VERIFY MISMATCH at 0x${(addr + done + i).toString(16)}`);
        }
      }
      done += chunk.length;
      if ((done & 0xfff) < READ_MAX || done === len) {
        onProgress(done, len);
      }
    }
  }

  async resetDevice() {
    await this.bootCmd(7, 0, 0, 0, 0, 0, null, 0);
  }
}
