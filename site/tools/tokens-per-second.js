(() => {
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
    "dense-8b": { activeB: 8.0, quant: "Q4_K_M", layers: 32, kvHeads: 8, headDim: 128 },
    "moe-35b-a3b": { activeB: 3.0, quant: "Q4_K_M", layers: 40, kvHeads: 4, headDim: 128 },
    "dense-70b": { activeB: 70.0, quant: "Q4_K_M", layers: 80, kvHeads: 8, headDim: 128 },
    "moe-95b-a7b": { activeB: 7.0, quant: "IQ4_XS", layers: 48, kvHeads: 8, headDim: 128 },
  };

  const BPW = {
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

  const form = document.getElementById("speed-form");
  if (!form) return;

  const elHw = document.getElementById("hw-preset");
  const elModel = document.getElementById("spd-preset");
  const elQuant = document.getElementById("spd-quant");
  const elKvBits = document.getElementById("spd-kv-bits");
  const elCtx = document.getElementById("spd-context");
  const elBw = document.getElementById("spd-bw");
  const elEff = document.getElementById("spd-eff");
  const elActiveB = document.getElementById("spd-active-b");
  const elLayers = document.getElementById("spd-layers");
  const elKvHeads = document.getElementById("spd-kv-heads");
  const elHeadDim = document.getElementById("spd-head-dim");
  const elAdvanced = document.getElementById("spd-advanced");
  const elAdvSummary = document.getElementById("spd-adv-summary");

  const outTps = document.getElementById("spd-out-tps");
  const outEff = document.getElementById("spd-out-eff");
  const outPace = document.getElementById("spd-out-pace");
  const outWeights = document.getElementById("spd-out-weights");
  const outKv = document.getElementById("spd-out-kv");
  const outTotal = document.getElementById("spd-out-total");
  const outPeak = document.getElementById("spd-out-peak");
  const out8 = document.getElementById("spd-out-8");
  const out16 = document.getElementById("spd-out-16");
  const barWeights = document.getElementById("spd-bar-weights");
  const barKv = document.getElementById("spd-bar-kv");

  const hwPills = Array.from(document.querySelectorAll("[data-hw]"));
  const ctxPills = Array.from(document.querySelectorAll("[data-spd-ctx]"));

  function num(el, fallback, minVal, maxVal = Infinity) {
    const v = Number(el.value);
    if (!Number.isFinite(v) || v < minVal || v > maxVal) return fallback;
    return v;
  }

  function fmtTps(tps) {
    return `${tps.toFixed(1)} tok/s`;
  }

  function fmtDecGB(gb) {
    return `${gb.toFixed(2)} GB`;
  }

  function syncPills(buttons, attr, currentVal, isNumeric) {
    for (const btn of buttons) {
      const raw = btn.getAttribute(attr);
      const active = isNumeric ? Number(raw) === currentVal : raw === currentVal;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    }
  }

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
    const activeB = num(elActiveB, 8.0, 0.1, 1000);
    const quant = elQuant.value in BPW ? elQuant.value : "Q4_K_M";
    const bpw = BPW[quant];
    const layers = num(elLayers, 32, 1, 256);
    const kvHeads = num(elKvHeads, 8, 1, 128);
    const headDim = num(elHeadDim, 128, 16, 512);
    const ctx = num(elCtx, 0, 0, 1048576);
    const kvBytesSel = elKvBits.value === "16" ? 2 : 1;

    const activeWeightGB = (activeB * bpw) / 8;
    const kvReadGB8 = (2 * layers * kvHeads * headDim * 1 * ctx) / 1e9;
    const kvReadGB16 = (2 * layers * kvHeads * headDim * 2 * ctx) / 1e9;
    const kvReadSel = kvBytesSel === 2 ? kvReadGB16 : kvReadGB8;
    const totalSelGB = Math.max(activeWeightGB + kvReadSel, 1e-9);
    const totalGB8 = Math.max(activeWeightGB + kvReadGB8, 1e-9);
    const totalGB16 = Math.max(activeWeightGB + kvReadGB16, 1e-9);

    const effBw = bwGBs * (effPct / 100);
    const tpsSel = effBw / totalSelGB;
    const tpsPeak = bwGBs / totalSelGB;
    const tps8 = effBw / totalGB8;
    const tps16 = effBw / totalGB16;

    outTps.textContent = fmtTps(tpsSel);
    outEff.textContent = `${effPct}%`;
    outWeights.textContent = fmtDecGB(activeWeightGB);
    outKv.textContent = fmtDecGB(kvReadSel);
    outTotal.textContent = fmtDecGB(totalSelGB);
    outPeak.textContent = fmtTps(tpsPeak);
    out8.textContent = fmtTps(tps8);
    out16.textContent = fmtTps(tps16);

    const wPct = (activeWeightGB / totalSelGB) * 100;
    const kPct = Math.max(0, 100 - wPct);
    barWeights.setAttribute("x", "0");
    barWeights.setAttribute("width", wPct.toFixed(2));
    barKv.setAttribute("x", wPct.toFixed(2));
    barKv.setAttribute("width", kPct.toFixed(2));

    outPace.className = "verdict";
    if (tpsSel >= 60) {
      outPace.classList.add("verdict-ok");
      outPace.textContent = "Very fast — well ahead of reading speed and agent loops.";
    } else if (tpsSel >= 20) {
      outPace.classList.add("verdict-warn");
      outPace.textContent = "Comfortable interactive pace for chat and coding edits.";
    } else {
      outPace.classList.add("verdict-over");
      outPace.textContent = "Bandwidth-limited — try smaller quantization, MoE, or INT8 KV.";
    }

    if (elAdvSummary) {
      elAdvSummary.textContent =
        `${bwGBs} GB/s · ${effPct}% eff · ${activeB}B act · ${layers}L · ${kvHeads} KV · ${headDim}d`;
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
    btn.addEventListener("click", () => {
      elCtx.value = btn.getAttribute("data-spd-ctx") || "0";
      recompute();
    });
  }

  elHw.addEventListener("change", () => {
    if (elHw.value === "custom") {
      if (elAdvanced) elAdvanced.open = true;
      recompute();
    } else {
      applyHwPreset(elHw.value);
    }
  });

  elModel.addEventListener("change", () => {
    if (elModel.value === "custom") {
      if (elAdvanced) elAdvanced.open = true;
      recompute();
    } else {
      applyModelPreset(elModel.value);
    }
  });

  for (const el of [elQuant, elKvBits, elCtx, elBw, elEff, elActiveB, elLayers, elKvHeads, elHeadDim]) {
    el.addEventListener("input", () => {
      if (el === elBw && elHw.value !== "custom") {
        const hw = HW_PRESETS[elHw.value];
        if (hw && Number(elBw.value) !== hw.bwGBs) elHw.value = "custom";
      }
      if ((el === elActiveB || el === elLayers || el === elKvHeads || el === elHeadDim) && elModel.value !== "custom") {
        const m = MODEL_PRESETS[elModel.value];
        if (
          m &&
          (Number(elActiveB.value) !== m.activeB ||
            Number(elLayers.value) !== m.layers ||
            Number(elKvHeads.value) !== m.kvHeads ||
            Number(elHeadDim.value) !== m.headDim)
        ) {
          elModel.value = "custom";
        }
      }
      recompute();
    });
    el.addEventListener("change", recompute);
  }

  applyHwPreset(elHw.value || "rtx3090");
})();
