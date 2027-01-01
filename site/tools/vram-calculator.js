  const C = window.FifiCalc;
if (C) {
  const { GIB, BPW, num, fmtGiB, fmtTokens, syncPills, placeTiers, setSegments, vramVerdict } = C;

  const PRESETS = {
    "dense-8b": { label: "8B Dense (GQA)", moe: false, paramsB: 8.0, quant: "Q4_K_M", layers: 32, kvHeads: 8, headDim: 128, ctx: 32768 },
    "minicpm5-15b": { label: "MiniCPM5 15B-A2.5B (MoE)", moe: true, paramsB: 15.0, quant: "Q4_K_M", layers: 40, kvHeads: 8, headDim: 128, ctx: 32768 },
    "muse-30b": { label: "Muse Glimmer 1.5 30B (Dense)", moe: false, paramsB: 30.0, quant: "Q4_K_M", layers: 64, kvHeads: 8, headDim: 128, ctx: 32768 },
    "qwen36-35b": { label: "Qwen3.6 35B-A3B (MoE)", moe: true, paramsB: 35.0, quant: "Q4_K_M", layers: 40, kvHeads: 4, headDim: 256, ctx: 65536 },
    "flint-40b": { label: "Flint 39.8B-A2.5B (MoE)", moe: true, paramsB: 39.8, quant: "IQ4_XS", layers: 40, kvHeads: 4, headDim: 128, ctx: 65536 },
    "dense-70b": { label: "70B Dense (GQA)", moe: false, paramsB: 70.0, quant: "Q4_K_M", layers: 80, kvHeads: 8, headDim: 128, ctx: 32768 },
    "nemochonk-95b": { label: "NemoChonk Nano 95B-A7B (MoE)", moe: true, paramsB: 95.0, quant: "IQ4_XS", layers: 48, kvHeads: 8, headDim: 128, ctx: 65536 },
    "nemotron-120b": { label: "Nemotron 3.5 Super 120B-A12B (MoE)", moe: true, paramsB: 120.0, quant: "NVFP4", layers: 52, kvHeads: 8, headDim: 128, ctx: 65536 },
  };

  const form = document.getElementById("vram-form");
  if (form) {

  const el = (id) => document.getElementById(id);
  const elPreset = el("preset");
  const elParams = el("params-b");
  const elQuant = el("quant");
  const elLayers = el("layers");
  const elKvHeads = el("kv-heads");
  const elHeadDim = el("head-dim");
  const elCtx = el("context");
  const elKvBits = el("kv-bits");
  const elSessions = el("sessions");
  const elVram = el("vram-gib");
  const elReserve = el("reserve-gib");
  const elTierMode = el("tier-mode");
  const elHostRam = el("host-ram");
  const elNvme = el("nvme-gib");
  const elAdvanced = el("calc-advanced");
  const elAdvSummary = el("adv-summary");

  const out = {
    weights: el("out-weights"),
    kv: el("out-kv"),
    kvAlt: el("out-kv-alt"),
    reserve: el("out-reserve"),
    total: el("out-total"),
    vramCap: el("out-vram-cap"),
    headroom: el("out-headroom"),
    max8: el("out-max-8"),
    max16: el("out-max-16"),
    verdict: el("out-verdict"),
    tierTotal: el("tier-total"),
    tierVram: el("out-tier-vram"),
    tierRam: el("out-tier-ram"),
    tierNvme: el("out-tier-nvme"),
    kvSplit: el("out-kv-split"),
    tierNote: el("tier-note"),
  };

  const barWrap = el("vram-bar-wrap");
  const barSvg = el("vram-bar");
  const barWeights = el("bar-weights");
  const barKv = el("bar-kv");
  const barReserve = el("bar-reserve");
  const barTiers = [el("bar-tier-vram"), el("bar-tier-ram"), el("bar-tier-nvme")];
  const ctxPills = Array.from(document.querySelectorAll("[data-ctx]"));
  const vramPills = Array.from(document.querySelectorAll("[data-vram]"));
  const inputs = [elParams, elQuant, elLayers, elKvHeads, elHeadDim, elCtx, elKvBits, elSessions, elVram, elReserve, elHostRam, elNvme];

  function updateBar(weightBytes, kvBytes, reserveBytes, vramBytes) {
    setSegments([barWeights, barKv, barReserve], [weightBytes, kvBytes, reserveBytes], vramBytes);
    const over = weightBytes + kvBytes + reserveBytes > vramBytes;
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

  function altKvOption(weightBytes, reserveBytes, vramBytes, perTokenBytes8, perTokenBytes16, ctx, sessions) {
    const switchTo8 = elKvBits.value === "16";
    const label = switchTo8 ? "8-bit KV" : "16-bit KV";
    const altBytes = (switchTo8 ? perTokenBytes8 : perTokenBytes16) * ctx * sessions;
    return { label, fits: weightBytes + altBytes + reserveBytes <= vramBytes, vramGiB: num(elVram, 24, 1) };
  }

  function recompute() {
    const paramsB = num(elParams, 8.0, 0.1);
    const quant = elQuant.value in BPW ? elQuant.value : "Q4_K_M";
    const bpw = BPW[quant];
    const layers = num(elLayers, 32, 1);
    const kvHeads = num(elKvHeads, 8, 1);
    const headDim = num(elHeadDim, 128, 16);
    const ctx = num(elCtx, 32768, 512);
    const kvElems = elKvBits.value === "16" ? 2 : 1;
    const sessions = num(elSessions, 1, 1);
    const vramGiB = num(elVram, 24, 1);
    const reserveGiB = num(elReserve, 1.5, 0);
    const mode = elTierMode.value;
    const hostRam = num(elHostRam, 32, 1);
    const nvmeGiB = mode === "nvme" ? num(elNvme, 512, 0) : 0;

    const vramBytes = vramGiB * GIB;
    const reserveBytes = reserveGiB * GIB;
    const weightBytes = (paramsB * 1e9 * bpw) / 8;
    const perTokenBytes16 = 2 * layers * kvHeads * headDim * 2;
    const perTokenBytes8 = 2 * layers * kvHeads * headDim * 1;
    const kvBytes = (kvElems === 2 ? perTokenBytes16 : perTokenBytes8) * ctx * sessions;
    const kvBytesAlt = (kvElems === 2 ? perTokenBytes8 : perTokenBytes16) * ctx * sessions;
    const totalBytes = weightBytes + kvBytes + reserveBytes;
    const headroomBytes = vramBytes - totalBytes;

    const availableForKv = Math.max(0, vramBytes - weightBytes - reserveBytes);
    const maxCtx8 = Math.min(1048576, availableForKv / (perTokenBytes8 * sessions));
    const maxCtx16 = Math.min(1048576, availableForKv / (perTokenBytes16 * sessions));

    const placement = placeTiers({
      weightBytes, kvBytes, reserveBytes, vramBytes, ramGiB: hostRam, nvmeGiB, mode,
      moe: Boolean(PRESETS[elPreset.value]?.moe),
    });

    out.weights.textContent = fmtGiB(weightBytes);
    out.kv.textContent = fmtGiB(kvBytes);
    out.kvAlt.textContent = `${kvElems === 2 ? "8-bit KV" : "16-bit KV"}: ${fmtGiB(kvBytesAlt)}`;
    out.reserve.textContent = fmtGiB(reserveBytes);
    out.total.textContent = fmtGiB(totalBytes);
    out.vramCap.textContent = `${vramGiB} GiB`;
    out.max8.textContent = fmtTokens(maxCtx8);
    out.max16.textContent = fmtTokens(maxCtx16);

    const spanning = mode !== "vram";
    el("tier-capacity").hidden = !spanning;
    el("nvme-field").hidden = mode !== "nvme";
    el("tier-placement").hidden = !spanning;
    el("tier-nvme-row").hidden = mode !== "nvme";
    el("tier-mode").setAttribute("aria-controls", "tier-capacity tier-placement");

    if (spanning) {
      const ramCap = Math.max(0, (hostRam - C.OS_RAM_RESERVE_GIB) * GIB);
      const hotHeadroom = Math.max(0, vramBytes - reserveBytes) - placement.vram;
      out.headroom.textContent = placement.limitingTier ? `${fmtGiB(placement.unplaced)} short` : `${fmtGiB(hotHeadroom)} VRAM free`;
      out.tierTotal.textContent = fmtGiB(totalBytes);
      out.tierVram.textContent = fmtGiB(placement.vram);
      out.tierRam.textContent = `${fmtGiB(placement.ram)} / ${fmtGiB(ramCap)}`;
      out.tierNvme.textContent = `${fmtGiB(placement.nvme)} / ${fmtGiB(nvmeGiB * GIB)}`;
      out.kvSplit.textContent = `${fmtGiB(placement.kvVram)} / ${fmtGiB(placement.kvRam + placement.kvNvme)}`;
      out.tierNote.textContent = placement.canStreamWeights
        ? "MoE cold experts stream from pinned host RAM, then NVMe. 1 GiB host RAM stays reserved for the OS; fifisrv checks exact admission at startup."
        : "Dense weights do not stream; only KV/prefix state may spill to host RAM or NVMe.";
      setSegments(barTiers, [placement.vram, placement.ram, placement.nvme], Math.max(placement.vram + ramCap, placement.vram + placement.ram + placement.nvme, 1));
    } else {
      out.headroom.textContent = headroomBytes >= 0 ? `${fmtGiB(headroomBytes)} free` : `${fmtGiB(-headroomBytes)} short`;
    }

    syncPills(ctxPills, "data-ctx", ctx);
    syncPills(vramPills, "data-vram", vramGiB);
    updateBar(weightBytes, kvBytes, reserveBytes, vramBytes);

    const alt = altKvOption(weightBytes, reserveBytes, vramBytes, perTokenBytes8, perTokenBytes16, ctx, sessions);
    const vramHeadroomBytes = Math.max(0, vramBytes - reserveBytes) - placement.vram;
    const verdict = vramVerdict(headroomBytes, placement, spanning, alt, vramHeadroomBytes);
    out.verdict.className = `verdict ${verdict.cls}`;
    out.verdict.textContent = verdict.text;
    if (elAdvSummary) {
      elAdvSummary.textContent = `${paramsB}B · ${layers}L · ${kvHeads} KV · ${headDim}d · ${sessions} sess · ${reserveGiB} GiB`;
    }
    syncUrlState();
  }

  function syncUrlState() {
    const params = new URLSearchParams({
      preset: elPreset.value, quant: elQuant.value, ctx: elCtx.value,
      kv: elKvBits.value, vram: elVram.value, tier: elTierMode.value,
      ram: elHostRam.value, nvme: elNvme.value,
    });
    history.replaceState(null, "", `#${params.toString()}`);
  }

  function restoreUrlState() {
    if (!location.hash.startsWith("#preset=")) return;
    const p = new URLSearchParams(location.hash.slice(1));
    const set = (id, key) => { if (p.has(key) && el(id)) el(id).value = p.get(key); };
    set("preset", "preset"); set("quant", "quant"); set("context", "ctx");
    set("kv-bits", "kv"); set("vram-gib", "vram"); set("tier-mode", "tier");
    set("host-ram", "ram"); set("nvme-gib", "nvme");
  }

  for (const btn of ctxPills) {
    btn.addEventListener("click", () => { elCtx.value = btn.getAttribute("data-ctx") || "32768"; recompute(); });
  }
  for (const btn of vramPills) {
    btn.addEventListener("click", () => { elVram.value = btn.getAttribute("data-vram") || "24"; recompute(); });
  }
  elPreset.addEventListener("change", () => {
    if (elPreset.value === "custom") { if (elAdvanced) elAdvanced.open = true; recompute(); }
    else applyPreset(elPreset.value);
  });
  elTierMode.addEventListener("change", recompute);

  for (const inputEl of inputs) {
    inputEl.addEventListener("input", () => {
      const min = Number(inputEl.min);
      const max = Number(inputEl.max);
      inputEl.setAttribute("aria-invalid", inputEl.value === "" || Number(inputEl.value) < min || Number(inputEl.value) > max ? "true" : "false");
      if (inputEl !== elKvBits && inputEl !== elSessions && inputEl !== elVram && inputEl !== elReserve && inputEl !== elQuant && inputEl !== elCtx && elPreset.value !== "custom") {
        const p = PRESETS[elPreset.value];
        if (p && (Number(elParams.value) !== p.paramsB || Number(elLayers.value) !== p.layers || Number(elKvHeads.value) !== p.kvHeads || Number(elHeadDim.value) !== p.headDim)) {
          elPreset.value = "custom";
        }
      }
      recompute();
    });
    inputEl.addEventListener("change", recompute);
  }

  const share = el("calc-share");
  if (share) {
    share.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(location.href);
        share.textContent = "Copied";
        setTimeout(() => { share.textContent = "Copy link"; }, 1800);
      } catch {
        share.textContent = "Copy from address bar";
        setTimeout(() => { share.textContent = "Copy link"; }, 1800);
      }
    });
  }

  restoreUrlState();
  if (window.initHfLookup) window.initHfLookup({ bpw: BPW, recompute });
  if (!location.hash.startsWith("#preset=")) applyPreset(elPreset.value || "dense-8b");
  else recompute();
  }
}
