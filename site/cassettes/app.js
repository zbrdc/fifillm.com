(() => {
  const CATALOG_URL = "./catalog.json";
  const STORAGE_KEY = "fifi.cassettes.saved.v1";
  const MAX_CARD_BYTES = 1048576;
  const REQUIRED_CARD_STRINGS = [
    "name",
    "version",
    "specialist_mode",
    "manifest_file",
    "manifest_sha256",
    "payload_file",
    "payload_sha256",
  ];
  const REQUIRED_CARD_LISTS = ["capabilities", "modified_tensors", "license_flags"];
  const REQUIRED_BASE_KEYS = [
    "arch",
    "source_file_size",
    "expert_count",
    "block_count",
    "model_id",
  ];
  const REQUIRED_CARD_OBJECTS = ["training", "evaluation", "qualification"];

  const $ = (id) => document.getElementById(id);

  let catalog = [];
  let onlySaved = false;
  let loadFailed = false;
  let loadedOnce = false;
  const bookmarks = loadBookmarks();

  function loadBookmarks() {
    const saved = new Set();
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (!raw) return saved;
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        for (const item of parsed) {
          if (typeof item === "string" && item.trim()) {
            saved.add(item);
          }
        }
      }
    } catch {
      // Storage may be unavailable in private browsing contexts.
    }
    return saved;
  }

  function persistBookmarks() {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify([...bookmarks]));
    } catch {
      // Keep working with in-memory bookmarks when storage is unavailable.
    }
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (ch) => {
      switch (ch) {
        case "&":
          return "&amp;";
        case "<":
          return "&lt;";
        case ">":
          return "&gt;";
        case '"':
          return "&quot;";
        case "'":
          return "&#39;";
        default:
          return ch;
      }
    });
  }

  function shellQuote(value) {
    return `'${String(value ?? "").replace(/'/g, `'\\''`)}'`;
  }

  function safeHex(value, fallback) {
    return typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value.trim())
      ? value.trim()
      : fallback;
  }

  function safeHttpsUrl(value) {
    if (typeof value !== "string" || !value.trim()) return null;
    try {
      const parsed = new URL(value);
      return parsed.protocol === "https:" ? parsed.href : null;
    } catch {
      return null;
    }
  }

  function formatBytes(bytes) {
    if (typeof bytes !== "number" || !Number.isFinite(bytes) || bytes < 0) {
      return "Unknown";
    }
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
    if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MiB`;
    return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GiB`;
  }

  function evidenceLabel(item) {
    return Array.isArray(item.reports) && item.reports.length > 0
      ? "Community report"
      : "Author only";
  }

  function baseDisplay(item) {
    if (item.base_label) return item.base_label;
    return item.base_model?.model_id || item.base_model?.arch || "Unknown base";
  }

  function tapeSvg(item, index) {
    const title = String(item.name || "Cassette").slice(0, 22);
    const code = String(item.code || `F-${String(index + 1).padStart(2, "0")}`).slice(0, 8);
    const specialty = String(item.specialty || item.specialist_mode || "MOE")
      .toUpperCase()
      .slice(0, 18);
    const accent = safeHex(item.accent, "#79356e");
    const reel = (x) =>
      `<g transform="translate(${x} 97)"><circle r="24" fill="#181916"/><circle r="16" fill="#eee9db" stroke="#777" stroke-width="2"/><circle r="11" fill="#373731" stroke="#eee9db" stroke-width="6" stroke-dasharray="4 7.52"/></g>`;
    const holes = [87, 119, 201, 233]
      .map((x) => `<circle cx="${x}" cy="181" r="7" fill="#151512"/>`)
      .join("");
    const screws = [
      [9, 9],
      [311, 9],
      [9, 188],
      [311, 188],
      [160, 169],
    ]
      .map(
        ([x, y]) =>
          `<g transform="translate(${x} ${y})"><circle r="5" fill="#a8a79f"/><path stroke="#222" d="M-3 0H3M0 -3V3"/></g>`,
      )
      .join("");

    return `<svg aria-hidden="true" viewBox="0 0 320 202">
      <rect y="3" width="320" height="199" rx="12" fill="#151512"/>
      <rect x="2" y="1" width="316" height="195" rx="10" fill="#33342f" stroke="#111"/>
      <rect x="14" y="13" width="292" height="137" rx="9" fill="#faf3df"/>
      <path fill="${accent}" d="M14 60H306V132H14Z"/>
      <path stroke="#33342f" stroke-width="4" d="M14 111H306 M14 120H306"/>
      <text x="26" y="46" fill="#1a1b19" font-family="IBM Plex Sans, system-ui, sans-serif" font-size="25" font-weight="600" letter-spacing="-0.5">${escapeHtml(title)}</text>
      <text x="290" y="43" fill="#1a1b19" text-anchor="end" font-family="IBM Plex Mono, ui-monospace, monospace" font-size="14">${escapeHtml(code)}</text>
      <rect x="60" y="68" width="200" height="58" rx="27" fill="#363632" stroke="#191915" stroke-width="3"/>
      <rect x="122" y="81" width="76" height="32" rx="4" fill="#171714"/>
      <path d="M146 84Q151 97 146 110H181Q177 97 181 84" fill="#cac6b9"/>
      ${reel(91)}${reel(229)}
      <text x="24" y="145" fill="#1a1b19" font-family="IBM Plex Mono, ui-monospace, monospace" font-size="10">A  /  ${escapeHtml(specialty)}</text>
      <text x="290" y="145" fill="#1a1b19" text-anchor="end" font-size="12" font-weight="bold">fifi</text>
      <path d="M53 196L65 160H255L267 196Z" fill="#43433d" stroke="#191915" stroke-width="2"/>
      ${holes}${screws}
    </svg>`;
  }

  function populateSelect(id, placeholder, values) {
    const select = $(id);
    const current = select.value;
    select.innerHTML = "";
    select.add(new Option(placeholder, ""));
    for (const val of [...new Set(values.filter(Boolean))].sort()) {
      select.add(new Option(val, val));
    }
    if ([...select.options].some((o) => o.value === current)) {
      select.value = current;
    }
  }

  function populateFilters() {
    populateSelect(
      "filter-model",
      "All base models",
      catalog.map((item) => baseDisplay(item)),
    );
    populateSelect(
      "filter-skill",
      "All specialties",
      catalog.map((item) => item.specialty),
    );
  }

  function matchesFilters(item) {
    if (onlySaved && !bookmarks.has(item.slug)) return false;

    const query = $("query").value.trim().toLowerCase();
    if (query) {
      const haystack = [
        item.slug,
        item.name,
        item.author,
        item.version,
        item.specialty,
        item.specialist_mode,
        item.summary,
        baseDisplay(item),
        item.base_model?.model_id,
        item.base_model?.arch,
        ...(Array.isArray(item.tags) ? item.tags : []),
        ...(Array.isArray(item.capabilities) ? item.capabilities : []),
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      if (!haystack.includes(query)) return false;
    }

    const modelFilter = $("filter-model").value;
    if (modelFilter && modelFilter !== baseDisplay(item)) return false;

    const skillFilter = $("filter-skill").value;
    if (skillFilter && skillFilter !== item.specialty) return false;

    const evidenceFilter = $("filter-evidence").value;
    if (evidenceFilter && evidenceFilter !== evidenceLabel(item)) return false;

    const distFilter = $("filter-distribution").value;
    if (distFilter && distFilter !== item.distribution) return false;

    return true;
  }

  function render() {
    const controls = $("controls");
    const emptyCatalog = $("empty-catalog");
    const grid = $("grid");

    if (loadFailed) {
      controls.hidden = true;
      emptyCatalog.hidden = true;
      grid.innerHTML = "";
      return;
    }

    if (!loadedOnce) {
      controls.hidden = true;
      emptyCatalog.hidden = true;
      grid.innerHTML = "";
      return;
    }

    if (catalog.length === 0) {
      controls.hidden = true;
      grid.innerHTML = "";
      if (onlySaved && bookmarks.size > 0) {
        emptyCatalog.hidden = true;
        grid.innerHTML =
          '<div class="empty-filter"><p>None of your saved cassettes are currently present in the published catalog.</p><button type="button" class="outline" id="clear-saved-btn">Clear saved bookmarks</button></div>';
      } else {
        emptyCatalog.hidden = false;
      }
      return;
    }

    emptyCatalog.hidden = true;
    controls.hidden = false;

    const matches = catalog.filter(matchesFilters);
    const label = onlySaved ? "Saved" : "Explore";
    $("count").textContent = `${label} / ${matches.length} ${
      matches.length === 1 ? "result" : "results"
    }`;

    if (matches.length === 0) {
      const noMatchesMsg =
        onlySaved && bookmarks.size > 0
          ? "None of your saved cassettes match the current filters or remain in the catalog."
          : "No cassettes match the current filters. Reset filters or explore the full library.";
      grid.innerHTML = `<div class="empty-filter"><p>${noMatchesMsg}</p></div>`;
      return;
    }

    grid.innerHTML = matches
      .map((item, idx) => {
        const isSaved = bookmarks.has(item.slug);
        const isWithdrawn = item.status === "withdrawn";
        const distBadge =
          item.distribution === "reviewed_download" && !isWithdrawn
            ? '<span class="tag download">Reviewed download</span>'
            : '<span class="tag">Metadata only</span>';
        const withdrawnBadge = isWithdrawn
          ? '<span class="tag withdrawn">Withdrawn</span>'
          : "";
        return `<article class="${isWithdrawn ? "withdrawn" : ""}">
          <button type="button" class="face" data-open-slug="${escapeHtml(item.slug)}">
            <span class="art" data-bg="${escapeHtml(safeHex(item.bg, "#ead8e7"))}">${tapeSvg(item, idx)}</span>
            <span class="info">
              <span class="row">
                <span class="title">${escapeHtml(item.name)}</span>
                <span class="tag">${escapeHtml(item.specialty || item.specialist_mode)}</span>
              </span>
              <span class="meta">@${escapeHtml(item.author)} · v${escapeHtml(item.version)}</span>
              <span class="row rule">
                <span>${escapeHtml(baseDisplay(item))}</span>
                <span aria-hidden="true">↗</span>
              </span>
              <span class="badges">
                <span class="tag">${escapeHtml(evidenceLabel(item))}</span>
                ${distBadge}
                ${withdrawnBadge}
              </span>
            </span>
          </button>
          <button type="button" class="save" data-save-slug="${escapeHtml(item.slug)}" aria-label="${isSaved ? "Remove bookmark for" : "Save"} ${escapeHtml(item.name)}" aria-pressed="${isSaved}">
            <svg width="17" height="17" viewBox="0 0 20 20" stroke="currentColor" stroke-width="1.7" fill="none" aria-hidden="true">
              <path d="M4 2H16V18L10 14L4 18Z"/>
            </svg>
          </button>
        </article>`;
      })
      .join("");

    for (const art of grid.querySelectorAll(".art[data-bg]")) {
      art.style.setProperty("--bg", safeHex(art.dataset.bg, "#ead8e7"));
    }
  }

  function setTab(saved) {
    onlySaved = saved;
    $("browse-tab").setAttribute("aria-pressed", String(!saved));
    $("saved-tab").setAttribute("aria-pressed", String(saved));
    $("browse-tab").classList.toggle("active", !saved);
    $("saved-tab").classList.toggle("active", saved);
    resetFilters();
  }

  function resetFilters() {
    for (const id of [
      "query",
      "filter-model",
      "filter-skill",
      "filter-evidence",
      "filter-distribution",
    ]) {
      $(id).value = "";
    }
    render();
  }

  function openDialog(eyebrow, html) {
    $("dialog-eyebrow").textContent = eyebrow;
    const body = $("modal-body");
    body.innerHTML = html;
    const heading = body.querySelector("h2");
    if (heading) heading.id = "dialog-title";
    const modal = $("modal");
    if (!modal.open) modal.showModal();
    modal.scrollTop = 0;
  }

  const localSafetyChecks = `<h3>Before trying a cassette locally</h3>
    <p>Confirm the base model, quantization, and shard layout match your local GGUF files. Verify release digests and original expert weights locally before modifying anything, and keep a clean copy of the base model.</p>
    <p>Live switching is off by default in fifi. Only the operator can switch cassettes, and a switch applies to everyone on that worker.</p>`;

  function renderReportsSection(reports) {
    if (!Array.isArray(reports) || reports.length === 0) {
      return "<p>Author description only. No independent community reports yet.</p>";
    }
    return reports
      .map((report) => {
        const verdict = ["reproduced", "contradicted", "inconclusive"].includes(report.verdict)
          ? report.verdict
          : "inconclusive";
        const meta = [
          report.reviewer ? `@${report.reviewer}` : "unknown reviewer",
          report.fifi_rev ? `fifi ${report.fifi_rev}` : null,
          report.backend || null,
          report.device || null,
          report.base_build ? `base ${report.base_build}` : null,
        ]
          .filter(Boolean)
          .join(" · ");
        return `<div class="report-card">
          <div class="row">
            <span class="status-pill ${verdict}">${escapeHtml(verdict)}</span>
            <span class="meta">${escapeHtml(meta)}</span>
          </div>
          <p>${escapeHtml(report.summary)}</p>
          ${
            report.regressions
              ? `<p><strong>Regressions / notes:</strong> ${escapeHtml(report.regressions)}</p>`
              : ""
          }
        </div>`;
      })
      .join("");
  }

  function openReleaseDetails(slug) {
    const item = catalog.find((entry) => entry.slug === slug);
    if (!item) return;

    const isWithdrawn = item.status === "withdrawn";
    const base = item.base_model || {};
    const evalData = item.evaluation || {};
    const limitations = Array.isArray(evalData.limitations) ? evalData.limitations : [];
    const datasets = Array.isArray(item.datasets) ? item.datasets : [];
    const licenseFlags = Array.isArray(item.license_flags) ? item.license_flags : [];
    const tensors = Array.isArray(item.modified_tensors) ? item.modified_tensors : [];
    const downloadHref = !isWithdrawn ? safeHttpsUrl(item.download_url) : null;
    const manifestArg = shellQuote(item.manifest_file || "manifest.json");
    const cmdText = [
      `python3 scripts/moe_cassette.py validate-card card.json --manifest ${manifestArg}`,
      `python3 scripts/moe_cassette.py verify /path/to/base.gguf ${manifestArg}`,
    ].join("\n");

    const withdrawnNotice = isWithdrawn
      ? `<div class="notice warning"><div><strong>Withdrawn release.</strong><p>${escapeHtml(item.withdrawn_reason || "This release has been withdrawn by its maintainer.")}</p></div></div>`
      : "";

    const distributionHtml =
      item.distribution === "reviewed_download" && downloadHref
        ? `<p>Reviewed download available after redistribution review.</p><a class="solid download-btn" href="${escapeHtml(downloadHref)}" rel="noopener noreferrer">Download reviewed bundle ↗</a>`
        : "<p>Metadata only. No downloadable weight files are hosted here. Redistribution of both original and replacement slices requires explicit review.</p>";

    const datasetsHtml = datasets
      .map(
        (ds) =>
          `<li><strong>${escapeHtml(ds.name)}</strong> — ${escapeHtml(ds.source)} (${escapeHtml(ds.license)})${ds.split_notes ? ` · ${escapeHtml(ds.split_notes)}` : ""}</li>`,
      )
      .join("");

    openDialog(
      `fifi / ${item.slug}`,
      `<h2>${escapeHtml(item.name)}</h2>
      <small>@${escapeHtml(item.author)} · v${escapeHtml(item.version)} · ${escapeHtml(item.specialty || item.specialist_mode)}</small>
      ${withdrawnNotice}
      <p>${escapeHtml(item.summary)}</p>

      <h3>Compatibility &amp; declared base</h3>
      <table class="kv-table">
        <tr><th>Model</th><td>${escapeHtml(baseDisplay(item))}</td></tr>
        <tr><th>model_id</th><td>${escapeHtml(base.model_id || "Unknown")}</td></tr>
        <tr><th>Architecture</th><td>${escapeHtml(base.arch || "Unknown")}</td></tr>
        <tr><th>Experts / blocks</th><td>${escapeHtml(base.expert_count ?? "Unknown")} experts · ${escapeHtml(base.block_count ?? "Unknown")} blocks</td></tr>
        <tr><th>Source file size</th><td>${escapeHtml(formatBytes(base.source_file_size))} (${escapeHtml(base.source_file_size ?? "unknown")} bytes)</td></tr>
        <tr><th>Base revision</th><td>${escapeHtml(item.base_revision || "Unknown")}</td></tr>
        <tr><th>Quantization</th><td>${escapeHtml(item.quantization || "Unknown")}</td></tr>
        <tr><th>Shard layout</th><td>${escapeHtml(item.shard_layout || "Unknown")}</td></tr>
      </table>

      <h3>Bundle provenance</h3>
      <table class="kv-table">
        <tr><th>Patch size</th><td>${escapeHtml(formatBytes(item.patch_bytes))}</td></tr>
        <tr><th>Modified tensors</th><td>${escapeHtml(tensors.length > 0 ? tensors.join(", ") : "None listed")}</td></tr>
        <tr><th>Manifest SHA-256</th><td><code>${escapeHtml(item.manifest_sha256 || "Unknown")}</code></td></tr>
        <tr><th>Payload SHA-256</th><td><code>${escapeHtml(item.payload_sha256 || "Unknown")}</code></td></tr>
        <tr><th>License flags</th><td>${escapeHtml(licenseFlags.length > 0 ? licenseFlags.join(", ") : "None flagged")}</td></tr>
      </table>

      <h3>Datasets</h3>
      <ul>${datasetsHtml || "<li>None listed.</li>"}</ul>

      <h3>Evaluation &amp; limitations</h3>
      ${
        limitations.length > 0
          ? `<ul>${limitations.map((lim) => `<li>${escapeHtml(lim)}</li>`).join("")}</ul>`
          : "<p>No limitations recorded in card metadata.</p>"
      }

      <h3>Community reports</h3>
      ${renderReportsSection(item.reports)}

      <h3>Distribution</h3>
      ${distributionHtml}

      <h3>Verify locally</h3>
      <div class="cmd-block">
        <pre id="release-cmd">${escapeHtml(cmdText)}</pre>
        <button type="button" class="copy-btn" data-copy-target="release-cmd">Copy commands</button>
      </div>
      ${localSafetyChecks}`,
    );
  }

  function openGuide() {
    openDialog(
      "fifi / guide",
      `<h2>Using a cassette</h2>
      <p>A cassette replaces selected mixture-of-experts weight slices. You supply the base model and keep the original intact.</p>
      <h3>Choose and check a release</h3>
      <p>Compare the exact base model revision, quantization, and shard layout. Inspect license flags, datasets, limitations, and independent reports before trusting a release.</p>
      <h3>Create and validate a card</h3>
      <p>Package diffs locally with <code>scripts/moe_cassette.py make-patch --card-out card.json</code>, then verify metadata with <code>validate-card card.json --metadata-only</code> or against full files by supplying <code>--manifest</code>.</p>
      <h3>Verify states before and after</h3>
      <p><code>verify</code> reports <code>original</code> or <code>patched</code>. Only <code>original</code> confirms the expected pre-apply state on a clean base model. Test on a disposable copy first.</p>
      ${localSafetyChecks}`,
    );
  }

  function detectLicenseFlags(licenses) {
    const flags = new Set();
    for (const raw of licenses) {
      const upper = String(raw).toUpperCase();
      const normalized = upper.replace(/[\s_/+]+/g, "-");
      const tokens = normalized.split("-").filter(Boolean);
      if (
        tokens.includes("NC") ||
        normalized.includes("NONCOMMERCIAL") ||
        normalized.includes("NON-COMMERCIAL")
      ) {
        flags.add("non_commercial");
      }
      if (
        tokens.includes("SA") ||
        normalized.includes("SHAREALIKE") ||
        normalized.includes("SHARE-ALIKE")
      ) {
        flags.add("share_alike");
      }
      if (tokens.some((tok) => /^(?:A|L)?GPL(?:V?\d.*)?$/.test(tok))) {
        flags.add("copyleft");
      }
    }
    return [...flags].sort();
  }

  function isSingleFilename(name) {
    return (
      typeof name === "string" &&
      name.length > 0 &&
      name !== "." &&
      name !== ".." &&
      !name.includes("\0") &&
      !name.includes("/") &&
      !name.includes("\\")
    );
  }

  function isPlainObject(value) {
    return Boolean(value) && typeof value === "object" && !Array.isArray(value);
  }

  function validateCardMetadata(card) {
    const errors = [];
    if (!isPlainObject(card)) {
      return ["Root value must be a JSON object."];
    }
    if (card.card_schema !== 1) {
      errors.push(`Unsupported card_schema (${JSON.stringify(card.card_schema)}); expected 1.`);
    }
    for (const key of REQUIRED_CARD_STRINGS) {
      if (typeof card[key] !== "string" || !card[key].trim()) {
        errors.push(`Missing non-empty string field "${key}".`);
      }
    }
    if (typeof card.manifest_file === "string" && !isSingleFilename(card.manifest_file)) {
      errors.push('"manifest_file" must be a single filename with no directory separators.');
    }
    if (typeof card.payload_file === "string" && !isSingleFilename(card.payload_file)) {
      errors.push('"payload_file" must be a single filename with no directory separators.');
    }
    for (const key of REQUIRED_CARD_LISTS) {
      if (!Array.isArray(card[key])) {
        errors.push(`Field "${key}" must be a list.`);
      }
    }
    if (!isPlainObject(card.base_model)) {
      errors.push('Field "base_model" must be an object.');
    } else {
      for (const key of REQUIRED_BASE_KEYS) {
        if (!Object.hasOwn(card.base_model, key)) {
          errors.push(`"base_model" is missing "${key}".`);
        }
      }
    }
    for (const key of REQUIRED_CARD_OBJECTS) {
      if (!isPlainObject(card[key])) {
        errors.push(`Field "${key}" must be an object.`);
      }
    }
    if (isPlainObject(card.qualification) && card.qualification.worker_mode !== "worker_wide") {
      errors.push('"qualification.worker_mode" must be "worker_wide".');
    }

    const licenses = [];
    if (!Array.isArray(card.datasets) || card.datasets.length === 0) {
      errors.push('Field "datasets" must list at least one dataset provenance entry.');
    } else {
      card.datasets.forEach((ds, index) => {
        if (!isPlainObject(ds)) {
          errors.push(`datasets[${index}] must be an object.`);
          return;
        }
        for (const key of ["name", "source", "license"]) {
          if (typeof ds[key] !== "string" || !ds[key].trim()) {
            errors.push(`datasets[${index}].${key} must be a non-empty string.`);
          }
        }
        if (typeof ds.license === "string") {
          licenses.push(ds.license);
        }
      });
    }

    if (Array.isArray(card.license_flags)) {
      const expected = detectLicenseFlags(licenses);
      const actual = new Set(card.license_flags);
      const missing = expected.filter((flag) => !actual.has(flag));
      if (missing.length > 0) {
        errors.push(`Missing required license_flags: ${missing.join(", ")}.`);
      }
    }

    return errors;
  }

  function renderCardPreviewResult(card) {
    const base = card.base_model;
    const previewItem = {
      name: card.name,
      code: `v${card.version}`.slice(0, 8),
      specialty: card.specialist_mode,
      accent: "#783573",
      bg: "#ead8e7",
    };
    const limitations = Array.isArray(card.evaluation?.limitations)
      ? card.evaluation.limitations
      : [];
    const datasets = Array.isArray(card.datasets) ? card.datasets : [];

    return `<p><strong>Valid v1 card metadata</strong> (bundle files and digests were not checked in the browser).</p>
      <div class="art compact">${tapeSvg(previewItem, 0)}</div>
      <table class="kv-table">
        <tr><th>Name / version</th><td>${escapeHtml(card.name)} · v${escapeHtml(card.version)}</td></tr>
        <tr><th>Specialist mode</th><td>${escapeHtml(card.specialist_mode)}</td></tr>
        <tr><th>Capabilities</th><td>${escapeHtml(card.capabilities.join(", ") || "None listed")}</td></tr>
        <tr><th>Base model</th><td>${escapeHtml(base.model_id || "—")} (${escapeHtml(base.arch)}) · ${escapeHtml(base.expert_count)} experts · ${escapeHtml(base.block_count)} blocks</td></tr>
        <tr><th>Source size</th><td>${escapeHtml(formatBytes(base.source_file_size))} (${escapeHtml(base.source_file_size)} bytes)</td></tr>
        <tr><th>Patch size</th><td>${escapeHtml(formatBytes(card.patch_bytes))}</td></tr>
        <tr><th>Modified tensors</th><td>${escapeHtml(card.modified_tensors.join(", ") || "None listed")}</td></tr>
        <tr><th>Manifest</th><td><code>${escapeHtml(card.manifest_file)}</code><br><code>${escapeHtml(card.manifest_sha256)}</code></td></tr>
        <tr><th>Payload</th><td><code>${escapeHtml(card.payload_file)}</code><br><code>${escapeHtml(card.payload_sha256)}</code></td></tr>
        <tr><th>Datasets</th><td>${escapeHtml(datasets.map((d) => `${d.name} (${d.license})`).join(", "))}</td></tr>
        <tr><th>License flags</th><td>${escapeHtml(card.license_flags.join(", ") || "None flagged")}</td></tr>
        <tr><th>Training</th><td>${escapeHtml(card.training.method || "Unspecified")}</td></tr>
        <tr><th>Qualification</th><td>worker_mode=${escapeHtml(card.qualification.worker_mode)} · concurrent_qualified=${escapeHtml(String(Boolean(card.qualification.concurrent_qualified)))}</td></tr>
        <tr><th>Limitations</th><td>${escapeHtml(limitations.join("; ") || "None listed")}</td></tr>
      </table>`;
  }

  async function handleCardFile(file) {
    const out = $("preview-output");
    if (!out) return;
    out.innerHTML = "";
    if (!file) return;

    if (file.size > MAX_CARD_BYTES) {
      out.innerHTML =
        '<p><strong>Validation failed:</strong> file exceeds the 1 MiB card preview limit.</p>';
      return;
    }

    let parsed;
    try {
      parsed = JSON.parse(await file.text());
    } catch {
      out.innerHTML =
        '<p><strong>Validation failed:</strong> selected file is not valid UTF-8 JSON.</p>';
      return;
    }

    const errors = validateCardMetadata(parsed);
    if (errors.length > 0) {
      out.innerHTML = `<p><strong>Validation failed (${errors.length} ${
        errors.length === 1 ? "issue" : "issues"
      }):</strong></p><ul class="validation-list">${errors
        .map((err) => `<li>${escapeHtml(err)}</li>`)
        .join("")}</ul>`;
      return;
    }

    out.innerHTML = renderCardPreviewResult(parsed);
  }

  function openPreviewModal() {
    openDialog(
      "fifi / card inspector",
      `<h2>Preview a card</h2>
      <p>Validate a v1 <code>card.json</code> locally in your browser. Nothing is uploaded.</p>
      <div class="dropzone" id="card-dropzone">
        <label for="card-file">Choose or drop card.json (max 1 MiB)</label>
        <input id="card-file" type="file" accept=".json,application/json">
      </div>
      <div id="preview-output" role="status" aria-live="polite"></div>
      <h3>Before publishing a release</h3>
      <ol>
        <li>Verify digests against the manifest and payload locally with <code>scripts/moe_cassette.py validate-card</code>.</li>
        <li>Document the exact base build, training datasets, limitations, and paired evaluation results.</li>
        <li>Confirm redistribution rights for both original and replacement weight slices before linking any binary bundle.</li>
      </ol>`,
    );

    const input = $("card-file");
    const zone = $("card-dropzone");
    input.addEventListener("change", () => handleCardFile(input.files[0]));
    zone.addEventListener("dragover", (event) => {
      event.preventDefault();
      zone.classList.add("dragover");
    });
    zone.addEventListener("dragleave", () => zone.classList.remove("dragover"));
    zone.addEventListener("drop", (event) => {
      event.preventDefault();
      zone.classList.remove("dragover");
      const file = event.dataTransfer?.files?.[0];
      if (file) handleCardFile(file);
    });
  }

  async function loadCatalog() {
    loadFailed = false;
    $("load-error").hidden = true;
    try {
      const response = await fetch(CATALOG_URL, { cache: "no-cache" });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      const data = await response.json();
      if (!isPlainObject(data) || data.schema !== 1 || !Array.isArray(data.cassettes)) {
        throw new Error("Invalid catalog.json schema");
      }
      catalog = data.cassettes;
      loadedOnce = true;
      populateFilters();
      render();
    } catch (error) {
      loadFailed = true;
      loadedOnce = false;
      $("load-error-detail").textContent = `Error reading catalog.json (${
        error instanceof Error ? error.message : "unknown error"
      }).`;
      $("load-error").hidden = false;
      render();
    }
  }

  $("browse-tab").addEventListener("click", () => setTab(false));
  $("saved-tab").addEventListener("click", () => setTab(true));
  $("guide-btn").addEventListener("click", openGuide);
  $("empty-guide-btn").addEventListener("click", openGuide);
  $("preview-btn").addEventListener("click", openPreviewModal);
  $("empty-preview-btn").addEventListener("click", openPreviewModal);
  $("clear-btn").addEventListener("click", resetFilters);
  $("retry-btn").addEventListener("click", loadCatalog);
  $("modal-close").addEventListener("click", () => $("modal").close());

  for (const id of [
    "query",
    "filter-model",
    "filter-skill",
    "filter-evidence",
    "filter-distribution",
  ]) {
    $(id).addEventListener("input", render);
  }

  $("grid").addEventListener("click", (event) => {
    const clearSaved = event.target.closest("#clear-saved-btn");
    if (clearSaved) {
      bookmarks.clear();
      persistBookmarks();
      render();
      return;
    }

    const saveBtn = event.target.closest("[data-save-slug]");
    if (saveBtn) {
      const slug = saveBtn.dataset.saveSlug;
      if (bookmarks.has(slug)) bookmarks.delete(slug);
      else bookmarks.add(slug);
      persistBookmarks();
      render();
      const restored = [...$("grid").querySelectorAll("[data-save-slug]")].find(
        (btn) => btn.dataset.saveSlug === slug,
      );
      if (restored) restored.focus();
      return;
    }

    const openBtn = event.target.closest("[data-open-slug]");
    if (openBtn) {
      openReleaseDetails(openBtn.dataset.openSlug);
    }
  });

  $("modal-body").addEventListener("click", async (event) => {
    const copyBtn = event.target.closest("[data-copy-target]");
    if (!copyBtn) return;
    const target = $(copyBtn.dataset.copyTarget);
    if (!target) return;
    try {
      await navigator.clipboard.writeText(target.textContent);
      copyBtn.textContent = "Copied";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(target);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      copyBtn.textContent = "Selected · copy manually";
    }
  });

  loadCatalog();
})();
