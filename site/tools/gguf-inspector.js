(() => {
  const MAGIC_GGUF = 0x46554747; // "GGUF" little-endian
  const INITIAL_SLICE = 8 * 1024 * 1024;
  const MAX_SLICE = 32 * 1024 * 1024;

  const FILE_TYPES = {
    0: "ALL_F32",
    1: "MOSTLY_F16",
    2: "MOSTLY_Q4_0",
    3: "MOSTLY_Q4_1",
    7: "MOSTLY_Q8_0",
    8: "MOSTLY_Q5_0",
    9: "MOSTLY_Q5_1",
    10: "MOSTLY_Q2_K",
    11: "MOSTLY_Q3_K_S",
    12: "MOSTLY_Q3_K_M",
    13: "MOSTLY_Q3_K_L",
    14: "MOSTLY_Q4_K_S",
    15: "MOSTLY_Q4_K_M",
    16: "MOSTLY_Q5_K_S",
    17: "MOSTLY_Q5_K_M",
    18: "MOSTLY_Q6_K",
    19: "MOSTLY_IQ2_XXS",
    20: "MOSTLY_IQ2_XS",
    21: "MOSTLY_Q2_K_S",
    22: "MOSTLY_IQ3_XS",
    23: "MOSTLY_IQ3_XXS",
    24: "MOSTLY_IQ1_S",
    25: "MOSTLY_IQ4_NL",
    26: "MOSTLY_IQ3_S",
    27: "MOSTLY_IQ3_M",
    28: "MOSTLY_IQ2_S",
    29: "MOSTLY_IQ2_M",
    30: "MOSTLY_IQ4_XS",
    31: "MOSTLY_IQ1_M",
    32: "MOSTLY_BF16",
  };

  const FIFI_ARCH_MAP = {
    qwen35moe: "Supported (check model doc for exact family)",
    qwen35: "Supported for SenseNova-Decision when decision.type=sensenova-decision",
    qwen3moe: "Check exact family entry in fifi doc/reference/models.md",
    flint: "Supported on CUDA, Apple Silicon Metal, and MLX",
    raon1: "Supported on NVIDIA CUDA (Ampere+)",
    gemma4: "Supported for Nemotron Bolt E4B on CUDA",
    mellum: "Supported on Apple Silicon Metal",
    "muse-glimmer": "Supported on CUDA (and opt-in Metal; requires HF tokenizer_dir)",
    minicpm5_moe: "Implemented on CUDA (not yet qualified)",
    nemochonk: "Implemented on discrete Linux CUDA with Tekken v15 tokenizer (not yet qualified)",
    inkling2: "Supported via inkling2_mini / inkling2_loop",
    inkling2_loop: "Supported on CUDA and CPU via --config",
    qwen4: "Source tree only (loading verified, execution not implemented)",
  };

  class Reader {
    constructor(buffer) {
      this.view = new DataView(buffer);
      this.bytes = new Uint8Array(buffer);
      this.offset = 0;
      this.decoder = new TextDecoder("utf-8", { fatal: false });
    }
    ensure(n) {
      if (this.offset + n > this.view.byteLength) {
        const err = new Error("TRUNCATED");
        err.code = "TRUNCATED";
        throw err;
      }
    }
    u8() {
      this.ensure(1);
      return this.view.getUint8(this.offset++);
    }
    i8() {
      this.ensure(1);
      return this.view.getInt8(this.offset++);
    }
    u16() {
      this.ensure(2);
      const v = this.view.getUint16(this.offset, true);
      this.offset += 2;
      return v;
    }
    i16() {
      this.ensure(2);
      const v = this.view.getInt16(this.offset, true);
      this.offset += 2;
      return v;
    }
    u32() {
      this.ensure(4);
      const v = this.view.getUint32(this.offset, true);
      this.offset += 4;
      return v;
    }
    i32() {
      this.ensure(4);
      const v = this.view.getInt32(this.offset, true);
      this.offset += 4;
      return v;
    }
    f32() {
      this.ensure(4);
      const v = this.view.getFloat32(this.offset, true);
      this.offset += 4;
      return v;
    }
    f64() {
      this.ensure(8);
      const v = this.view.getFloat64(this.offset, true);
      this.offset += 8;
      return v;
    }
    u64() {
      this.ensure(8);
      const v = this.view.getBigUint64(this.offset, true);
      this.offset += 8;
      return v;
    }
    i64() {
      this.ensure(8);
      const v = this.view.getBigInt64(this.offset, true);
      this.offset += 8;
      return v;
    }
    str() {
      const lenBig = this.u64();
      if (lenBig > BigInt(16 * 1024 * 1024)) {
        throw new Error(`String too large to inspect safely (${lenBig} bytes).`);
      }
      const len = Number(lenBig);
      this.ensure(len);
      const slice = this.bytes.subarray(this.offset, this.offset + len);
      this.offset += len;
      return this.decoder.decode(slice);
    }
    scalarSize(typeId) {
      switch (typeId) {
        case 0:
        case 1:
        case 7:
          return 1;
        case 2:
        case 3:
          return 2;
        case 4:
        case 5:
        case 6:
          return 4;
        case 10:
        case 11:
        case 12:
          return 8;
        default:
          return -1;
      }
    }
    value(typeId) {
      switch (typeId) {
        case 0: return this.u8();
        case 1: return this.i8();
        case 2: return this.u16();
        case 3: return this.i16();
        case 4: return this.u32();
        case 5: return this.i32();
        case 6: return Number(this.f32().toPrecision(6));
        case 7: return this.u8() !== 0;
        case 8: return this.str();
        case 9: {
          const elemType = this.u32();
          const countBig = this.u64();
          const count = Number(countBig);
          if (countBig > BigInt(5_000_000)) {
            throw new Error(`Array too large (${countBig} items).`);
          }
          if (elemType === 8) {
            const sample = [];
            for (let i = 0; i < count; i++) {
              const s = this.str();
              if (i < 5) sample.push(s);
            }
            if (count <= 5) return sample;
            return `[array of ${count.toLocaleString("en-US")} strings; e.g. ${sample.join(", ")}]`;
          }
          const sz = this.scalarSize(elemType);
          if (sz > 0) {
            if (count <= 8) {
              const items = [];
              for (let i = 0; i < count; i++) items.push(this.value(elemType));
              return items;
            }
            this.ensure(count * sz);
            this.offset += count * sz;
            return `[array of ${count.toLocaleString("en-US")} values]`;
          }
          throw new Error(`Unsupported nested GGUF array element type ${elemType}.`);
        }
        case 10: return this.u64().toString();
        case 11: return this.i64().toString();
        case 12: return Number(this.f64().toPrecision(10));
        default:
          throw new Error(`Unknown GGUF metadata value type: ${typeId}`);
      }
    }
  }

  function parseGgufHeader(buffer) {
    const r = new Reader(buffer);
    const magic = r.u32();
    if (magic !== MAGIC_GGUF) {
      throw new Error("This file does not start with the GGUF magic header (expected bytes 'GGUF').");
    }
    const version = r.u32();
    if (version < 2 || version > 3) {
      throw new Error(`Unsupported GGUF version ${version} (this inspector supports versions 2 and 3).`);
    }
    const tensorCount = r.u64();
    const kvCountBig = r.u64();
    if (kvCountBig > BigInt(20000)) {
      throw new Error(`Header declares ${kvCountBig} metadata keys (refusing unexpectedly huge header).`);
    }
    const kvCount = Number(kvCountBig);
    const kv = {};
    const entries = [];
    for (let i = 0; i < kvCount; i++) {
      const key = r.str();
      const typeId = r.u32();
      const val = r.value(typeId);
      kv[key] = val;
      entries.push([key, val]);
    }
    return {
      version,
      tensorCount: tensorCount.toString(),
      kvCount,
      headerBytesRead: r.offset,
      kv,
      entries,
    };
  }

  function formatBytes(bytes) {
    if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GiB`;
    if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(2)} MiB`;
    if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
    return `${bytes} B`;
  }

  function formatValue(val) {
    if (Array.isArray(val)) return val.join(", ");
    const s = String(val);
    return s.length > 260 ? `${s.slice(0, 260)}… (${s.length} chars)` : s;
  }

  const fileInput = document.getElementById("gguf-file");
  const dropzone = document.getElementById("gguf-dropzone");
  const dropTextEl = document.getElementById("gguf-drop-text");
  const chooseLabelEl = document.getElementById("gguf-choose-label");
  const statusEl = document.getElementById("gguf-status");
  const resultsEl = document.getElementById("gguf-results");
  const summaryEl = document.getElementById("gguf-summary");
  const compatEl = document.getElementById("gguf-compat");
  const filterEl = document.getElementById("gguf-filter");
  const countEl = document.getElementById("gguf-count");
  const tbodyEl = document.getElementById("gguf-tbody");
  const defaultDropText = dropTextEl ? dropTextEl.textContent : "";

  if (!fileInput || !dropzone) return;

  let currentEntries = [];

  function resetDropzone() {
    dropzone.classList.remove("is-loaded");
    if (dropTextEl) dropTextEl.textContent = defaultDropText;
    if (chooseLabelEl) chooseLabelEl.textContent = "Choose .gguf file";
  }

  function renderTable() {
    const query = (filterEl.value || "").trim().toLowerCase();
    const frag = document.createDocumentFragment();
    let shown = 0;
    for (const [key, val] of currentEntries) {
      const valStr = formatValue(val);
      if (query && !key.toLowerCase().includes(query) && !valStr.toLowerCase().includes(query)) {
        continue;
      }
      const tr = document.createElement("tr");
      const tdKey = document.createElement("td");
      const code = document.createElement("code");
      code.textContent = key;
      tdKey.appendChild(code);

      const tdVal = document.createElement("td");
      tdVal.textContent = valStr;

      tr.appendChild(tdKey);
      tr.appendChild(tdVal);
      frag.appendChild(tr);
      shown++;
    }
    tbodyEl.replaceChildren(frag);
    if (countEl) {
      countEl.textContent = `${shown} of ${currentEntries.length} keys`;
    }
    if (shown === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 2;
      td.textContent = "No metadata keys match your filter.";
      tr.appendChild(td);
      tbodyEl.replaceChildren(tr);
    }
  }

  function addSpecCell(label, value) {
    const card = document.createElement("div");
    card.className = "spec-cell";
    const dt = document.createElement("span");
    dt.className = "stat-label";
    dt.textContent = label;
    const dd = document.createElement("strong");
    dd.className = "stat-value";
    dd.textContent = value;
    card.appendChild(dt);
    card.appendChild(dd);
    return card;
  }

  async function inspectFile(file) {
    if (!file) return;
    resultsEl.hidden = true;
    statusEl.className = "verdict verdict-warn";
    statusEl.hidden = false;
    statusEl.textContent = `Reading header of ${file.name} locally in browser…`;

    let parsed = null;
    let sliceSize = Math.min(file.size, INITIAL_SLICE);
    let lastError = null;

    while (true) {
      try {
        const buf = await file.slice(0, sliceSize).arrayBuffer();
        parsed = parseGgufHeader(buf);
        break;
      } catch (err) {
        if (err && err.code === "TRUNCATED" && sliceSize < file.size && sliceSize < MAX_SLICE) {
          sliceSize = Math.min(file.size, sliceSize * 2, MAX_SLICE);
          continue;
        }
        lastError = err;
        break;
      }
    }

    if (!parsed) {
      resetDropzone();
      statusEl.className = "verdict verdict-over";
      statusEl.textContent =
        lastError && lastError.code === "TRUNCATED"
          ? `Header exceeded the ${formatBytes(MAX_SLICE)} browser inspection cap (likely a very large embedded tokenizer array).`
          : `Could not parse GGUF header: ${lastError ? lastError.message : "unknown error"}`;
      return;
    }

    const kv = parsed.kv;
    const arch = typeof kv["general.architecture"] === "string" ? kv["general.architecture"] : "unknown";
    const name = typeof kv["general.name"] === "string" ? kv["general.name"] : file.name;
    const rawFileType = kv["general.file_type"];
    const quantLabel =
      typeof rawFileType === "number" && rawFileType in FILE_TYPES
        ? `${FILE_TYPES[rawFileType]} (${rawFileType})`
        : rawFileType !== undefined
          ? String(rawFileType)
          : "not recorded";

    const ctxLen = kv[`${arch}.context_length`];
    const blocks = kv[`${arch}.block_count`];
    const heads = kv[`${arch}.attention.head_count`];
    const kvHeads = kv[`${arch}.attention.head_count_kv`];
    const experts = kv[`${arch}.expert_count`];
    const expertsUsed = kv[`${arch}.expert_used_count`];
    const tokModel = kv["tokenizer.ggml.model"];
    const hasTemplate = typeof kv["tokenizer.chat_template"] === "string";

    const cards = [
      ["Name", name],
      ["Architecture", arch],
      ["Quantization", quantLabel],
      ["GGUF version", `v${parsed.version}`],
      ["File size", formatBytes(file.size)],
      ["Tensor count", Number(parsed.tensorCount).toLocaleString("en-US")],
      ["Context length", ctxLen !== undefined ? Number(ctxLen).toLocaleString("en-US") : "—"],
      ["Layers", blocks !== undefined ? String(blocks) : "—"],
      ["Attention / KV heads", heads !== undefined ? `${heads} / ${kvHeads ?? heads}` : "—"],
      ["MoE experts", experts !== undefined ? `${experts} total / ${expertsUsed ?? "?"} active` : "Dense / n/a"],
      ["Tokenizer", tokModel ? `${tokModel}${hasTemplate ? " + chat template" : ""}` : hasTemplate ? "chat template present" : "—"],
      ["Header bytes read", formatBytes(parsed.headerBytesRead)],
    ];

    summaryEl.replaceChildren(...cards.map(([l, v]) => addSpecCell(l, v)));

    const note = FIFI_ARCH_MAP[arch];
    compatEl.className = "verdict";
    if (note) {
      compatEl.classList.add("verdict-ok");
      compatEl.textContent = `fifi architecture note (${arch}): ${note}.`;
    } else {
      compatEl.classList.add("verdict-warn");
      compatEl.textContent = `fifi architecture note (${arch}): Not listed in the built-in mapping — check doc/reference/models.md before serving.`;
    }

    currentEntries = parsed.entries;
    filterEl.value = "";
    renderTable();

    dropzone.classList.add("is-loaded");
    if (dropTextEl) {
      dropTextEl.textContent = `${file.name} · ${formatBytes(file.size)} · ${parsed.kvCount} metadata keys (read locally, zero upload)`;
    }
    if (chooseLabelEl) chooseLabelEl.textContent = "Load another .gguf";
    statusEl.hidden = true;
    resultsEl.hidden = false;
  }

  fileInput.addEventListener("change", () => {
    const file = fileInput.files && fileInput.files[0];
    if (file) inspectFile(file);
  });

  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("drag-over");
  });
  dropzone.addEventListener("dragleave", () => {
    dropzone.classList.remove("drag-over");
  });
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("drag-over");
    const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (file) inspectFile(file);
  });

  filterEl.addEventListener("input", renderTable);
})();
