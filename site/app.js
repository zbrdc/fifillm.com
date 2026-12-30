(() => {
  const code = document.querySelector("#code");
  const copy = document.querySelector("#copy");
  const hardware = document.querySelector("#hardware");
  const chat = document.querySelector("#chat");
  const platforms = document.querySelectorAll("#platforms button");
  const entries = document.querySelectorAll("#models [data-host]");
  const descriptions = document.querySelectorAll(
    "#models td[data-apple], #models td[data-nvidia]",
  );

  const builds = {
    apple: [
      " --features native-metal,native-mlx",
      "For this Mac build, install Xcode, its command line tools and CMake. The first build downloads MLX sources.",
    ],
    nvidia: [
      " --features native-cuda",
      "On Linux, install the NVIDIA driver and CUDA toolkit first.",
    ],
    vulkan: [
      " --features native-vulkan",
      "Opt-in Vulkan 1.3 backend (requires glslangValidator) for dense GGUF models such as Qwen, Llama, and Mistral on NVIDIA, AMD RADV, and Mesa GPUs.",
    ],
    cpu: [
      "",
      "The CPU build can run the test engine or Inkling 2 Mini with a configuration file.",
    ],
  };

  function showBuild(host) {
    const [flags, note] = builds[host];
    document.querySelector("#cpuExample").hidden = host !== "cpu";
    document.querySelector("#gpuExample").hidden = host === "cpu";
    for (const button of platforms) {
      button.setAttribute("aria-pressed", String(button.dataset.host === host));
    }
    const build =
      "git clone https://github.com/zbrdc/fifi.git\ncd fifi/engine\ncargo build --locked --release --bin fifisrv" +
      flags;
    code.textContent =
      build + (chat.checked ? "\ncd ../web\nnpm ci\nnpm run build\ncd ../engine" : "");
    document.querySelector("#requirements").textContent =
      note + (chat.checked ? " Browser chat also needs Node.js 20 or later and npm." : "");
    copy.textContent = "Copy commands";
  }

  function filterGuides() {
    const host = hardware.value;
    for (const entry of entries) {
      entry.hidden = host !== "all" && !entry.dataset.host.split(" ").includes(host);
    }
    for (const cell of descriptions) {
      cell.textContent = cell.dataset[host] || cell.dataset.all;
    }
    if (host !== "all") {
      showBuild(host);
    }
  }

  for (const cell of descriptions) {
    cell.dataset.all = cell.textContent;
  }

  hardware.addEventListener("change", filterGuides);

  for (const button of platforms) {
    button.addEventListener("click", () => {
      if (hardware.value !== "all") {
        hardware.value = button.dataset.host;
        filterGuides();
      } else {
        showBuild(button.dataset.host);
      }
    });
  }

  chat.addEventListener("change", () => {
    const active = document.querySelector('#platforms [aria-pressed="true"]');
    showBuild(active ? active.dataset.host : "apple");
  });

  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(code.textContent);
      copy.textContent = "Copied";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      copy.textContent = "Selected · copy manually";
    }
  });

  showBuild("apple");
  filterGuides();
})();
