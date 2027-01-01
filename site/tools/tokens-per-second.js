  const C = window.FifiCalc;
if (C) {
  const { BPW, GB, num, syncPills, fmtTps, fmtDecGB, streamingSplit, speedPace } = C;

  const HW_PRESETS = {
    rtx3090: { label: "RTX 3090", bwGBs: 936 },
    rtx4090: { label: "RTX 4090", bwGBs: 1008 },
    rtx5090: { label: "RTX 5090", bwGBs: 1792 },
    rtx4060ti: { label: "RTX 4060 Ti", bwGBs: 288 },
    m4max: { label: "Apple M4 Max", bwGBs: 546 },
    m4pro: { label: "Apple M4 Pro", bwGBs: 273 },
    m3ultra: { label: "Apple M2/M3 Ultra", bwGBs: 800 },
    "cpu-ddr5": { label: "DDR5 CPU", bwGBs: 80 },
  };

  const MODEL_PRESETS = {
    "dense-8b": { moe: false, activeB: 8.0, quant: "Q4_K_M", layers: 32, kvHeads: 8, headDim: 128 },
    "moe-35b-a3b": { moe: true, activeB: 3.0, quant: "Q4_K_M", layers: 40, kvHeads: 4, headDim: 128 },
    "dense-70b": { moe: false, activeB: 70.0, quant: "Q4_K_M", layers: 80, kvHeads: 8, headDim: 128 },
    "moe-95b-a7b": { moe: true, activeB: 7.0, quant: "IQ4_XS", layers: 48, kvHeads: 8, headDim: 128 },
  };

  const form = document.getElementById("speed-form");
  if (form) {
  const el = (id) => document.getElementById(id);
  const elHw = el("hw-preset");
  const elModel = el("spd-preset");
  const elQuant = el("spd-quant");
  const elKvBits = el("spd-kv-bits");
  const elCtx = el("spd-context");
  const elBw = el("spd-bw");
  const elEff = el("spd-eff");
  const elActiveB = el("spd-active-b");
  const elLayers = el("spd-layers");
  const elKvHeads = el("spd-kv-heads");
  const elHeadDim = el("spd-head-dim");
  const elRamBw = el("spd-ram-bw");
  const elNvmeBw = el("spd-nvme-bw");
  const elTierMode = el("spd-tier-mode");
  const elVram = el("spd-vram");
  const elRam = el("spd-ram");
  const elNvme = el("spd-nvme");
  const elHotShare = el("spd-hot-share");
  const elAdvanced = el("spd-advanced");
  const elAdvSummary = el("spd-adv-summary");

  const out = {
    tps: el("spd-out-tps"),
    eff: el("spd-out-eff"),
    pace: el("spd-out-pace"),
    weights: el("spd-out-weights"),
    kv: el("spd-out-kv"),
    total: el("spd-out-total"),
    peak: el("spd-out-peak"),
    tps8: el("spd-out-8"),
    tps16: el("spd-out-16"),
    streamTps: el("spd-out-stream-tps"),
    baseline: el("spd-out-baseline"),
    streamBytes: el("spd-out-stream-bytes"),
    streamTier: el("spd-out-stream-tier"),
    streamNote: el("spd-stream-note"),
    barWeights: el("spd-bar-weights"),
    barKv: el("spd-bar-kv"),
  };

  const hwPills = Array.from(document.querySelectorAll("[data-hw]"));
  const ctxPills = Array.from(document.querySelectorAll("[data-spd-ctx]"));
  const inputs = [elQuant, elKvBits, elCtx, elBw, elEff, elActiveB, elLayers, elKvHeads, elHeadDim, elRamBw, elNvmeBw, elVram, elRam, elNvme, elHotShare];

  function applyHwPreset(key) {
    const hw = HW_PRESETS[key];
    if (!hw) return;
    elBw.value = String(hw.bwGBs);
    recompute();
  }

  function applyModelPreset(key) {
    const m = MODEL_PRESETS[key];
    if (!m) return;
    elActiveB.value = String(m.activeB);
    elQuant.value = m.quant;
    elLayers.value = String(m.layers);
    elKvHeads.value = String(m.kvHeads);
    elHeadDim.value = String(m.headDim);
    recompute();
  }

  function recompute() {
    const bwGBs = num(elBw, 936, 10, 20000);
    const effPct = num(elEff, 75, 10, 100);
    const activeB = num(elActiveB, 8, 0.1, 1000);
    const bpw = BPW[elQuant.value] || BPW.Q4_K_M;
    const layers = num(elLayers, 32, 1, 256);
    const kvHeads = num(elKvHeads, 8, 1, 128);
    const headDim = num(elHeadDim, 128, 16, 512);
    const ctx = num(elCtx, 0, 0, 1048576);
    const kvElems = elKvBits.value === "16" ? 2 : 1;

    const activeWeightGB = (activeB * bpw) / 8;
    const kvReadGB8 = (2 * layers * kvHeads * headDim * 1 * ctx) / GB;
    const kvReadGB16 = (2 * layers * kvHeads * headDim * 2 * ctx) / GB;
    const kvReadSel = kvElems === 2 ? kvReadGB16 : kvReadGB8;
    const totalSelGB = Math.max(activeWeightGB + kvReadSel, 1e-9);
    const totalGB8 = Math.max(activeWeightGB + kvReadGB8, 1e-9);
    const totalGB16 = Math.max(activeWeightGB + kvReadGB16, 1e-9);

    const effVram = bwGBs * (effPct / 100);
    const tpsSel = effVram / totalSelGB;
    const mode = elTierMode.value;
    const moe = Boolean(MODEL_PRESETS[elModel.value]?.moe);
    const streaming = mode !== "vram" && moe;

    const effRam = Math.max(1, num(elRamBw, 100, 10, 2000));
    const effNvme = Math.max(1, num(elNvmeBw, 6, 1, 100));
    const stream = streaming
      ? streamingSplit({
          activeWeightGB, kvReadGB: kvReadSel, vramGiB: num(elVram, 24, 1),
          ramGiB: num(elRam, 32, 1), nvmeGiB: num(elNvme, 512, 0), mode,
          hotPct: num(elHotShare, 35, 0, 100), effVram, effRam, effNvme,
        })
      : null;
    const shownTps = stream ? stream.tps : tpsSel;
    const shownTotal = stream ? activeWeightGB + kvReadSel : totalSelGB;

    el("spd-tier-capacity").hidden = mode === "vram";
    el("spd-tier-expert").hidden = mode === "vram";
    el("spd-nvme-field").hidden = mode !== "nvme";
    el("spd-stream-box").hidden = !streaming;

    out.tps.textContent = fmtTps(shownTps);
    out.eff.textContent = `${effPct}%`;
    out.weights.textContent = fmtDecGB(activeWeightGB);
    out.kv.textContent = fmtDecGB(kvReadSel);
    out.total.textContent = fmtDecGB(shownTotal);
    out.peak.textContent = fmtTps(bwGBs / totalSelGB);
    out.tps8.textContent = fmtTps(effVram / totalGB8);
    out.tps16.textContent = fmtTps(effVram / totalGB16);

    const wPct = (activeWeightGB / totalSelGB) * 100;
    out.barWeights.setAttribute("x", "0");
    out.barWeights.setAttribute("width", wPct.toFixed(2));
    out.barKv.setAttribute("x", wPct.toFixed(2));
    out.barKv.setAttribute("width", Math.max(0, 100 - wPct).toFixed(2));

    if (stream) {
      out.streamTps.textContent = fmtTps(stream.tps);
      out.baseline.textContent = fmtTps(tpsSel);
      out.streamBytes.textContent = fmtDecGB(stream.ramGB + stream.nvmeGB);
      out.streamTier.textContent = stream.tier;
      out.streamNote.textContent = stream.overflowGB > 0
        ? `Streaming capacity short by ${fmtDecGB(stream.overflowGB)}; speeds reflect the bottleneck tier.`
        : "MoE cold experts stream on demand; KV reads stay in device memory.";
    }

    const pace = speedPace(shownTps, tpsSel, stream, mode, moe);
    out.pace.className = `verdict ${pace.cls}`;
    out.pace.textContent = pace.text;

    if (elAdvSummary) {
      elAdvSummary.textContent = `${bwGBs} GB/s · ${effPct}% eff · ${activeB}B act · ${layers}L · ${kvHeads} KV · ${headDim}d`;
    }
    syncPills(hwPills, "data-hw", elHw.value, false);
    syncPills(ctxPills, "data-spd-ctx", ctx, true);
  }

  for (const btn of hwPills) {
    btn.addEventListener("click", () => {
      const key = btn.getAttribute("data-hw") || "rtx3090";
      elHw.value = key;
      applyHwPreset(key);
    });
  }
  for (const btn of ctxPills) {
    btn.addEventListener("click", () => { elCtx.value = btn.getAttribute("data-spd-ctx") || "0"; recompute(); });
  }
  elHw.addEventListener("change", () => {
    if (elHw.value === "custom") { if (elAdvanced) elAdvanced.open = true; recompute(); }
    else applyHwPreset(elHw.value);
  });
  elModel.addEventListener("change", () => {
    if (elModel.value === "custom") { if (elAdvanced) elAdvanced.open = true; recompute(); }
    else applyModelPreset(elModel.value);
  });
  elTierMode.addEventListener("change", recompute);
  for (const inputEl of inputs) {
    inputEl.addEventListener("input", () => {
      const min = Number(inputEl.min);
      const max = Number(inputEl.max);
      inputEl.setAttribute("aria-invalid", inputEl.value === "" || Number(inputEl.value) < min || Number(inputEl.value) > max ? "true" : "false");
      if (inputEl === elBw && elHw.value !== "custom") {
        const hw = HW_PRESETS[elHw.value];
        if (hw && Number(elBw.value) !== hw.bwGBs) elHw.value = "custom";
      }
      if ((inputEl === elActiveB || inputEl === elLayers || inputEl === elKvHeads || inputEl === elHeadDim) && elModel.value !== "custom") {
        const m = MODEL_PRESETS[elModel.value];
        if (m && (Number(elActiveB.value) !== m.activeB || Number(elLayers.value) !== m.layers || Number(elKvHeads.value) !== m.kvHeads || Number(elHeadDim.value) !== m.headDim)) {
          elModel.value = "custom";
        }
      }
      recompute();
    });
    inputEl.addEventListener("change", recompute);
  }

  applyHwPreset(elHw.value || "rtx3090");
  }
}
