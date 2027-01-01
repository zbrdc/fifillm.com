/* Shared calculator constants, formatting, and VMM tier placement. */
const FIFI_GIB = 1024 ** 3;
const FIFI_GB = 1e9;
const FIFI_OS_RAM_RESERVE_GIB = 1;

const FIFI_BPW = {
  F16: 16.0,
  BF16: 16.0,
  Q8_0: 8.5,
  Q6_K: 6.56,
  Q5_K_M: 5.69,
  Q4_K_M: 4.85,
  NVFP4: 4.5,
  IQ4_XS: 4.25,
  IQ3_XXS: 3.06,
};

function fifiNum(el, fallback, minVal, maxVal = Infinity) {
  const v = Number(el.value);
  if (el.value === "" || !Number.isFinite(v) || v < minVal || v > maxVal) return fallback;
  return v;
}

function fifiFmtGiB(bytes) {
  return `${(bytes / FIFI_GIB).toFixed(2)} GiB`;
}

function fifiFmtTokens(tokens) {
  if (tokens <= 0) return "0 tokens";
  return `${Math.floor(tokens).toLocaleString("en-US")} tokens`;
}

function fifiFmtTps(tps) {
  return `${tps.toFixed(1)} tok/s`;
}

function fifiFmtDecGB(gb) {
  return `${gb.toFixed(2)} GB`;
}

function fifiSyncPills(buttons, attr, currentVal, isNumeric = true) {
  for (const btn of buttons) {
    const raw = btn.getAttribute(attr);
    const active = isNumeric ? Number(raw) === currentVal : raw === currentVal;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-pressed", active ? "true" : "false");
  }
}

function fifiSetSegments(rects, values, cap) {
  const scale = Math.max(cap, values.reduce((a, b) => a + b, 0), 1);
  let x = 0;
  for (let i = 0; i < rects.length; i++) {
    const pct = Math.max(0, Math.min(100 - x, (values[i] / scale) * 100));
    rects[i].setAttribute("x", x.toFixed(2));
    rects[i].setAttribute("width", pct.toFixed(2));
    x += pct;
  }
}

/* Places KV then weights across VRAM, pinned host RAM, and local NVMe. */
function fifiPlaceTiers(input) {
  const { weightBytes, kvBytes, reserveBytes, vramBytes, ramGiB, nvmeGiB, mode, moe } = input;
  const usableVram = Math.max(0, vramBytes - reserveBytes);
  const ramCap = Math.max(0, (ramGiB - FIFI_OS_RAM_RESERVE_GIB) * FIFI_GIB);
  const nvmeCap = mode === "nvme" ? Math.max(0, nvmeGiB * FIFI_GIB) : 0;

  const kvVram = Math.min(kvBytes, usableVram);
  let spillKv = kvBytes - kvVram;
  let freeVram = usableVram - kvVram;
  let ramLeft = ramCap;
  let kvRam = 0;
  let kvNvme = 0;
  if (spillKv > 0 && mode !== "vram") {
    kvRam = Math.min(spillKv, ramLeft);
    ramLeft -= kvRam;
    spillKv -= kvRam;
    kvNvme = Math.min(spillKv, nvmeCap);
    spillKv -= kvNvme;
  }

  const weightVram = Math.min(weightBytes, freeVram);
  const weightSpill = weightBytes - weightVram;
  const canStreamWeights = moe && mode !== "vram";
  const weightRam = canStreamWeights ? Math.min(weightSpill, ramLeft) : 0;
  ramLeft -= weightRam;
  const weightNvme = canStreamWeights && mode === "nvme" ? Math.min(weightSpill - weightRam, nvmeCap - kvNvme) : 0;
  const unplaced = weightSpill - weightRam - weightNvme + spillKv;
  const ram = kvRam + weightRam;
  const nvme = kvNvme + weightNvme;

  let limitingTier = null;
  if (unplaced > 0) {
    limitingTier = !moe
      ? "VRAM (dense weights do not stream)"
      : mode === "vram" ? "VRAM" : mode === "ram" || nvmeCap <= 0 ? "host RAM" : "host RAM or NVMe";
  }

  return {
    vram: kvVram + weightVram,
    ram,
    nvme,
    unplaced,
    kvVram,
    kvRam,
    kvNvme,
    weightVram,
    weightRam,
    weightNvme,
    ramCap,
    nvmeCap,
    limitingTier,
    activeSpill: ram + nvme > 0,
    canStreamWeights,
  };
}

function fifiVramVerdict(headroomBytes, placement, span, alt, vramHeadroomBytes) {
  if (span && placement.limitingTier) {
    return { cls: "verdict-over", text: `Over by ${fifiFmtGiB(placement.unplaced)} — ${placement.limitingTier} is full. Lower context, use a smaller quantization, or add capacity.` };
  }
  if (span && placement.activeSpill && !placement.canStreamWeights) {
    return { cls: "verdict-warn", text: "KV spills to host RAM; dense weights stay in VRAM. Use a smaller quant or MoE checkpoint to reduce VRAM." };
  }
  if (span) {
    if (!placement.activeSpill) {
      return { cls: "verdict-ok", text: `Fits entirely in VRAM — no streaming needed (${fifiFmtGiB(vramHeadroomBytes)} headroom).` };
    }
    const where = placement.nvme > 0 ? "RAM and NVMe" : "pinned host RAM";
    return { cls: "verdict-ok", text: `Fits with VMM streaming: ${fifiFmtGiB(placement.ram + placement.nvme)} of cold experts/KV in ${where}. Expect slower decode than all-hot VRAM.` };
  }
  if (headroomBytes >= 1.5 * FIFI_GIB) {
    return { cls: "verdict-ok", text: `Fits with ${fifiFmtGiB(headroomBytes)} headroom remaining.` };
  }
  if (headroomBytes >= 0) {
    return { cls: "verdict-warn", text: "Tight fit — try 8-bit KV or a smaller quantization for margin." };
  }
  const text = alt.fits
    ? `Over by ${fifiFmtGiB(-headroomBytes)} — switching to ${alt.label} fits inside ${alt.vramGiB} GiB.`
    : `Over by ${fifiFmtGiB(-headroomBytes)} — lower context, use smaller weights, or enable VMM streaming to RAM/NVMe.`;
  return { cls: "verdict-over", text };
}

function fifiStreamingSplit(input) {
  const { activeWeightGB, kvReadGB, vramGiB, ramGiB, nvmeGiB, mode, hotPct, effVram, effRam, effNvme } = input;
  const vramHotCapGB = Math.max(0, vramGiB * FIFI_GIB / FIFI_GB - kvReadGB - 1.5);
  const hotGB = Math.min(activeWeightGB * (hotPct / 100), vramHotCapGB);
  const streamGB = Math.max(0, activeWeightGB - hotGB);
  const ramCapGB = Math.max(0, ramGiB - FIFI_OS_RAM_RESERVE_GIB) * FIFI_GIB / FIFI_GB;
  const nvmeCapGB = mode === "nvme" ? Math.max(0, nvmeGiB) : 0;
  let ramGB = Math.min(streamGB, ramCapGB);
  const nvmeGB = Math.min(streamGB - ramGB, nvmeCapGB);
  const overflowGB = Math.max(0, streamGB - ramGB - nvmeGB);
  ramGB += overflowGB;
  const sec = hotGB / effVram + ramGB / effRam + nvmeGB / effNvme;
  return {
    tps: sec > 0 ? 1 / sec : effVram,
    streamGB,
    ramGB,
    nvmeGB,
    overflowGB,
    tier: nvmeGB > 0 ? "Host RAM + NVMe" : "Pinned host RAM",
  };
}

function fifiSpeedPace(shownTps, tpsSel, stream, mode, moe) {
  if (stream && stream.tps < tpsSel * 0.5) {
    return { cls: "verdict-over", text: `VMM streaming cuts decode to ${(stream.tps / tpsSel * 100).toFixed(0)}% of all-hot VRAM. Raise the hot expert share or add host RAM.` };
  }
  if (stream) return { cls: "verdict-warn", text: `VMM streaming: ${(stream.tps / tpsSel * 100).toFixed(0)}% of all-hot VRAM speed.` };
  if (mode !== "vram" && !moe) return { cls: "verdict-warn", text: "Dense weights do not expert-stream; only KV/prefix state can spill to host RAM or NVMe." };
  if (shownTps >= 60) return { cls: "verdict-ok", text: "Very fast — well ahead of reading speed and agent loops." };
  if (shownTps >= 20) return { cls: "verdict-warn", text: "Comfortable interactive pace for chat and coding edits." };
  return { cls: "verdict-over", text: "Bandwidth-limited — try smaller quantization, MoE, or INT8 KV." };
}

window.FifiCalc = {
  GIB: FIFI_GIB,
  GB: FIFI_GB,
  OS_RAM_RESERVE_GIB: FIFI_OS_RAM_RESERVE_GIB,
  BPW: FIFI_BPW,
  num: fifiNum,
  fmtGiB: fifiFmtGiB,
  fmtTokens: fifiFmtTokens,
  fmtTps: fifiFmtTps,
  fmtDecGB: fifiFmtDecGB,
  syncPills: fifiSyncPills,
  setSegments: fifiSetSegments,
  placeTiers: fifiPlaceTiers,
  vramVerdict: fifiVramVerdict,
  streamingSplit: fifiStreamingSplit,
  speedPace: fifiSpeedPace,
};
