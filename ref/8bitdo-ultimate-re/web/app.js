import {
  BootWebHidClient,
  isWebHidSupported,
} from "./boot_webhid.js";
import { buildYichipSection } from "./cryptdo.js";
import {
  EXPECTED_STOCK_SHA256,
  FLASH_BASE,
  FLASH_LEN,
  parseMac,
  parsePid,
  patchStockImage,
  verify80naMarker,
} from "./patch_v22.js";

const $ = (id) => document.getElementById(id);

const state = {
  client: null,
  identifiedMainVer: null,
  stockBytes: null,
  stockSha256: null,
  restoreBytes: null,
  macCanonical: null,
  busy: false,
};

function log(msg) {
  const ts = new Date().toTimeString().slice(0, 8);
  const el = $("log-output");
  el.textContent += `[${ts}] ${msg}\n`;
  el.scrollTop = el.scrollHeight;
}

function setStatus(id, text, kind = "") {
  const el = $(id);
  el.textContent = text;
  el.className = "status-box" + (kind ? ` status-${kind}` : " muted");
}

async function sha256Hex(bytes) {
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

function triggerDownload(bytes, filename) {
  const blob = new Blob([bytes], { type: "application/octet-stream" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

function setBusy(isBusy) {
  state.busy = isBusy;
  window.onbeforeunload = isBusy
    ? (e) => {
        e.preventDefault();
        e.returnValue = "Firmware flashing in progress. Do not close this tab.";
      }
    : null;
  updateButtons();
}

function updateButtons() {
  const connected = Boolean(state.client);
  const is111 = state.identifiedMainVer === 111;
  $("btn-connect").disabled = state.busy || !isWebHidSupported();
  $("btn-disconnect").classList.toggle("hidden", !connected);
  $("btn-disconnect").disabled = state.busy;
  $("btn-backup").disabled = state.busy || !connected;
  $("btn-flash").disabled =
    state.busy || !connected || !is111 || !state.stockBytes || !state.macCanonical;
  $("btn-restore").disabled =
    state.busy || !connected || !is111 || !state.restoreBytes;
}

function initEnvCheck() {
  if (!isWebHidSupported()) {
    const banner = $("env-banner");
    banner.innerHTML =
      "<strong>WebHID is not supported in this browser.</strong> " +
      "Safari and Firefox do not implement WebHID. Please open this page in " +
      "<strong>Google Chrome</strong>, <strong>Microsoft Edge</strong>, or <strong>Brave</strong> on desktop.";
    banner.classList.remove("hidden");
    log("[env] WebHID unavailable (navigator.hid missing)");
  } else {
    log("[env] WebHID supported.");
  }
  updateButtons();
}

async function onConnect() {
  try {
    setBusy(true);
    if (state.client) {
      await state.client.close();
      state.client = null;
    }
    setStatus("device-status", "Waiting for device picker…");
    const client = await BootWebHidClient.requestAndConnect(log);
    state.client = client;
    setStatus("device-status", "Connected — identifying bootloader…");
    const info = await client.identify();
    state.identifiedMainVer = info.mainVer;

    if (info.mainVer === 111) {
      setStatus(
        "device-status",
        `Connected: "${client.device.productName}" (VID 2dc8 PID 3208) · version main=${info.mainVer} beta=${info.betaVer} ✓`,
        "ok"
      );
    } else {
      setStatus(
        "device-status",
        `Connected, but bootloader reports main=${info.mainVer} (expected 111). Refusing flash/restore on unsupported firmware/model.`,
        "err"
      );
    }
  } catch (err) {
    log(`[error] connect: ${err.message}`);
    setStatus("device-status", `Connection failed: ${err.message}`, "err");
    if (state.client) {
      await state.client.close().catch(() => {});
      state.client = null;
      state.identifiedMainVer = null;
    }
  } finally {
    setBusy(false);
  }
}

async function onDisconnect() {
  if (state.client) {
    await state.client.close().catch(() => {});
    state.client = null;
    state.identifiedMainVer = null;
    log("[webhid] disconnected.");
  }
  setStatus("device-status", "Disconnected.");
  updateButtons();
}

async function onBackup() {
  if (!state.client) return;
  try {
    setBusy(true);
    $("backup-progress-wrap").classList.remove("hidden");
    $("backup-progress").value = 0;
    $("backup-progress-text").textContent = `0 / ${FLASH_LEN}`;
    setStatus("backup-status", "Reading 128 KB flash from controller (read-only)…");

    const dump = await state.client.readFlash(FLASH_BASE, FLASH_LEN, (done, total) => {
      $("backup-progress").value = done;
      $("backup-progress-text").textContent = `${done} / ${total}`;
    });
    const sha = await sha256Hex(dump);
    log(`[backup] read ${dump.length} B · sha256=${sha}`);

    const filename =
      sha === EXPECTED_STOCK_SHA256
        ? "8bitdo-80na-stock-1.11-backup.bin"
        : `8bitdo-80na-dump-${Date.now()}.bin`;
    triggerDownload(dump, filename);
    log(`[backup] downloaded ${filename}`);

    if (sha === EXPECTED_STOCK_SHA256) {
      verify80naMarker(dump);
      state.stockBytes = dump;
      state.stockSha256 = sha;
      setStatus(
        "backup-status",
        `Verified clean 80NA stock 1.11 backup saved (${filename}). SHA-256: ${sha.slice(0, 16)}… ✓`,
        "ok"
      );
    } else {
      setStatus(
        "backup-status",
        `Dump saved (${filename}), but SHA-256 (${sha.slice(0, 16)}…) does not match clean stock 1.11. ` +
          "If v22 is already installed, load your saved clean stock 1.11 backup file instead.",
        "warn"
      );
    }
  } catch (err) {
    log(`[error] backup: ${err.message}`);
    setStatus("backup-status", `Backup failed: ${err.message}`, "err");
  } finally {
    setBusy(false);
  }
}

async function onLoadStockFile(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  try {
    const bytes = new Uint8Array(await file.arrayBuffer());
    verify80naMarker(bytes);
    const sha = await sha256Hex(bytes);
    log(`[stock-file] loaded ${file.name} (${bytes.length} B) · sha256=${sha}`);
    if (sha !== EXPECTED_STOCK_SHA256) {
      throw new Error(
        `SHA-256 (${sha.slice(0, 16)}…) does not match verified clean stock 1.11 (${EXPECTED_STOCK_SHA256.slice(0, 16)}…).`
      );
    }
    state.stockBytes = bytes;
    state.stockSha256 = sha;
    setStatus("backup-status", `Loaded verified clean stock 1.11 (${file.name}) ✓`, "ok");
  } catch (err) {
    state.stockBytes = null;
    log(`[error] stock-file: ${err.message}`);
    setStatus("backup-status", `Invalid stock file: ${err.message}`, "err");
  } finally {
    updateButtons();
  }
}

function onMacInput() {
  const raw = $("input-mac").value;
  if (!raw.trim()) {
    state.macCanonical = null;
    setStatus("mac-status", "Enter a 6-byte MAC address (e.g. AA:BB:CC:DD:EE:FF).");
    updateButtons();
    return;
  }
  try {
    const { canonical } = parseMac(raw);
    const pid = parsePid($("select-pid").value);
    state.macCanonical = canonical;
    setStatus("mac-status", `Valid wake identity: MAC ${canonical} · PID 0x${pid.toString(16).padStart(4, "0")} ✓`, "ok");
  } catch (err) {
    state.macCanonical = null;
    setStatus("mac-status", err.message, "err");
  }
  updateButtons();
}

async function onFlash() {
  if (!state.client || !state.stockBytes || !state.macCanonical) return;
  const pidAlias = $("select-pid").value;
  const pid = parsePid(pidAlias);
  const ok = window.confirm(
    `Flash Switch 2 wake v22 to your 8BitDo Ultimate Bluetooth (80NA)?\n\n` +
      `Wake MAC: ${state.macCanonical}\n` +
      `Wake PID: 0x${pid.toString(16).padStart(4, "0")} (${pidAlias})\n\n` +
      `Do NOT unplug USB during erase, write, and verify.`
  );
  if (!ok) return;

  $("flash-danger-banner").classList.add("hidden");
  $("flash-progress-wrap").classList.remove("hidden");

  try {
    setBusy(true);
    setStatus("flash-status", "Patching stock 1.11 and verifying encryption roundtrip…");
    const { patched } = patchStockImage(state.stockBytes, state.macCanonical, pid);
    const { encBody } = buildYichipSection(patched, { version: 111, addr: FLASH_BASE, pid: 0 });
    const plainSha = await sha256Hex(patched);
    const bodySha = await sha256Hex(encBody);
    log(`[build] v22 MAC=${state.macCanonical} PID=0x${pid.toString(16)} plain=${plainSha} body=${bodySha}`);

    $("flash-progress").value = 0;
    $("flash-progress-text").textContent = "Erasing flash…";
    setStatus("flash-status", "Erasing 128 KB flash (do NOT unplug USB)…");
    await state.client.eraseFlash(FLASH_BASE, FLASH_LEN);
    log("[flash] erase ok");

    setStatus("flash-status", "Writing encrypted firmware (do NOT unplug USB)…");
    await state.client.writeFlash(FLASH_BASE, encBody, (done, total) => {
      $("flash-progress").value = done;
      $("flash-progress-text").textContent = `Writing ${done} / ${total}`;
    });
    log("[flash] write ok");

    setStatus("flash-status", "Verifying decrypted XIP readback byte-for-byte…");
    await state.client.verifyFlash(FLASH_BASE, patched, (done, total) => {
      $("flash-progress").value = done;
      $("flash-progress-text").textContent = `Verifying ${done} / ${total}`;
    });
    log("[flash] verify 131072/131072 ok");

    setStatus("flash-status", "Verified! Resetting controller…");
    await state.client.resetDevice();
    log("[flash] reset sent. Done!");
    await onDisconnect();
    setStatus(
      "flash-status",
      "Done! Controller verified (131072/131072) and reset into v22. Unplug USB, sleep your Switch 2, and shake to wake!",
      "ok"
    );
  } catch (err) {
    log(`[error] flash: ${err.message}`);
    $("flash-danger-banner").classList.remove("hidden");
    setStatus("flash-status", `Flash failed: ${err.message}`, "err");
  } finally {
    setBusy(false);
  }
}

async function onLoadRestoreFile(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  try {
    const bytes = new Uint8Array(await file.arrayBuffer());
    verify80naMarker(bytes);
    const sha = await sha256Hex(bytes);
    state.restoreBytes = bytes;
    const label = sha === EXPECTED_STOCK_SHA256 ? "verified clean stock 1.11" : "80NA firmware image";
    setStatus("restore-status", `Ready to restore ${file.name} (${label}, sha256 ${sha.slice(0, 16)}…)`, "ok");
    log(`[restore-file] loaded ${file.name} sha256=${sha}`);
  } catch (err) {
    state.restoreBytes = null;
    setStatus("restore-status", `Invalid restore file: ${err.message}`, "err");
  } finally {
    updateButtons();
  }
}

async function onRestore() {
  if (!state.client || !state.restoreBytes) return;
  const ok = window.confirm(
    "Restore the selected 128 KB firmware image to your controller?\n\nDo NOT unplug USB during erase, write, and verify."
  );
  if (!ok) return;

  $("flash-danger-banner").classList.add("hidden");
  $("flash-progress-wrap").classList.remove("hidden");

  try {
    setBusy(true);
    const { encBody } = buildYichipSection(state.restoreBytes, { version: 111, addr: FLASH_BASE, pid: 0 });
    $("flash-progress-text").textContent = "Erasing flash…";
    setStatus("restore-status", "Erasing 128 KB flash (do NOT unplug USB)…");
    await state.client.eraseFlash(FLASH_BASE, FLASH_LEN);
    setStatus("restore-status", "Writing restored firmware…");
    await state.client.writeFlash(FLASH_BASE, encBody, (done, total) => {
      $("flash-progress").value = done;
      $("flash-progress-text").textContent = `Restoring ${done} / ${total}`;
    });
    setStatus("restore-status", "Verifying readback…");
    await state.client.verifyFlash(FLASH_BASE, state.restoreBytes, (done, total) => {
      $("flash-progress").value = done;
      $("flash-progress-text").textContent = `Verifying ${done} / ${total}`;
    });
    await state.client.resetDevice();
    log("[restore] verified 131072/131072 and reset.");
    await onDisconnect();
    setStatus("restore-status", "Restore complete! Controller reset into restored firmware.", "ok");
  } catch (err) {
    log(`[error] restore: ${err.message}`);
    $("flash-danger-banner").classList.remove("hidden");
    setStatus("restore-status", `Restore failed: ${err.message}`, "err");
  } finally {
    setBusy(false);
  }
}

$("btn-connect").addEventListener("click", onConnect);
$("btn-disconnect").addEventListener("click", onDisconnect);
$("btn-backup").addEventListener("click", onBackup);
$("input-stock-file").addEventListener("change", onLoadStockFile);
$("input-mac").addEventListener("input", onMacInput);
$("select-pid").addEventListener("change", onMacInput);
$("btn-flash").addEventListener("click", onFlash);
$("input-restore-file").addEventListener("change", onLoadRestoreFile);
$("btn-restore").addEventListener("click", onRestore);

initEnvCheck();
