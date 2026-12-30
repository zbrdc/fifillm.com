(() => {
  const STORAGE_KEY = "fifi.theme.v1";
  const root = document.documentElement;
  const media =
    typeof window.matchMedia === "function"
      ? window.matchMedia("(prefers-color-scheme: dark)")
      : null;

  function readSavedTheme() {
    try {
      const value = window.localStorage.getItem(STORAGE_KEY);
      return value === "dark" || value === "light" ? value : null;
    } catch {
      return null;
    }
  }

  function saveTheme(theme) {
    try {
      window.localStorage.setItem(STORAGE_KEY, theme);
    } catch {
      // Storage may be unavailable in private browsing contexts.
    }
  }

  function applySavedTheme(saved) {
    if (saved === "dark" || saved === "light") {
      root.dataset.theme = saved;
    } else {
      delete root.dataset.theme;
    }
  }

  function effectiveTheme() {
    if (root.dataset.theme === "dark" || root.dataset.theme === "light") {
      return root.dataset.theme;
    }
    return media && media.matches ? "dark" : "light";
  }

  function syncButtons() {
    const isDark = effectiveTheme() === "dark";
    const label = isDark ? "Switch to light mode" : "Switch to dark mode";
    for (const button of document.querySelectorAll("[data-theme-toggle]")) {
      button.setAttribute("aria-pressed", String(isDark));
      button.setAttribute("aria-label", label);
      button.setAttribute("title", label);
    }
  }

  applySavedTheme(readSavedTheme());

  function init() {
    syncButtons();
    for (const button of document.querySelectorAll("[data-theme-toggle]")) {
      button.addEventListener("click", () => {
        const next = effectiveTheme() === "dark" ? "light" : "dark";
        root.dataset.theme = next;
        saveTheme(next);
        syncButtons();
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }

  if (media) {
    const onSchemeChange = () => {
      if (!readSavedTheme()) {
        syncButtons();
      }
    };
    if (typeof media.addEventListener === "function") {
      media.addEventListener("change", onSchemeChange);
    } else if (typeof media.addListener === "function") {
      media.addListener(onSchemeChange);
    }
  }

  window.addEventListener("storage", (event) => {
    if (event.key === STORAGE_KEY || event.key === null) {
      applySavedTheme(readSavedTheme());
      syncButtons();
    }
  });
})();
