(() => {
  function initHfLookup({ bpw, recompute }) {
    // Hugging Face lookup: read the model's config.json and GGUF file list, then export a serve command.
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
    const elPreset = document.getElementById("preset");
    const hfForm = document.getElementById("hf-form");
    const elHfModel = document.getElementById("hf-model");
    const elHfStatus = document.getElementById("hf-status");
    const elHfResults = document.getElementById("hf-results");
    const elHfExport = document.getElementById("hf-export");
    const elHfRepo = document.getElementById("hf-repo");
    const elHfRepoLink = document.getElementById("hf-repo-link");
    const elHfFiles = document.getElementById("hf-files");
    const elHfCommand = document.getElementById("hf-command");
    const elHfCopyCmd = document.getElementById("hf-copy-cmd");
    const elHfCopyJson = document.getElementById("hf-copy-json");
    const REPO_RE = /^([A-Za-z0-9._-]+)\/([A-Za-z0-9._-]+)$/;

    function parseRepo(raw) {
      const value = raw
        .trim()
        .replace(/^https?:\/\/(www\.)?huggingface\.co\//i, "")
        .replace(/\/(tree|blob|resolve)\/.*$/, "")
        .replace(/\/+$/, "");
      return REPO_RE.test(value) ? value : null;
    }

    function quantFromName(name) {
      const upper = name.toUpperCase();
      return Object.keys(bpw)
        .sort((a, b) => b.length - a.length)
        .find((q) => upper.includes(q)) || null;
    }

    function applyConfig(cfg, info) {
      const layers = Number(cfg.num_hidden_layers);
      const kvHeads = Number(cfg.num_key_value_heads);
      const headDim = Number(cfg.head_dim) || Number(cfg.hidden_size) / Number(cfg.num_attention_heads);
      const total = info && info.safetensors && info.safetensors.total;
      if (Number.isFinite(layers) && layers > 0) elLayers.value = String(layers);
      if (Number.isFinite(kvHeads) && kvHeads > 0) elKvHeads.value = String(kvHeads);
      if (Number.isFinite(headDim) && headDim > 0) elHeadDim.value = String(Math.round(headDim));
      if (Number.isFinite(total) && total > 0) elParams.value = (total / 1e9).toFixed(1);
      elPreset.value = "custom";
      if (elAdvanced) elAdvanced.open = true;
    }

    function paramsFromName(repo) {
      const name = repo.split("/").pop() || "";
      const match = /(?:^|[-_])(\d+(?:\.\d+)?)B(?:$|[-_.])/i.exec(name);
      return match ? Number(match[1]) : null;
    }

    function renderExport(repo, files, currentQuant) {
      elHfRepo.textContent = repo;
      elHfRepoLink.href = `https://huggingface.co/${repo}`;
      elHfFiles.replaceChildren();
      const preferred = files.find((f) => quantFromName(f) === currentQuant) || files[0];
      const shown = preferred ? [preferred, ...files.filter((f) => f !== preferred)].slice(0, 6) : [];
      for (const file of shown) {
        const a = document.createElement("a");
        a.textContent = file.split("/").pop();
        a.href = `https://huggingface.co/${repo}/resolve/main/${file.split("/").map(encodeURIComponent).join("/")}`;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        elHfFiles.append(a);
      }
      if (preferred) {
        const name = preferred.split("/").pop();
        elHfCommand.textContent =
          `hf download ${repo} --include "${preferred}" --local-dir ./models\n` +
          `target/release/fifisrv serve --model ./models/${name}`;
      } else {
        elHfCommand.textContent =
          `hf download ${repo} --local-dir ./models\n` +
          `target/release/fifisrv serve --model ./models/<gguf-file>`;
      }
      elHfExport.hidden = false;
      return preferred ? quantFromName(preferred) : null;
    }

    async function loadHfModel(repo) {
      elHfStatus.textContent = `Loading ${repo}…`;
      const urls = [
        `https://huggingface.co/api/models/${repo}`,
        `https://huggingface.co/${repo}/resolve/main/config.json`,
      ];
      const results = await Promise.allSettled(urls.map((u) => fetch(u)));
      const jsonOf = (r) => (r.status === "fulfilled" && r.value.ok ? r.value.json() : Promise.resolve(null));
      const [info, cfg] = await Promise.all(results.map(jsonOf));
      if (!info && !cfg) {
        elHfStatus.textContent = `No Hugging Face model found at ${repo}.`;
        elHfExport.hidden = true;
        return;
      }
      const files = ((info && info.siblings) || [])
        .map((s) => s.rfilename)
        .filter((n) => n.endsWith(".gguf"));
      applyConfig(cfg || {}, info);
      if (!(info && info.safetensors && info.safetensors.total)) {
        const inferred = paramsFromName(repo);
        if (inferred) elParams.value = String(inferred);
      }
      const fileQuant = renderExport(repo, files, elQuant.value);
      if (fileQuant) elQuant.value = fileQuant;
      recompute();
      const parts = [`Loaded ${repo}`];
      if (cfg && cfg.num_hidden_layers) parts.push(`${cfg.num_hidden_layers} layers`);
      if (info && info.safetensors && info.safetensors.total) {
        parts.push(`${(info.safetensors.total / 1e9).toFixed(1)}B params`);
      }
      if (!cfg) parts.push("no config.json — set layer and head fields manually");
      if (!(info && info.safetensors && info.safetensors.total) && !paramsFromName(repo)) {
        parts.push("set parameters manually");
      }
      elHfStatus.textContent = `${parts.join(" · ")}.`;
    }

    async function copyText(text, btn) {
      try {
        await navigator.clipboard.writeText(text);
        const previous = btn.textContent;
        btn.textContent = "Copied";
        setTimeout(() => { btn.textContent = previous; }, 1400);
      } catch {
        elHfStatus.textContent = "Clipboard unavailable in this browser.";
      }
    }

    function configJson() {
      return JSON.stringify({
        repo: elHfModel.value.trim(),
        paramsB: Number(elParams.value),
        quant: elQuant.value,
        layers: Number(elLayers.value),
        kvHeads: Number(elKvHeads.value),
        headDim: Number(elHeadDim.value),
        ctx: Number(elCtx.value),
        kvBits: Number(elKvBits.value),
        sessions: Number(elSessions.value),
        vramGiB: Number(elVram.value),
        reserveGiB: Number(elReserve.value),
      }, null, 2);
    }

    function fmtDownloads(n) {
      if (!Number.isFinite(n)) return "";
      if (n >= 1e6) return `${(n / 1e6).toFixed(1)}M downloads`;
      if (n >= 1e3) return `${Math.round(n / 1e3)}k downloads`;
      return `${n} downloads`;
    }

    function renderResults(models, query) {
      elHfResults.replaceChildren();
      elHfResults.hidden = false;
      if (models.length === 0) {
        elHfStatus.textContent = `No GGUF models found for "${query}".`;
        return;
      }
      for (const m of models) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "hf-result";
        const name = document.createElement("strong");
        name.textContent = m.id;
        const meta = document.createElement("span");
        meta.textContent = fmtDownloads(m.downloads);
        btn.append(name, meta);
        btn.addEventListener("click", () => {
          elHfModel.value = m.id;
          elHfResults.hidden = true;
          loadHfModel(m.id).catch(reportLookupError);
        });
        elHfResults.append(btn);
      }
      elHfStatus.textContent = `${models.length} GGUF models for "${query}" — select one.`;
    }

    function reportLookupError(err) {
      console.error("Hugging Face lookup failed", err);
      elHfStatus.textContent = "Could not reach huggingface.co. Check your connection and try again.";
    }

    async function searchModels(query) {
      elHfStatus.textContent = `Searching Hugging Face for "${query}"…`;
      const url =
        `https://huggingface.co/api/models?search=${encodeURIComponent(query)}` +
        "&filter=gguf&limit=8&sort=downloads&direction=-1";
      try {
        const res = await fetch(url);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const models = await res.json();
        renderResults(Array.isArray(models) ? models : [], query);
      } catch (err) {
        console.error("Hugging Face search failed", err);
        elHfStatus.textContent = "Could not reach huggingface.co. Check your connection and try again.";
      }
    }

    let searchTimer = null;
    if (hfForm) {
      hfForm.addEventListener("submit", (event) => {
        event.preventDefault();
        clearTimeout(searchTimer);
        const query = elHfModel.value.trim();
        if (!query) {
          elHfStatus.textContent = "Type a model name, for example Qwen3-8B.";
          return;
        }
        const repo = parseRepo(query);
        if (repo) {
          elHfResults.hidden = true;
          loadHfModel(repo).catch(reportLookupError);
        } else {
          searchModels(query);
        }
      });
      elHfModel.addEventListener("input", () => {
        clearTimeout(searchTimer);
        const query = elHfModel.value.trim();
        if (query.length < 2 || parseRepo(query)) {
          elHfResults.hidden = true;
          return;
        }
        searchTimer = setTimeout(() => searchModels(query), 350);
      });
    }
    if (elHfCopyCmd) elHfCopyCmd.addEventListener("click", () => copyText(elHfCommand.textContent, elHfCopyCmd));
    if (elHfCopyJson) elHfCopyJson.addEventListener("click", () => copyText(configJson(), elHfCopyJson));

  }

  window.initHfLookup = initHfLookup;
})();
