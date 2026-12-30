(() => {
  const PRESETS = {
    "dense-8b": {
      label: "8B Dense (GQA)",
      paramsB: 8.0,
      quant: "Q4_K_M",
      layers: 32,
      kvHeads: 8,
      headDim: 128,
      ctx: 32768,
    },
    "minicpm5-15b": {
      label: "MiniCPM5 15B-A2.5B (MoE)",
      paramsB: 15.0,
      quant: "Q4_K_M",
      layers: 40,
      kvHeads: 8,
      headDim: 128,
      ctx: 32768,
    },
    "muse-30b": {
      label: "Muse Glimmer 1.5 30B (Dense)",
      paramsB: 30.0,
      quant: "Q4_K_M",
      layers: 64,
      kvHeads: 8,
      headDim: 128,
      ctx: 32768,
    },
    "qwen36-35b": {
      label: "Qwen3.6 35B-A3B (MoE)",
      paramsB: 35.0,
      quant: "Q4_K_M",
      layers: 40,
      kvHeads: 4,
      headDim: 256,
      ctx: 65536,
    },
    "flint-40b": {
      label: "Flint 39.8B-A2.5B (MoE)",
      paramsB: 39.8,
      quant: "IQ4_XS",
      layers: 40,
      kvHeads: 4,
      headDim: 128,
      ctx: 65536,
    },
    "dense-70b": {
      label: "70B Dense (GQA)",
      paramsB: 70.0,
      quant: "Q4_K_M",
      layers: 80,
      kvHeads: 8,
      headDim: 128,
      ctx: 32768,
    },
    "nemochonk-95b": {
      label: "NemoChonk Nano 95B-A7B (MoE)",
      paramsB: 95.0,
      quant: "IQ4_XS",
      layers: 48,
      kvHeads: 8,
      headDim: 128,
      ctx: 65536,
    },
    "nemotron-120b": {
      label: "Nemotron 3.5 Super 120B-A12B (MoE)",
      paramsB: 120.0,
      quant: "NVFP4",
      layers: 52,
      kvHeads: 8,
      headDim: 128,
      ctx: 65536,
    },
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

  const GIB = 1024 ** 3;
  const form = document.getElementById("vram-form");
  if (!form) return;

  const elPreset = document.getElementById("preset");
  const elParams = document.getElementById("params-b");
  const elQuant = document.getElementById("quant");
  const elLayers = document.getElementById("layers");
  const elKvHeads = document.getElementById("kv-heads");
  const elHeadDim = document.getElementById("head-dim");
  const elCtx = document.getElementById("context");
  const elKvBits = document.getElementById("kv-bits");
  const elSessions = document.getElementById("sessions");
  const elVram = document.getElementById("vram-gib");
  const elReserve = document.getElementById("reserve-gib");
  const elAdvanced = document.getElementById("calc-advanced");
  const elAdvSummary = document.getElementById("adv-summary");

  const outWeights = document.getElementById("out-weights");
  const outKv = document.getElementById("out-kv");
  const outKvAlt = document.getElementById("out-kv-alt");
  const outReserve = document.getElementById("out-reserve");
  const outTotal = document.getElementById("out-total");
  const outVramCap = document.getElementById("out-vram-cap");
  const outHeadroom = document.getElementById("out-headroom");
  const outMax8 = document.getElementById("out-max-8");
  const outMax16 = document.getElementById("out-max-16");
  const outVerdict = document.getElementById("out-verdict");

  const barWrap = document.getElementById("vram-bar-wrap");
  const barSvg = document.getElementById("vram-bar");
  const barWeights = document.getElementById("bar-weights");
  const barKv = document.getElementById("bar-kv");
  const barReserve = document.getElementById("bar-reserve");

  const ctxPills = Array.from(document.querySelectorAll("[data-ctx]"));
  const vramPills = Array.from(document.querySelectorAll("[data-vram]"));

  function num(el, fallback, minVal) {
    const v = Number(el.value);
    if (!Number.isFinite(v) || v < minVal) return fallback;
    return v;
  }

  function fmtGiB(bytes) {
    return `${(bytes / GIB).toFixed(2)} GiB`;
  }

  function fmtTokens(tokens) {
    if (tokens <= 0) return "0 tokens";
    return `${Math.floor(tokens).toLocaleString("en-US")} tokens`;
  }

  function syncPills(buttons, attr, currentVal) {
    for (const btn of buttons) {
      const active = Number(btn.getAttribute(attr)) === currentVal;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    }
  }

  function updateBar(weightBytes, kvBytes, reserveBytes, vramBytes) {
    const totalBytes = weightBytes + kvBytes + reserveBytes;
    const scale = Math.max(vramBytes, totalBytes, 1);
    const wPct = Math.max(0, Math.min(100, (weightBytes / scale) * 100));
    const kPct = Math.max(0, Math.min(100 - wPct, (kvBytes / scale) * 100));
    const rPct = Math.max(0, Math.min(100 - wPct - kPct, (reserveBytes / scale) * 100));

    barWeights.setAttribute("x", "0");
    barWeights.setAttribute("width", wPct.toFixed(2));
    barKv.setAttribute("x", wPct.toFixed(2));
    barKv.setAttribute("width", kPct.toFixed(2));
    barReserve.setAttribute("x", (wPct + kPct).toFixed(2));
    barReserve.setAttribute("width", rPct.toFixed(2));

    const over = totalBytes > vramBytes;
    barWrap.classList.toggle("is-over", over);
    barSvg.classList.toggle("is-over", over);
  }

  function applyPreset(key) {
    const p = PRESETS[key];
    if (!p) return;
    elParams.value = String(p.paramsB);
    elQuant.value = p.quant;
    elLayers.value = String(p.layers);
    elKvHeads.value = String(p.kvHeads);
    elHeadDim.value = String(p.headDim);
    elCtx.value = String(p.ctx);
    recompute();
  }

  function recompute() {
    const paramsB = num(elParams, 8.0, 0.1);
    const quant = elQuant.value in BPW ? elQuant.value : "Q4_K_M";
    const bpw = BPW[quant];
    const layers = num(elLayers, 32, 1);
    const kvHeads = num(elKvHeads, 8, 1);
    const headDim = num(elHeadDim, 128, 16);
    const ctx = num(elCtx, 32768, 512);
    const kvBytesPerElem = elKvBits.value === "16" ? 2 : 1;
    const sessions = num(elSessions, 1, 1);
    const vramGiB = num(elVram, 24, 1);
    const reserveGiB = num(elReserve, 1.5, 0);

    const vramBytes = vramGiB * GIB;
    const reserveBytes = reserveGiB * GIB;
    const weightBytes = (paramsB * 1e9 * bpw) / 8;
    const perTokenBytes16 = 2 * layers * kvHeads * headDim * 2;
    const perTokenBytes8 = 2 * layers * kvHeads * headDim * 1;
    const perTokenSelected = kvBytesPerElem === 2 ? perTokenBytes16 : perTokenBytes8;

    const kvBytesSelected = perTokenSelected * ctx * sessions;
    const kvBytesAlt = (kvBytesPerElem === 2 ? perTokenBytes8 : perTokenBytes16) * ctx * sessions;
    const totalBytes = weightBytes + kvBytesSelected + reserveBytes;
    const headroomBytes = vramBytes - totalBytes;

    const availableForKv = Math.max(0, vramBytes - weightBytes - reserveBytes);
    const maxCtx8 = Math.min(1048576, availableForKv / (perTokenBytes8 * sessions));
    const maxCtx16 = Math.min(1048576, availableForKv / (perTokenBytes16 * sessions));

    const altLabel = kvBytesPerElem === 2 ? "8-bit KV" : "16-bit KV";
    outWeights.textContent = fmtGiB(weightBytes);
    outKv.textContent = fmtGiB(kvBytesSelected);
    outKvAlt.textContent = `${altLabel}: ${fmtGiB(kvBytesAlt)}`;
    outReserve.textContent = fmtGiB(reserveBytes);
    outTotal.textContent = fmtGiB(totalBytes);
    outVramCap.textContent = `${vramGiB} GiB`;
    outHeadroom.textContent =
      headroomBytes >= 0 ? `${fmtGiB(headroomBytes)} free` : `${fmtGiB(-headroomBytes)} short`;
    outMax8.textContent = fmtTokens(maxCtx8);
    outMax16.textContent = fmtTokens(maxCtx16);

    if (elAdvSummary) {
      elAdvSummary.textContent =
        `${paramsB}B · ${layers}L · ${kvHeads} KV · ${headDim}d · ${sessions} sess · ${reserveGiB} GiB`;
    }

    syncPills(ctxPills, "data-ctx", ctx);
    syncPills(vramPills, "data-vram", vramGiB);
    updateBar(weightBytes, kvBytesSelected, reserveBytes, vramBytes);

    outVerdict.className = "verdict";
    if (headroomBytes >= 1.5 * GIB) {
      outVerdict.classList.add("verdict-ok");
      outVerdict.textContent = `Fits with ${fmtGiB(headroomBytes)} headroom remaining.`;
    } else if (headroomBytes >= 0) {
      outVerdict.classList.add("verdict-warn");
      outVerdict.textContent = "Tight fit — try 8-bit KV or a smaller quantization for margin.";
    } else {
      outVerdict.classList.add("verdict-over");
      const altFits = weightBytes + kvBytesAlt + reserveBytes <= vramBytes;
      outVerdict.textContent = altFits
        ? `Over by ${fmtGiB(-headroomBytes)} — switching to ${altLabel} fits inside ${vramGiB} GiB.`
        : `Over by ${fmtGiB(-headroomBytes)} — lower context, use smaller weights, or add GPU memory.`;
    }
  }

  for (const btn of ctxPills) {
    btn.addEventListener("click", () => {
      elCtx.value = btn.getAttribute("data-ctx") || "32768";
      recompute();
    });
  }

  for (const btn of vramPills) {
    btn.addEventListener("click", () => {
      elVram.value = btn.getAttribute("data-vram") || "24";
      recompute();
    });
  }

  elPreset.addEventListener("change", () => {
    if (elPreset.value === "custom") {
      if (elAdvanced) elAdvanced.open = true;
      recompute();
    } else {
      applyPreset(elPreset.value);
    }
  });

  for (const el of [
    elParams,
    elQuant,
    elLayers,
    elKvHeads,
    elHeadDim,
    elCtx,
    elKvBits,
    elSessions,
    elVram,
    elReserve,
  ]) {
    el.addEventListener("input", () => {
      if (
        el !== elKvBits &&
        el !== elSessions &&
        el !== elVram &&
        el !== elReserve &&
        el !== elQuant &&
        el !== elCtx &&
        elPreset.value !== "custom"
      ) {
        const p = PRESETS[elPreset.value];
        if (
          p &&
          (Number(elParams.value) !== p.paramsB ||
            Number(elLayers.value) !== p.layers ||
            Number(elKvHeads.value) !== p.kvHeads ||
            Number(elHeadDim.value) !== p.headDim)
        ) {
          elPreset.value = "custom";
        }
      }
      recompute();
    });
    el.addEventListener("change", recompute);
  }

  applyPreset(elPreset.value || "dense-8b");
})();
