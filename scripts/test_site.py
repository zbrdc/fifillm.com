#!/usr/bin/env python3
"""Unit and Playwright E2E tests for fifillm.com (all fixtures live in temp dirs)."""

from __future__ import annotations

import functools
import http.server
import json
import shutil
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cassette_ctl  # noqa: E402

PROD_CSP = (
    "default-src 'self'; script-src 'self' https://www.googletagmanager.com; "
    "style-src 'self'; img-src 'self' https://*.google-analytics.com https://*.googletagmanager.com; "
    "connect-src 'self' https://analytics.google.com https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com https://huggingface.co; "
    "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
GA_MEASUREMENT_ID = "G-M5EQJ1ZFLM"

ALL_ROUTES = (
    ("/", "https://fifillm.com/"),
    ("/docs/", "https://fifillm.com/docs/"),
    ("/docs/getting-started/", "https://fifillm.com/docs/getting-started/"),
    ("/docs/api/", "https://fifillm.com/docs/api/"),
    ("/docs/reference/http-api/", "https://fifillm.com/docs/reference/http-api/"),
    ("/docs/reference/configuration/", "https://fifillm.com/docs/reference/configuration/"),
    ("/docs/reference/environment/", "https://fifillm.com/docs/reference/environment/"),
    ("/docs/reference/models/", "https://fifillm.com/docs/reference/models/"),
    ("/docs/how-to/serve-a-model/", "https://fifillm.com/docs/how-to/serve-a-model/"),
    ("/docs/how-to/clients/", "https://fifillm.com/docs/how-to/clients/"),
    ("/docs/how-to/web-ui/", "https://fifillm.com/docs/how-to/web-ui/"),
    ("/docs/how-to/diagnostics/", "https://fifillm.com/docs/how-to/diagnostics/"),
    ("/docs/how-to/single-gpu-residency/", "https://fifillm.com/docs/how-to/single-gpu-residency/"),
    ("/docs/how-to/qwen36/", "https://fifillm.com/docs/how-to/qwen36/"),
    ("/docs/how-to/nemotron/", "https://fifillm.com/docs/how-to/nemotron/"),
    ("/docs/how-to/flint/", "https://fifillm.com/docs/how-to/flint/"),
    ("/docs/how-to/inkling/", "https://fifillm.com/docs/how-to/inkling/"),
    ("/docs/how-to/inkling-loop/", "https://fifillm.com/docs/how-to/inkling-loop/"),
    ("/docs/explanation/architecture/", "https://fifillm.com/docs/explanation/architecture/"),
    ("/docs/explanation/memory/", "https://fifillm.com/docs/explanation/memory/"),
    ("/docs/explanation/prefix-reuse/", "https://fifillm.com/docs/explanation/prefix-reuse/"),
    ("/docs/explanation/benchmarks/", "https://fifillm.com/docs/explanation/benchmarks/"),
    ("/docs/explanation/kld-vs-llamacpp/", "https://fifillm.com/docs/explanation/kld-vs-llamacpp/"),
    ("/docs/explanation/status/", "https://fifillm.com/docs/explanation/status/"),
    ("/tools/", "https://fifillm.com/tools/"),
    ("/tools/vram-calculator/", "https://fifillm.com/tools/vram-calculator/"),
    ("/tools/gguf-inspector/", "https://fifillm.com/tools/gguf-inspector/"),
    ("/tools/tokens-per-second/", "https://fifillm.com/tools/tokens-per-second/"),
    ("/guides/", "https://fifillm.com/guides/"),
    ("/guides/cuda-oom-and-vram/", "https://fifillm.com/guides/cuda-oom-and-vram/"),
    ("/guides/kv-cache-and-prefix-reuse/", "https://fifillm.com/guides/kv-cache-and-prefix-reuse/"),
    ("/guides/gguf-and-quantization/", "https://fifillm.com/guides/gguf-and-quantization/"),
    ("/guides/local-openai-coding-clients/", "https://fifillm.com/guides/local-openai-coding-clients/"),
    ("/guides/run-llms-on-mac-apple-silicon/", "https://fifillm.com/guides/run-llms-on-mac-apple-silicon/"),
    ("/guides/run-llms-on-linux-nvidia-gpu/", "https://fifillm.com/guides/run-llms-on-linux-nvidia-gpu/"),
    ("/guides/private-local-ai-and-si/", "https://fifillm.com/guides/private-local-ai-and-si/"),
    ("/guides/supported-models-and-backends/", "https://fifillm.com/guides/supported-models-and-backends/"),
    ("/cassettes/", "https://fifillm.com/cassettes/"),
    ("/about/", "https://fifillm.com/about/"),
    ("/contact/", "https://fifillm.com/contact/"),
    ("/privacy/", "https://fifillm.com/privacy/"),
)

ALL_HTML_FILES = (
    "index.html",
    "docs/index.html",
    "docs/getting-started/index.html",
    "docs/api/index.html",
    "docs/reference/http-api/index.html",
    "docs/reference/configuration/index.html",
    "docs/reference/environment/index.html",
    "docs/reference/models/index.html",
    "docs/how-to/serve-a-model/index.html",
    "docs/how-to/clients/index.html",
    "docs/how-to/web-ui/index.html",
    "docs/how-to/diagnostics/index.html",
    "docs/how-to/single-gpu-residency/index.html",
    "docs/how-to/qwen36/index.html",
    "docs/how-to/nemotron/index.html",
    "docs/how-to/flint/index.html",
    "docs/how-to/inkling/index.html",
    "docs/how-to/inkling-loop/index.html",
    "docs/explanation/architecture/index.html",
    "docs/explanation/memory/index.html",
    "docs/explanation/prefix-reuse/index.html",
    "docs/explanation/benchmarks/index.html",
    "docs/explanation/kld-vs-llamacpp/index.html",
    "docs/explanation/status/index.html",
    "tools/index.html",
    "tools/vram-calculator/index.html",
    "tools/gguf-inspector/index.html",
    "tools/tokens-per-second/index.html",
    "guides/index.html",
    "guides/cuda-oom-and-vram/index.html",
    "guides/kv-cache-and-prefix-reuse/index.html",
    "guides/gguf-and-quantization/index.html",
    "guides/local-openai-coding-clients/index.html",
    "guides/run-llms-on-mac-apple-silicon/index.html",
    "guides/run-llms-on-linux-nvidia-gpu/index.html",
    "guides/private-local-ai-and-si/index.html",
    "guides/supported-models-and-backends/index.html",
    "cassettes/index.html",
    "about/index.html",
    "contact/index.html",
    "privacy/index.html",
    "404.html",
)


def install_csp_tracker(page: object) -> None:
    page.add_init_script(
        "window.__cspViolations = [];"
        "document.addEventListener('securitypolicyviolation', (e) => {"
        "  window.__cspViolations.push(e.violatedDirective + ':' + (e.blockedURI || 'inline'));"
        "});"
    )


def make_minimal_gguf_v3(arch: str, name: str, context_length: int) -> bytes:
    def pack_str(text: str) -> bytes:
        raw = text.encode("utf-8")
        return struct.pack("<Q", len(raw)) + raw

    out = bytearray()
    out += b"GGUF"
    out += struct.pack("<I", 3)
    out += struct.pack("<Q", 0)
    out += struct.pack("<Q", 3)
    out += pack_str("general.architecture") + struct.pack("<I", 8) + pack_str(arch)
    out += pack_str("general.name") + struct.pack("<I", 8) + pack_str(name)
    out += pack_str(f"{arch}.context_length") + struct.pack("<I", 4) + struct.pack("<I", context_length)
    return bytes(out)


def stub_ga_routes(target: object) -> None:
    """Keep Playwright tests deterministic and never send synthetic traffic to live GA4."""

    def handle_gtag(route: object) -> None:
        route.fulfill(status=200, content_type="application/javascript", body="")

    def handle_collect(route: object) -> None:
        route.fulfill(status=204, body="")

    target.route("https://www.googletagmanager.com/**", handle_gtag)
    target.route("https://*.google-analytics.com/**", handle_collect)
    target.route("https://*.analytics.google.com/**", handle_collect)


def make_test_card(
    name: str = "Unit Test Patch",
    version: str = "0.2.0",
    *,
    dataset_license: str = "Apache-2.0",
    license_flags: list[str] | None = None,
) -> dict[str, object]:
    return {
        "card_schema": 1,
        "name": name,
        "version": version,
        "specialist_mode": "coding",
        "capabilities": ["python", "tests"],
        "base_model": {
            "arch": "qwen3moe",
            "source_file_size": 10737418240,
            "expert_count": 128,
            "block_count": 40,
            "model_id": "test-org/test-moe",
        },
        "manifest_file": "patch.manifest.json",
        "manifest_sha256": "a" * 64,
        "payload_file": "patch.bin",
        "payload_sha256": "b" * 64,
        "patch_bytes": 1048576,
        "modified_tensors": ["blk.0.ffn_gate_exps.weight"],
        "datasets": [
            {
                "name": "test-corpus",
                "source": "https://example.org/corpus",
                "license": dataset_license,
                "split_notes": "train split",
            }
        ],
        "license_flags": license_flags if license_flags is not None else [],
        "training": {
            "method": "expert_only",
            "trainable_scope": ["blk.0.slot.3"],
            "hyperparams": {},
        },
        "evaluation": {
            "baseline_metrics": {"pass": 0.4},
            "cassette_metrics": {"pass": 0.5},
            "general_regressions": {},
            "mcnemar_p": 0.12,
            "limitations": ["Small synthetic test card for automated verification."],
        },
        "qualification": {
            "memory_overhead_bytes": 1048576,
            "swap_ms": None,
            "revert_ms": None,
            "concurrent_qualified": False,
            "worker_mode": "worker_wide",
        },
    }


def start_csp_server(site_dir: Path) -> tuple[http.server.ThreadingHTTPServer, str]:
    class CspHandler(http.server.SimpleHTTPRequestHandler):
        def end_headers(self) -> None:
            self.send_header("Content-Security-Policy", PROD_CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            super().end_headers()

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

    handler = functools.partial(CspHandler, directory=str(site_dir))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    return server, f"http://127.0.0.1:{port}"


class CassetteCtlUnitTests(unittest.TestCase):
    def _copy_site_tree(self, tmp: Path) -> Path:
        repo = tmp / "repo"
        shutil.copytree(ROOT / "site", repo / "site")
        (repo / "cassettes").mkdir()
        cassette_ctl.build_catalog(repo)
        return repo

    def test_live_repo_has_zero_demo_data_and_validates(self) -> None:
        cassette_ctl.validate_site(ROOT)
        catalog = json.loads((ROOT / "site" / "cassettes" / "catalog.json").read_text())
        self.assertEqual(catalog["schema"], 1)
        self.assertEqual(catalog["cassettes"], [])
        sitemap = (ROOT / "site" / "sitemap.xml").read_text()
        self.assertEqual(sitemap.count("<loc>"), len(ALL_ROUTES))
        for _route, url in ALL_ROUTES:
            self.assertIn(f"<loc>{url}</loc>", sitemap)
        self.assertNotIn("404.html", sitemap)
        self.assertTrue((ROOT / "site" / ".well-known" / "security.txt").is_file())
        self.assertTrue((ROOT / "site" / "llms.txt").is_file())
        self.assertTrue((ROOT / "site" / "404.html").is_file())
        self.assertTrue((ROOT / "site" / "analytics.js").is_file())

    def test_ga4_tag_present_on_all_pages(self) -> None:
        expected_gtag = f'<script async src="https://www.googletagmanager.com/gtag/js?id={GA_MEASUREMENT_ID}"></script>'
        expected_local = '<script src="/analytics.js" defer></script>'
        for rel in ALL_HTML_FILES:
            html = (ROOT / "site" / rel).read_text(encoding="utf-8")
            self.assertIn(expected_gtag, html, rel)
            self.assertIn(expected_local, html, rel)
        analytics_js = (ROOT / "site" / "analytics.js").read_text(encoding="utf-8")
        self.assertIn(GA_MEASUREMENT_ID, analytics_js)
        self.assertIn('window.location.hostname !== "fifillm.com"', analytics_js)
        privacy = (ROOT / "site" / "privacy" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Google Analytics 4", privacy)
        self.assertIn(GA_MEASUREMENT_ID, privacy)

    def test_license_flag_detection(self) -> None:
        self.assertEqual(
            cassette_ctl.detect_license_flags(["CC-BY-NC-SA-4.0"]),
            ["non_commercial", "share_alike"],
        )
        self.assertEqual(cassette_ctl.detect_license_flags(["GPL-3.0-only"]), ["copyleft"])
        self.assertEqual(cassette_ctl.detect_license_flags(["Apache-2.0"]), [])

    def test_add_report_withdraw_remove_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory(prefix="fifi-ctl-") as td:
            tmp = Path(td)
            repo = self._copy_site_tree(tmp)
            card_path = tmp / "card.json"
            card_path.write_text(json.dumps(make_test_card()))

            rc = cassette_ctl.main([
                "--root", str(repo),
                "add",
                "--card", str(card_path),
                "--author", "tester",
                "--summary", "Automated lifecycle test cassette.",
                "--specialty", "Coding",
                "--quantization", "Q4_K_M",
            ])
            self.assertEqual(rc, 0)
            cassette_ctl.validate_site(repo)
            catalog = json.loads((repo / "site" / "cassettes" / "catalog.json").read_text())
            self.assertEqual(len(catalog["cassettes"]), 1)
            slug = catalog["cassettes"][0]["slug"]

            rc = cassette_ctl.main([
                "--root", str(repo),
                "add-report", slug,
                "--reviewer", "rev1",
                "--verdict", "reproduced",
                "--summary", "Matched baseline vs cassette.",
                "--fifi-rev", "deadbeef",
                "--backend", "cuda",
                "--device", "RTX 3090",
            ])
            self.assertEqual(rc, 0)
            catalog = json.loads((repo / "site" / "cassettes" / "catalog.json").read_text())
            self.assertEqual(len(catalog["cassettes"][0]["reports"]), 1)

            rc = cassette_ctl.main(["--root", str(repo), "withdraw", slug, "--reason", "Superseded"])
            self.assertEqual(rc, 0)
            catalog = json.loads((repo / "site" / "cassettes" / "catalog.json").read_text())
            self.assertEqual(catalog["cassettes"][0]["status"], "withdrawn")
            self.assertEqual(catalog["cassettes"][0]["distribution"], "metadata_only")
            self.assertIsNone(catalog["cassettes"][0]["download_url"])

            rc = cassette_ctl.main(["--root", str(repo), "remove", slug])
            self.assertEqual(rc, 0)
            catalog = json.loads((repo / "site" / "cassettes" / "catalog.json").read_text())
            self.assertEqual(catalog["cassettes"], [])

    def test_rejects_bad_card_slug_url_and_flags(self) -> None:
        with tempfile.TemporaryDirectory(prefix="fifi-bad-") as td:
            tmp = Path(td)
            repo = self._copy_site_tree(tmp)

            bad_card = make_test_card(dataset_license="CC-BY-NC-4.0", license_flags=[])
            with self.assertRaises(cassette_ctl.SiteError):
                cassette_ctl.validate_card_metadata(bad_card)

            bool_schema = make_test_card()
            bool_schema["card_schema"] = True
            with self.assertRaises(cassette_ctl.SiteError):
                cassette_ctl.validate_card_metadata(bool_schema)

            unhashable_flags = make_test_card()
            unhashable_flags["license_flags"] = [{}]
            with self.assertRaises(cassette_ctl.SiteError):
                cassette_ctl.validate_card_metadata(unhashable_flags)

            nul_manifest = make_test_card()
            nul_manifest["manifest_file"] = "bad\x00.json"
            with self.assertRaises(cassette_ctl.SiteError):
                cassette_ctl.validate_card_metadata(nul_manifest)

            with self.assertRaises(cassette_ctl.SiteError):
                cassette_ctl.validate_slug("foo\n")
            with self.assertRaises(cassette_ctl.SiteError):
                cassette_ctl.validate_distribution("reviewed_download", "http://insecure.example/x.bin", "published")
            with self.assertRaises(cassette_ctl.SiteError):
                cassette_ctl.validate_distribution("reviewed_download", "https://user:pw@example.org/x.bin", "published")
            with self.assertRaises(cassette_ctl.SiteError):
                cassette_ctl.validate_distribution("metadata_only", "https://example.org/x.bin", "published")
            with self.assertRaises(cassette_ctl.SiteError):
                cassette_ctl.validate_distribution("reviewed_download", None, "withdrawn")

            bad_path = tmp / "bad.json"
            bad_path.write_text(json.dumps(bad_card))
            self.assertEqual(
                cassette_ctl.main([
                    "--root", str(repo),
                    "add",
                    "--card", str(bad_path),
                    "--author", "tester",
                    "--summary", "Should fail license flags.",
                ]),
                1,
            )

    def test_rejects_inline_script_data_src_symlink_and_demo_text(self) -> None:
        with tempfile.TemporaryDirectory(prefix="fifi-guard-") as td:
            repo = self._copy_site_tree(Path(td))
            html = repo / "site" / "cassettes" / "index.html"
            orig = html.read_text()

            html.write_text(orig + "<script>alert(1)</script>")
            with self.assertRaises(cassette_ctl.SiteError):
                cassette_ctl.validate_site(repo)

            html.write_text(orig + '<script data-src="x.js">alert(1)</script>')
            with self.assertRaises(cassette_ctl.SiteError):
                cassette_ctl.validate_site(repo)

            html.write_text(orig + "<!-- Kernel Lab -->")
            with self.assertRaises(cassette_ctl.SiteError):
                cassette_ctl.validate_site(repo)

            html.write_text(orig)
            link = repo / "site" / "evil-link"
            link.symlink_to("/etc/hosts")
            with self.assertRaises(cassette_ctl.SiteError):
                cassette_ctl.validate_site(repo)


class BrowserE2ETests(unittest.TestCase):
    def test_all_pages_seo_and_empty_site_under_strict_csp(self) -> None:
        server, base_url = start_csp_server(ROOT / "site")
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                for width, height in ((1440, 900), (390, 844)):
                    page = browser.new_page(viewport={"width": width, "height": height})
                    install_csp_tracker(page)
                    stub_ga_routes(page)
                    errors: list[str] = []
                    page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
                    page.on(
                        "console",
                        lambda msg: errors.append(f"console.{msg.type}: {msg.text}")
                        if msg.type == "error"
                        else None,
                    )

                    for route, expected_canonical in ALL_ROUTES:
                        page.goto(f"{base_url}{route}", wait_until="networkidle")
                        canonical = page.locator('link[rel="canonical"]').get_attribute("href")
                        self.assertEqual(canonical, expected_canonical)
                        self.assertTrue(page.locator('meta[property="og:image"]').get_attribute("content"))
                        ld_text = page.locator('script[type="application/ld+json"]').text_content() or ""
                        ld_obj = json.loads(ld_text)
                        for node in ld_obj.get("@graph", [ld_obj]):
                            if node.get("@type") == "TechArticle":
                                self.assertTrue(node.get("image"), f"TechArticle missing image on {route}")
                        desc = " ".join(
                            (page.locator('meta[name="description"]').get_attribute("content") or "").split()
                        )
                        self.assertLessEqual(len(desc), 160, f"meta description > 160 chars on {route}: {len(desc)}")
                        self.assertIn("© 2026 Dan Campos", page.inner_text("footer"))
                        overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
                        self.assertFalse(overflow, f"horizontal overflow on {route} at {width}x{height}")
                        violations = page.evaluate("window.__cspViolations || []")
                        self.assertEqual(violations, [], f"CSP violations on {route} at {width}x{height}: {violations}")

                    page.goto(f"{base_url}/", wait_until="networkidle")
                    self.assertNotIn("fictional", page.inner_text("body").lower())
                    self.assertNotIn("demo library", page.inner_text("body").lower())
                    page.locator('#platforms button[data-host="nvidia"]').click()
                    self.assertIn("native-cuda", page.inner_text("#code"))
                    page.locator('#platforms button[data-host="vulkan"]').click()
                    self.assertIn("native-vulkan", page.inner_text("#code"))

                    page.goto(f"{base_url}/cassettes/", wait_until="networkidle")
                    self.assertTrue(page.locator("#empty-catalog").is_visible())
                    self.assertIn("No cassettes published yet", page.inner_text("#empty-catalog"))
                    self.assertFalse(page.locator("#controls").is_visible())

                    with tempfile.TemporaryDirectory(prefix="fifi-card-") as td:
                        bad_file = Path(td) / "bad.json"
                        bad_file.write_text(json.dumps(make_test_card(dataset_license="CC-BY-NC-4.0", license_flags=[])))
                        good_file = Path(td) / "good.json"
                        good_file.write_text(json.dumps(make_test_card(name="Local Check Card")))

                        page.locator("#empty-preview-btn").click()
                        page.locator("#card-file").set_input_files(str(bad_file))
                        page.wait_for_selector(".validation-list")
                        self.assertIn("non_commercial", page.inner_text("#preview-output"))

                        page.locator("#card-file").set_input_files(str(good_file))
                        page.wait_for_timeout(150)
                        self.assertIn("Valid v1 card metadata", page.inner_text("#preview-output"))
                        self.assertIn("Local Check Card", page.inner_text("#preview-output"))
                        page.locator("#modal-close").click()

                    self.assertEqual(errors, [], f"errors at {width}x{height}: {errors}")
                    page.close()
                browser.close()
        finally:
            server.shutdown()
            server.server_close()

    def test_populated_temp_catalog_interactions_and_xss_escape(self) -> None:
        with tempfile.TemporaryDirectory(prefix="fifi-pop-") as td:
            tmp = Path(td)
            repo = tmp / "repo"
            shutil.copytree(ROOT / "site", repo / "site")
            (repo / "cassettes").mkdir()

            card1 = tmp / "c1.json"
            c1 = make_test_card(name="Safe <img src=x onerror=alert(1)>", version="1.0.0")
            c1["manifest_file"] = "weird'name.json"
            card1.write_text(json.dumps(c1))
            card2 = tmp / "c2.json"
            card2.write_text(json.dumps(make_test_card(name="Withdrawn Patch", version="0.1.0")))

            self.assertEqual(
                cassette_ctl.main([
                    "--root", str(repo), "add",
                    "--card", str(card1),
                    "--slug", "safe-patch",
                    "--author", "alice",
                    "--summary", "Tests escaping and reviewed download.",
                    "--specialty", "CUDA",
                    "--distribution", "reviewed_download",
                    "--download-url", "https://example.org/safe.bin",
                ]),
                0,
            )
            self.assertEqual(
                cassette_ctl.main([
                    "--root", str(repo), "add-report", "safe-patch",
                    "--reviewer", "bob",
                    "--verdict", "reproduced",
                    "--summary", "Clean reproduction.",
                    "--fifi-rev", "abc1234",
                    "--backend", "cuda",
                    "--device", "RTX 3090",
                ]),
                0,
            )
            self.assertEqual(
                cassette_ctl.main([
                    "--root", str(repo), "add",
                    "--card", str(card2),
                    "--slug", "old-patch",
                    "--author", "carol",
                    "--summary", "Legacy patch.",
                    "--specialty", "Reasoning",
                ]),
                0,
            )
            self.assertEqual(
                cassette_ctl.main(["--root", str(repo), "withdraw", "old-patch", "--reason", "Superseded by safe-patch"]),
                0,
            )

            server, base_url = start_csp_server(repo / "site")
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch()
                    page = browser.new_page(viewport={"width": 1280, "height": 900})
                    stub_ga_routes(page)
                    errors: list[str] = []
                    page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
                    page.on(
                        "console",
                        lambda msg: errors.append(f"console.{msg.type}: {msg.text}")
                        if msg.type == "error"
                        else None,
                    )

                    page.goto(f"{base_url}/cassettes/", wait_until="networkidle")
                    self.assertTrue(page.locator("#controls").is_visible())
                    self.assertFalse(page.locator("#empty-catalog").is_visible())
                    self.assertIn("Explore / 2 results", page.text_content("#count") or "")
                    self.assertEqual(page.locator("#grid img").count(), 0)

                    page.select_option("#filter-skill", "CUDA")
                    self.assertIn("Explore / 1 result", page.text_content("#count") or "")
                    page.locator('[data-save-slug="safe-patch"]').click()

                    page.reload(wait_until="networkidle")
                    page.locator("#saved-tab").click()
                    self.assertIn("Saved / 1 result", page.text_content("#count") or "")

                    page.locator('[data-open-slug="safe-patch"]').click()
                    self.assertIn("Clean reproduction.", page.inner_text("#modal-body"))
                    self.assertIn("'weird'\\''name.json'", page.inner_text("#release-cmd"))
                    self.assertEqual(
                        page.locator("#modal-body a.download-btn").get_attribute("href"),
                        "https://example.org/safe.bin",
                    )
                    page.locator("#modal-close").click()

                    page.locator("#browse-tab").click()
                    page.locator('[data-open-slug="old-patch"]').click()
                    self.assertIn("Withdrawn release.", page.inner_text("#modal-body"))
                    self.assertIn("Superseded by safe-patch", page.inner_text("#modal-body"))
                    page.locator("#modal-close").click()

                    self.assertEqual(errors, [], f"browser errors: {errors}")
                    browser.close()
            finally:
                server.shutdown()
                server.server_close()

    def test_dark_mode_auto_manual_persistence_and_populated_cassettes(self) -> None:
        with tempfile.TemporaryDirectory(prefix="fifi-dark-") as td:
            tmp = Path(td)
            repo = tmp / "repo"
            shutil.copytree(ROOT / "site", repo / "site")
            (repo / "cassettes").mkdir()

            card = tmp / "card.json"
            card.write_text(json.dumps(make_test_card(name="Dark Mode Patch", version="1.2.0")))
            self.assertEqual(
                cassette_ctl.main([
                    "--root", str(repo), "add",
                    "--card", str(card),
                    "--slug", "dark-patch",
                    "--author", "dan",
                    "--summary", "Checks dark mode rendering on cassette cards and modals.",
                    "--specialty", "CUDA",
                    "--distribution", "reviewed_download",
                    "--download-url", "https://example.org/dark.bin",
                ]),
                0,
            )

            server, base_url = start_csp_server(repo / "site")
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch()

                    # 1. Automatic dark mode via prefers-color-scheme on all pages.
                    for width, height in ((1440, 900), (390, 844)):
                        context = browser.new_context(
                            viewport={"width": width, "height": height},
                            color_scheme="dark",
                        )
                        page = context.new_page()
                        install_csp_tracker(page)
                        stub_ga_routes(page)
                        errors: list[str] = []
                        page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
                        page.on(
                            "console",
                            lambda msg: errors.append(f"console.{msg.type}: {msg.text}")
                            if msg.type == "error"
                            else None,
                        )

                        for route in [r for r, _ in ALL_ROUTES] + ["/404.html"]:
                            page.goto(f"{base_url}{route}", wait_until="networkidle")
                            bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
                            self.assertEqual(bg, "rgb(18, 18, 18)", f"wrong dark bg on {route} at {width}x{height}: {bg}")
                            logo_filter = page.evaluate("getComputedStyle(document.querySelector('header img')).filter")
                            self.assertIn("invert", logo_filter, f"header logo not inverted on {route}")
                            toggle = page.locator("[data-theme-toggle]")
                            self.assertEqual(toggle.get_attribute("aria-pressed"), "true", f"aria-pressed on {route}")
                            overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
                            self.assertFalse(overflow, f"horizontal overflow in dark mode on {route} at {width}x{height}")
                            violations = page.evaluate("window.__cspViolations || []")
                            self.assertEqual(violations, [], f"dark CSP violations on {route} at {width}x{height}: {violations}")

                        # Check populated cassette card, bookmark fill, and modal in dark mode.
                        page.goto(f"{base_url}/cassettes/", wait_until="networkidle")
                        page.locator('[data-save-slug="dark-patch"]').click()
                        saved_fill = page.evaluate(
                            "getComputedStyle(document.querySelector('[data-save-slug=\"dark-patch\"] svg')).fill"
                        )
                        self.assertEqual(saved_fill, "rgb(234, 234, 234)")
                        page.locator('[data-open-slug="dark-patch"]').click()
                        dialog_bg = page.evaluate("getComputedStyle(document.querySelector('dialog')).backgroundColor")
                        self.assertEqual(dialog_bg, "rgb(29, 29, 29)")
                        page.locator("#modal-close").click()

                        self.assertEqual(errors, [], f"dark mode errors at {width}x{height}: {errors}")
                        context.close()

                    # 2. Manual toggle persists across reloads and navigation.
                    light_ctx = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light")
                    page = light_ctx.new_page()
                    stub_ga_routes(page)
                    errors = []
                    page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
                    page.on(
                        "console",
                        lambda msg: errors.append(f"console.{msg.type}: {msg.text}")
                        if msg.type == "error"
                        else None,
                    )

                    page.goto(f"{base_url}/", wait_until="networkidle")
                    self.assertEqual(page.evaluate("getComputedStyle(document.body).backgroundColor"), "rgb(250, 250, 250)")
                    self.assertEqual(page.locator("[data-theme-toggle]").get_attribute("aria-pressed"), "false")

                    page.locator("[data-theme-toggle]").click()
                    self.assertEqual(page.evaluate("document.documentElement.dataset.theme"), "dark")
                    self.assertEqual(page.evaluate("window.localStorage.getItem('fifi.theme.v1')"), "dark")
                    self.assertEqual(page.evaluate("getComputedStyle(document.body).backgroundColor"), "rgb(18, 18, 18)")
                    self.assertEqual(page.locator("[data-theme-toggle]").get_attribute("aria-pressed"), "true")

                    page.reload(wait_until="networkidle")
                    self.assertEqual(page.evaluate("document.documentElement.dataset.theme"), "dark")
                    self.assertEqual(page.evaluate("getComputedStyle(document.body).backgroundColor"), "rgb(18, 18, 18)")

                    for route in ("/cassettes/", "/about/"):
                        page.goto(f"{base_url}{route}", wait_until="networkidle")
                        self.assertEqual(page.evaluate("document.documentElement.dataset.theme"), "dark")
                        self.assertEqual(page.evaluate("getComputedStyle(document.body).backgroundColor"), "rgb(18, 18, 18)")
                        self.assertEqual(page.locator("[data-theme-toggle]").get_attribute("aria-pressed"), "true")

                    page.locator("[data-theme-toggle]").click()
                    self.assertEqual(page.evaluate("document.documentElement.dataset.theme"), "light")
                    self.assertEqual(page.evaluate("window.localStorage.getItem('fifi.theme.v1')"), "light")
                    self.assertEqual(page.evaluate("getComputedStyle(document.body).backgroundColor"), "rgb(250, 250, 250)")

                    self.assertEqual(errors, [], f"manual toggle errors: {errors}")
                    light_ctx.close()
                    browser.close()
            finally:
                server.shutdown()
                server.server_close()

    def test_tools_vram_calculator_and_gguf_inspector(self) -> None:
        server, base_url = start_csp_server(ROOT / "site")
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                install_csp_tracker(page)
                stub_ga_routes(page)
                errors: list[str] = []
                page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
                page.on(
                    "console",
                    lambda msg: errors.append(f"console.{msg.type}: {msg.text}")
                    if msg.type == "error"
                    else None,
                )

                # VRAM calculator: exact math-ledger reference values for dense-8b and dense-70b.
                page.goto(f"{base_url}/tools/vram-calculator/", wait_until="networkidle")
                page.select_option("#preset", "dense-8b")
                page.select_option("#kv-bits", "8")
                self.assertEqual(page.inner_text("#out-kv"), "2.00 GiB")
                self.assertIn("16-bit KV: 4.00 GiB", page.inner_text("#out-kv-alt"))

                page.select_option("#kv-bits", "16")
                self.assertEqual(page.inner_text("#out-kv"), "4.00 GiB")
                self.assertIn("8-bit KV: 2.00 GiB", page.inner_text("#out-kv-alt"))

                page.select_option("#preset", "dense-70b")
                self.assertEqual(page.inner_text("#out-weights"), "39.52 GiB")

                # Quick-select pills and collapsed Advanced settings drawer.
                page.locator('[data-ctx="65536"]').click()
                self.assertEqual(page.input_value("#context"), "65536")
                self.assertEqual(page.locator('[data-ctx="65536"]').get_attribute("aria-pressed"), "true")

                page.locator('[data-vram="48"]').click()
                self.assertEqual(page.input_value("#vram-gib"), "48")
                self.assertEqual(page.inner_text("#out-vram-cap"), "48 GiB")

                page.locator("#calc-advanced summary").click()
                self.assertTrue(page.locator("#params-b").is_visible())

                # VMM tier streaming: MoE cold experts spill to pinned host RAM, then NVMe.
                page.select_option("#preset", "nemochonk-95b")
                page.select_option("#kv-bits", "8")
                page.locator('[data-vram="24"]').click()
                page.select_option("#tier-mode", "ram")
                self.assertTrue(page.locator("#tier-placement").is_visible())
                self.assertIn("VMM streaming", page.inner_text("#out-verdict"))
                page.locator("#host-ram").fill("16")
                page.select_option("#tier-mode", "nvme")
                self.assertTrue(page.inner_text("#out-tier-nvme").startswith("15.50 GiB /"))
                self.assertIn("#preset=", page.evaluate("location.hash"))
                self.assertEqual(page.evaluate("window.__cspViolations || []"), [])

                # GGUF header inspector: local File.slice() parsing with zero upload.
                page.goto(f"{base_url}/tools/gguf-inspector/", wait_until="networkidle")
                with tempfile.TemporaryDirectory(prefix="fifi-gguf-") as td:
                    gguf_path = Path(td) / "test-flint.gguf"
                    gguf_path.write_bytes(make_minimal_gguf_v3("flint", "Test Flint", 65536))
                    page.locator("#gguf-file").set_input_files(str(gguf_path))
                    page.wait_for_selector("#gguf-results:not([hidden])")
                    self.assertIn("fifi architecture note (flint)", page.inner_text("#gguf-compat"))
                    summary_text = page.inner_text("#gguf-summary")
                    self.assertIn("Test Flint", summary_text)
                    self.assertIn("65,536", summary_text)

                    page.fill("#gguf-filter", "context_length")
                    table_text = page.inner_text("#gguf-tbody")
                    self.assertIn("flint.context_length", table_text)
                    self.assertNotIn("general.name", table_text)

                # Tokens per second estimator: exact math-ledger reference values.
                page.goto(f"{base_url}/tools/tokens-per-second/", wait_until="networkidle")
                self.assertEqual(page.inner_text("#spd-out-tps"), "144.7 tok/s")

                page.locator('[data-hw="m4max"]').click()
                self.assertEqual(page.locator('[data-hw="m4max"]').get_attribute("aria-pressed"), "true")
                self.assertEqual(page.inner_text("#spd-out-tps"), "84.4 tok/s")

                page.locator('[data-hw="rtx3090"]').click()
                page.locator('[data-spd-ctx="32768"]').click()
                self.assertEqual(page.locator('[data-spd-ctx="32768"]').get_attribute("aria-pressed"), "true")
                self.assertEqual(page.inner_text("#spd-out-tps"), "100.3 tok/s")

                page.locator('[data-spd-ctx="0"]').click()
                page.select_option("#spd-preset", "dense-70b")
                self.assertEqual(page.inner_text("#spd-out-tps"), "16.5 tok/s")

                page.locator("#spd-advanced summary").click()
                self.assertTrue(page.locator("#spd-bw").is_visible())

                # VMM streaming penalty on MoE checkpoints.
                page.select_option("#spd-preset", "moe-95b-a7b")
                self.assertEqual(page.inner_text("#spd-out-tps"), "188.8 tok/s")
                page.select_option("#spd-tier-mode", "ram")
                self.assertTrue(page.locator("#spd-stream-box").is_visible())
                self.assertIn("VMM streaming", page.inner_text("#spd-out-pace"))

                self.assertEqual(page.evaluate("window.__cspViolations || []"), [])
                self.assertEqual(errors, [], f"tool page errors: {errors}")
                page.close()
                browser.close()
        finally:
            server.shutdown()
            server.server_close()

    def test_docs_portal_and_openapi_reference(self) -> None:
        server, base_url = start_csp_server(ROOT / "site")
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(viewport={"width": 1440, "height": 900}, color_scheme="light")
                install_csp_tracker(page)
                stub_ga_routes(page)
                errors: list[str] = []
                page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
                page.on(
                    "console",
                    lambda msg: errors.append(f"console.{msg.type}: {msg.text}")
                    if msg.type == "error"
                    else None,
                )

                # Overview + instant search across docs and API endpoints.
                page.goto(f"{base_url}/docs/", wait_until="networkidle")
                self.assertIn("fifi Documentation", page.inner_text("h1"))
                page.fill("#docs-search", "chat/completions")
                page.wait_for_selector("#docs-search-results:not([hidden])")
                self.assertIn("/v1/chat/completions", page.inner_text("#docs-search-results"))

                page.fill("#docs-search", "configuration file")
                self.assertIn("Configuration file", page.inner_text("#docs-search-results"))

                # OpenAPI 3.1 Reference: 44 operations, filters, expand, schema link, downloads.
                page.goto(f"{base_url}/docs/api/", wait_until="networkidle")
                self.assertEqual(page.locator("[data-api-op]").count(), 44)
                self.assertEqual(page.inner_text("#api-count"), "Showing 44 of 44 operations")

                page.locator('[data-api-method="post"]').click()
                self.assertEqual(page.locator('[data-api-op][data-method="get"]:visible').count(), 0)
                self.assertGreater(page.locator('[data-api-op][data-method="post"]:visible').count(), 0)

                page.locator('[data-api-method="all"]').click()
                page.fill("#api-filter", "cassettes")
                self.assertGreater(page.locator("[data-api-op]:visible").count(), 0)
                self.assertLess(page.locator("[data-api-op]:visible").count(), 44)

                page.fill("#api-filter", "/v1/chat/completions")
                chat_op = page.locator("#post-v1-chat-completions")
                chat_op.locator("summary").click()
                self.assertTrue(chat_op.locator(".api-op-body").is_visible())
                self.assertIn("curl -sS -X POST", chat_op.locator(".api-op-body").inner_text())

                for dl in ("/docs/openapi.yaml", "/docs/openapi.json", "/docs/search-index.json"):
                    resp = page.request.get(f"{base_url}{dl}")
                    self.assertEqual(resp.status, 200, dl)

                # Dark mode + mobile drawer + zero horizontal overflow on 390x844.
                page.set_viewport_size({"width": 390, "height": 844})
                page.goto(f"{base_url}/docs/", wait_until="networkidle")
                self.assertFalse(
                    page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"),
                    "horizontal overflow on /docs/ mobile",
                )
                page.locator("[data-theme-toggle]").click()
                self.assertEqual(
                    page.evaluate("getComputedStyle(document.body).backgroundColor"),
                    "rgb(18, 18, 18)",
                )
                page.locator("[data-docs-nav-toggle]").click()
                self.assertTrue(page.locator("#docs-sidebar.open").is_visible())
                page.keyboard.press("Escape")
                self.assertFalse(page.locator("#docs-sidebar").evaluate("el => el.classList.contains('open')"))

                page.goto(f"{base_url}/docs/api/", wait_until="networkidle")
                self.assertFalse(
                    page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"),
                    "horizontal overflow on /docs/api/ mobile",
                )
                self.assertEqual(page.evaluate("window.__cspViolations || []"), [])
                self.assertEqual(errors, [], f"docs errors: {errors}")
                page.close()
                browser.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
