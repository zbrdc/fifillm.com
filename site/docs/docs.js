(() => {
  const sidebar = document.getElementById("docs-sidebar");
  const navToggle = document.querySelector("[data-docs-nav-toggle]");
  const backdrop = document.querySelector("[data-docs-backdrop]");

  function setDrawerOpen(open) {
    if (!sidebar || !navToggle || !backdrop) return;
    sidebar.classList.toggle("open", open);
    navToggle.setAttribute("aria-expanded", String(open));
    backdrop.hidden = !open;
  }

  if (navToggle && sidebar && backdrop) {
    navToggle.addEventListener("click", () => {
      setDrawerOpen(!sidebar.classList.contains("open"));
    });
    backdrop.addEventListener("click", () => setDrawerOpen(false));
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && sidebar.classList.contains("open")) {
        setDrawerOpen(false);
      }
    });
  }

  // Copy buttons on every code block.
  for (const wrapper of document.querySelectorAll(".docs-code-block")) {
    const codeEl = wrapper.querySelector("code");
    if (!codeEl) continue;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "docs-copy-btn";
    btn.textContent = "Copy";
    btn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(codeEl.innerText);
        btn.textContent = "Copied";
        window.setTimeout(() => {
          btn.textContent = "Copy";
        }, 1500);
      } catch {
        btn.textContent = "Failed";
      }
    });
    wrapper.appendChild(btn);
  }

  // Instant sidebar search across all docs pages and OpenAPI endpoints.
  const searchInput = document.querySelector("[data-docs-search]");
  const resultsBox = document.getElementById("docs-search-results");
  let indexPromise = null;

  function loadSearchIndex() {
    if (!indexPromise) {
      indexPromise = fetch("/docs/search-index.json")
        .then((res) => (res.ok ? res.json() : []))
        .catch(() => []);
    }
    return indexPromise;
  }

  function renderSearchResults(items, query) {
    if (!resultsBox) return;
    const q = query.trim().toLowerCase();
    if (!q) {
      resultsBox.hidden = true;
      resultsBox.replaceChildren();
      return;
    }
    const tokens = q.split(/\s+/).filter(Boolean);
    const scored = [];
    for (const item of items) {
      const title = String(item.title || "");
      const section = String(item.section || "");
      const excerpt = String(item.excerpt || "");
      const headings = String(item.headings || "");
      const hay = `${title} ${section} ${excerpt} ${headings}`.toLowerCase();
      if (!tokens.every((t) => hay.includes(t))) continue;
      let score = 0;
      const tLow = title.toLowerCase();
      if (tLow.includes(q)) score += 10;
      if (tokens.every((t) => tLow.includes(t))) score += 5;
      if (headings.toLowerCase().includes(q)) score += 3;
      scored.push({ item, score });
    }
    scored.sort((a, b) => b.score - a.score);
    resultsBox.replaceChildren();
    if (scored.length === 0) {
      const empty = document.createElement("div");
      empty.className = "docs-search-empty";
      empty.textContent = "No matching pages or endpoints.";
      resultsBox.appendChild(empty);
    } else {
      for (const { item } of scored.slice(0, 12)) {
        const link = document.createElement("a");
        link.className = "docs-search-item";
        link.href = item.url;
        const strong = document.createElement("strong");
        strong.textContent = item.title;
        const small = document.createElement("small");
        small.textContent = item.section;
        const span = document.createElement("span");
        span.textContent = item.excerpt;
        link.append(strong, small, span);
        link.addEventListener("click", () => {
          resultsBox.hidden = true;
          setDrawerOpen(false);
        });
        resultsBox.appendChild(link);
      }
    }
    resultsBox.hidden = false;
  }

  if (searchInput && resultsBox) {
    searchInput.addEventListener("focus", () => {
      void loadSearchIndex();
    });
    searchInput.addEventListener("input", async () => {
      const items = await loadSearchIndex();
      renderSearchResults(items, searchInput.value);
    });
    document.addEventListener("click", (event) => {
      if (!resultsBox.contains(event.target) && event.target !== searchInput) {
        resultsBox.hidden = true;
      }
    });
    document.addEventListener("keydown", (event) => {
      if (
        event.key === "/" &&
        document.activeElement &&
        !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)
      ) {
        event.preventDefault();
        searchInput.focus();
      } else if (event.key === "Escape" && !resultsBox.hidden) {
        resultsBox.hidden = true;
        searchInput.blur();
      }
    });
  }

  // OpenAPI Reference interactive filtering & hash deep-link opening.
  const apiFilter = document.querySelector("[data-api-filter]");
  const apiCount = document.getElementById("api-count");
  const opCards = Array.from(document.querySelectorAll("[data-api-op]"));
  const schemaCards = Array.from(document.querySelectorAll("[data-api-schema]"));
  const groupSections = Array.from(document.querySelectorAll("[data-api-group-section]"));

  let selectedMethod = "all";
  let selectedGroup = "all";

  function applyApiFilters() {
    if (!opCards.length) return;
    const q = (apiFilter ? apiFilter.value : "").trim().toLowerCase();
    const tokens = q ? q.split(/\s+/).filter(Boolean) : [];
    let visible = 0;

    for (const card of opCards) {
      const mOk = selectedMethod === "all" || card.dataset.method === selectedMethod;
      const gOk = selectedGroup === "all" || card.dataset.group === selectedGroup;
      const hay = card.dataset.search || "";
      const qOk = tokens.every((t) => hay.includes(t));
      const show = mOk && gOk && qOk;
      card.hidden = !show;
      if (show) visible += 1;
    }

    for (const section of groupSections) {
      const anyVisible = Array.from(section.querySelectorAll("[data-api-op]")).some((el) => !el.hidden);
      section.hidden = !anyVisible;
    }

    if (apiCount) {
      apiCount.textContent = `Showing ${visible} of ${opCards.length} operations`;
    }

    for (const sc of schemaCards) {
      const hay = sc.dataset.search || "";
      sc.hidden = tokens.length > 0 && !tokens.every((t) => hay.includes(t));
    }
  }

  function openHashTarget() {
    const hash = window.location.hash.slice(1);
    if (!hash) return;
    const target = document.getElementById(hash);
    if (target && target.tagName === "DETAILS") {
      target.open = true;
      target.hidden = false;
      target.scrollIntoView({ behavior: "instant", block: "start" });
    }
  }

  if (apiFilter) {
    apiFilter.addEventListener("input", applyApiFilters);
  }

  for (const btn of document.querySelectorAll("[data-api-method]")) {
    btn.addEventListener("click", () => {
      selectedMethod = btn.dataset.apiMethod || "all";
      for (const other of document.querySelectorAll("[data-api-method]")) {
        const active = other === btn;
        other.classList.toggle("active", active);
        other.setAttribute("aria-pressed", String(active));
      }
      applyApiFilters();
    });
  }

  for (const btn of document.querySelectorAll("[data-api-group]")) {
    btn.addEventListener("click", () => {
      selectedGroup = btn.dataset.apiGroup || "all";
      for (const other of document.querySelectorAll("[data-api-group]")) {
        const active = other === btn;
        other.classList.toggle("active", active);
        other.setAttribute("aria-pressed", String(active));
      }
      applyApiFilters();
    });
  }

  const expandBtn = document.querySelector("[data-api-expand-all]");
  const collapseBtn = document.querySelector("[data-api-collapse-all]");
  if (expandBtn) {
    expandBtn.addEventListener("click", () => {
      for (const card of opCards) {
        if (!card.hidden) card.open = true;
      }
    });
  }
  if (collapseBtn) {
    collapseBtn.addEventListener("click", () => {
      for (const card of opCards) card.open = false;
    });
  }

  if (opCards.length || schemaCards.length) {
    openHashTarget();
    window.addEventListener("hashchange", openHashTarget);
  }
})();
