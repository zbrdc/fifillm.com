#!/usr/bin/env python3
"""Manage the data-driven fifi Cassette Library static site (stdlib only)."""

from __future__ import annotations

import argparse
import datetime as dt
import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

CARD_SCHEMA_VERSION = 1
CATALOG_SCHEMA_VERSION = 1
LISTING_SCHEMA_VERSION = 1
REPORT_SCHEMA_VERSION = 1

SLUG_RE = re.compile(r"\A[a-z0-9][a-z0-9-]{0,62}\Z")
HEX_COLOR_RE = re.compile(r"\A#[0-9a-fA-F]{6}\Z")
BASE_URL = "https://fifillm.com"

VALID_DISTRIBUTIONS = ("metadata_only", "reviewed_download")
VALID_STATUSES = ("published", "withdrawn")
VALID_VERDICTS = ("reproduced", "contradicted", "inconclusive")

# Gray-only card art: (tape stripe, art backdrop). Hue is not part of the site palette.
PALETTE = [
    ("#484848", "#e9e9e9"),
    ("#6e6e6e", "#efefef"),
    ("#2b2b2b", "#e2e2e2"),
    ("#8c8c8c", "#f2f2f2"),
    ("#595959", "#e6e6e6"),
    ("#3a3a3a", "#dddddd"),
]

FORBIDDEN_DEMO_STRINGS = (
    "Kernel Lab",
    "Proof Notes",
    "Patchwork",
    "Query Plan",
    "Vector Ops",
    "Logic Loop",
    "fictional",
    "Community prototype",
    "fifi / demo",
    "demo library",
)

REQUIRED_SITE_FILES = (
    "index.html",
    "styles.css",
    "app.js",
    "analytics.js",
    "theme.js",
    "fonts/ibm-plex-sans-latin-400-normal.woff2",
    "fonts/ibm-plex-sans-latin-500-normal.woff2",
    "fonts/ibm-plex-sans-latin-600-normal.woff2",
    "fonts/ibm-plex-sans-latin-700-normal.woff2",
    "fonts/ibm-plex-mono-latin-400-normal.woff2",
    "fonts/ibm-plex-mono-latin-500-normal.woff2",
    "fonts/ibm-plex-mono-latin-600-normal.woff2",
    "fifi-logo.svg",
    "og-card.png",
    "robots.txt",
    "sitemap.xml",
    "llms.txt",
    ".well-known/security.txt",
    "404.html",
    "about/index.html",
    "contact/index.html",
    "privacy/index.html",
    "tools/index.html",
    "tools/vram-calculator/index.html",
    "tools/vram-calculator.js",
    "tools/gguf-inspector/index.html",
    "tools/gguf-inspector.js",
    "tools/tokens-per-second/index.html",
    "tools/tokens-per-second.js",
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
    "cassettes/styles.css",
    "cassettes/app.js",
    "cassettes/catalog.json",
    "docs/index.html",
    "docs/docs.css",
    "docs/docs.js",
    "docs/openapi.yaml",
    "docs/openapi.json",
    "docs/search-index.json",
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
)

SITEMAP_PATHS = (
    "/",
    "/docs/",
    "/docs/getting-started/",
    "/docs/api/",
    "/docs/reference/http-api/",
    "/docs/reference/configuration/",
    "/docs/reference/environment/",
    "/docs/reference/models/",
    "/docs/how-to/serve-a-model/",
    "/docs/how-to/clients/",
    "/docs/how-to/web-ui/",
    "/docs/how-to/diagnostics/",
    "/docs/how-to/single-gpu-residency/",
    "/docs/how-to/qwen36/",
    "/docs/how-to/nemotron/",
    "/docs/how-to/flint/",
    "/docs/how-to/inkling/",
    "/docs/how-to/inkling-loop/",
    "/docs/explanation/architecture/",
    "/docs/explanation/memory/",
    "/docs/explanation/prefix-reuse/",
    "/docs/explanation/benchmarks/",
    "/docs/explanation/kld-vs-llamacpp/",
    "/docs/explanation/status/",
    "/tools/",
    "/tools/vram-calculator/",
    "/tools/gguf-inspector/",
    "/tools/tokens-per-second/",
    "/guides/",
    "/guides/cuda-oom-and-vram/",
    "/guides/kv-cache-and-prefix-reuse/",
    "/guides/gguf-and-quantization/",
    "/guides/local-openai-coding-clients/",
    "/guides/run-llms-on-mac-apple-silicon/",
    "/guides/run-llms-on-linux-nvidia-gpu/",
    "/guides/private-local-ai-and-si/",
    "/guides/supported-models-and-backends/",
    "/cassettes/",
    "/about/",
    "/contact/",
    "/privacy/",
)


class SiteError(RuntimeError):
    """Raised when cassette metadata or site invariants fail validation."""


class _HtmlSecurityScanner(HTMLParser):
    """Reject executable inline scripts and inline event-handler attributes."""

    def __init__(self, path: Path) -> None:
        super().__init__(convert_charrefs=True)
        self.path = path

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {name.lower(): (val or "") for name, val in attrs}
        for name in attr_map:
            if name.startswith("on"):
                raise SiteError(f"inline event handler {name!r} found in {self.path}")
        if tag.lower() == "script":
            has_src = "src" in attr_map and bool(attr_map["src"].strip())
            script_type = attr_map.get("type", "").strip().lower()
            if not has_src and script_type != "application/ld+json":
                raise SiteError(f"inline executable <script> found in {self.path}")


def default_root() -> Path:
    return Path(__file__).resolve().parent.parent


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_today_date() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def read_json_object(path: Path, label: str) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SiteError(f"failed to read {label} {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SiteError(f"{label} root must be a JSON object: {path}")
    return data


def atomic_write_text(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def detect_license_flags(licenses: list[str]) -> list[str]:
    """Mirror scripts/moe_cassette.py::detect_license_flags exactly."""
    flags: set[str] = set()
    for raw in licenses:
        upper = raw.upper()
        normalized = re.sub(r"[\s_/+]+", "-", upper)
        tokens = [t for t in normalized.split("-") if t]
        if "NC" in tokens or "NONCOMMERCIAL" in normalized or "NON-COMMERCIAL" in normalized:
            flags.add("non_commercial")
        if "SA" in tokens or "SHAREALIKE" in normalized or "SHARE-ALIKE" in normalized:
            flags.add("share_alike")
        if any(re.match(r"^(?:A|L)?GPL(?:V?\d.*)?$", tok) for tok in tokens):
            flags.add("copyleft")
    return sorted(flags)


def _single_filename(name: object, label: str) -> str:
    if (
        not isinstance(name, str)
        or not name
        or "\x00" in name
        or name in {".", ".."}
        or "/" in name
        or "\\" in name
        or Path(name).is_absolute()
        or Path(name).name != name
    ):
        raise SiteError(f"invalid {label} name: {name!r}")
    return name


def _validate_card_datasets(card: dict[str, Any]) -> list[str]:
    datasets = card.get("datasets")
    if not isinstance(datasets, list) or not datasets:
        raise SiteError("card.json must list at least one dataset provenance entry")
    licenses: list[str] = []
    for idx, ds in enumerate(datasets):
        if not isinstance(ds, dict):
            raise SiteError(f"card.json datasets[{idx}] must be an object")
        for key in ("name", "source", "license"):
            val = ds.get(key)
            if not isinstance(val, str) or not val.strip():
                raise SiteError(f"card.json datasets[{idx}].{key} must be a non-empty string")
        licenses.append(ds["license"])
    return licenses


def validate_card_metadata(card: dict[str, Any]) -> dict[str, Any]:
    """Validate companion card.json metadata (mirrors moe_cassette.py --metadata-only)."""
    schema = card.get("card_schema")
    if type(schema) is not int or schema != CARD_SCHEMA_VERSION:
        raise SiteError(f"unsupported card_schema {schema!r}")
    required_str = (
        "name",
        "version",
        "specialist_mode",
        "manifest_file",
        "manifest_sha256",
        "payload_file",
        "payload_sha256",
    )
    for key in required_str:
        val = card.get(key)
        if not isinstance(val, str) or not val.strip():
            raise SiteError(f"card.json missing non-empty string field {key!r}")
    _single_filename(card["manifest_file"], "card.json manifest_file")
    _single_filename(card["payload_file"], "card.json payload_file")
    for key in ("capabilities", "modified_tensors", "license_flags"):
        if not isinstance(card.get(key), list):
            raise SiteError(f"card.json field {key!r} must be a list")
    if not all(isinstance(flag, str) for flag in card["license_flags"]):
        raise SiteError("card.json field 'license_flags' must contain only strings")
    base_model = card.get("base_model")
    if not isinstance(base_model, dict):
        raise SiteError("card.json field 'base_model' must be an object")
    for key in ("arch", "source_file_size", "expert_count", "block_count", "model_id"):
        if key not in base_model:
            raise SiteError(f"card.json base_model missing {key!r}")
    for key in ("training", "evaluation", "qualification"):
        if not isinstance(card.get(key), dict):
            raise SiteError(f"card.json field {key!r} must be an object")
    if card["qualification"].get("worker_mode") != "worker_wide":
        raise SiteError("card.json qualification.worker_mode must be 'worker_wide'")
    licenses = _validate_card_datasets(card)
    expected_flags = set(detect_license_flags(licenses))
    actual_flags = set(card["license_flags"])
    if not expected_flags.issubset(actual_flags):
        missing = sorted(expected_flags - actual_flags)
        raise SiteError(f"card.json missing required license_flags: {missing}")
    return card


def validate_slug(slug: str) -> str:
    if not SLUG_RE.fullmatch(slug):
        raise SiteError(
            f"invalid slug {slug!r}; must match ^[a-z0-9][a-z0-9-]{{0,62}}$"
        )
    return slug


def validate_iso_timestamp(value: str, label: str) -> str:
    try:
        dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SiteError(f"invalid ISO-8601 timestamp for {label}: {value!r}") from exc
    return value


def derive_slug(name: str, version: str) -> str:
    raw = f"{name}-{version}".lower()
    slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)[:63].rstrip("-")
    if not slug:
        raise SiteError("could not derive a valid slug from card name and version; pass --slug")
    return validate_slug(slug)


def validate_https_url(url: str) -> str:
    if any(ch.isspace() or ord(ch) < 32 for ch in url):
        raise SiteError(f"download URL contains whitespace or control chars: {url!r}")
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise SiteError(f"download URL must be a valid https:// URL without userinfo, got {url!r}")
    return url


def validate_distribution(distribution: str, download_url: str | None, status: str) -> None:
    if distribution not in VALID_DISTRIBUTIONS:
        raise SiteError(
            f"invalid distribution {distribution!r}; expected one of {VALID_DISTRIBUTIONS}"
        )
    if status == "withdrawn":
        if distribution != "metadata_only" or download_url:
            raise SiteError("withdrawn cassette must use distribution='metadata_only' with no download_url")
        return
    if distribution == "reviewed_download":
        if not download_url:
            raise SiteError("distribution='reviewed_download' requires an https:// download_url")
        validate_https_url(download_url)
    elif download_url:
        raise SiteError("distribution='metadata_only' must not include a download_url")


def validate_listing(listing: dict[str, Any], expected_slug: str) -> dict[str, Any]:
    schema = listing.get("schema")
    if type(schema) is not int or schema != LISTING_SCHEMA_VERSION:
        raise SiteError(f"unsupported listing schema {schema!r}")
    slug = listing.get("slug")
    if not isinstance(slug, str) or validate_slug(slug) != expected_slug:
        raise SiteError(f"listing slug {slug!r} does not match directory {expected_slug!r}")
    for key in ("author", "summary", "published_at"):
        val = listing.get(key)
        if not isinstance(val, str) or not val.strip():
            raise SiteError(f"listing.json missing non-empty string field {key!r}")
    validate_iso_timestamp(listing["published_at"], "listing.published_at")
    status = listing.get("status", "published")
    if status not in VALID_STATUSES:
        raise SiteError(f"invalid status {status!r}; expected one of {VALID_STATUSES}")
    distribution = listing.get("distribution", "metadata_only")
    download_url = listing.get("download_url")
    if download_url is not None and not isinstance(download_url, str):
        raise SiteError("listing.json download_url must be a string or null")
    validate_distribution(distribution, download_url, status)
    for color_key in ("accent", "bg"):
        color = listing.get(color_key)
        if color is not None and (not isinstance(color, str) or not HEX_COLOR_RE.fullmatch(color)):
            raise SiteError(f"listing.json {color_key} must be a #RRGGBB hex color")
    tags = listing.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise SiteError("listing.json tags must be a list of strings")
    return listing


def validate_report(report: dict[str, Any]) -> dict[str, Any]:
    schema = report.get("schema")
    if type(schema) is not int or schema != REPORT_SCHEMA_VERSION:
        raise SiteError(f"unsupported report schema {schema!r}")
    for key in ("reviewer", "summary", "fifi_rev", "backend", "device", "created_at"):
        val = report.get(key)
        if not isinstance(val, str) or not val.strip():
            raise SiteError(f"report missing non-empty string field {key!r}")
    validate_iso_timestamp(report["created_at"], "report.created_at")
    if report.get("verdict") not in VALID_VERDICTS:
        raise SiteError(f"invalid report verdict {report.get('verdict')!r}")
    return report


def pick_colors(slug: str) -> tuple[str, str]:
    digest = hashlib.sha256(slug.encode("utf-8")).digest()
    return PALETTE[digest[0] % len(PALETTE)]


def load_cassette_entry(entry_dir: Path, fallback_idx: int) -> dict[str, Any]:
    if entry_dir.is_symlink():
        raise SiteError(f"cassette directory must not be a symlink: {entry_dir}")
    slug = validate_slug(entry_dir.name)
    card_path = entry_dir / "card.json"
    listing_path = entry_dir / "listing.json"
    if not card_path.is_file() or card_path.is_symlink():
        raise SiteError(f"missing regular file {card_path}")
    if not listing_path.is_file() or listing_path.is_symlink():
        raise SiteError(f"missing regular file {listing_path}")

    card = validate_card_metadata(read_json_object(card_path, "card.json"))
    listing = validate_listing(read_json_object(listing_path, "listing.json"), slug)

    reports: list[dict[str, Any]] = []
    reports_dir = entry_dir / "reports"
    if reports_dir.is_dir() and not reports_dir.is_symlink():
        for report_path in sorted(reports_dir.glob("*.json")):
            if report_path.is_symlink():
                raise SiteError(f"report file must not be a symlink: {report_path}")
            reports.append(validate_report(read_json_object(report_path, "report")))
    reports.sort(key=lambda r: r["created_at"], reverse=True)

    default_accent, default_bg = pick_colors(slug)
    return {
        "slug": slug,
        "name": card["name"],
        "version": card["version"],
        "author": listing["author"],
        "summary": listing["summary"],
        "specialty": listing.get("specialty") or card["specialist_mode"],
        "specialist_mode": card["specialist_mode"],
        "capabilities": card["capabilities"],
        "base_label": listing.get("base_label") or card["base_model"].get("model_id") or card["base_model"].get("arch"),
        "base_revision": listing.get("base_revision"),
        "quantization": listing.get("quantization"),
        "shard_layout": listing.get("shard_layout"),
        "base_model": card["base_model"],
        "manifest_file": card["manifest_file"],
        "manifest_sha256": card["manifest_sha256"],
        "payload_file": card["payload_file"],
        "payload_sha256": card["payload_sha256"],
        "patch_bytes": card.get("patch_bytes"),
        "modified_tensors": card["modified_tensors"],
        "datasets": card["datasets"],
        "license_flags": card["license_flags"],
        "training": card["training"],
        "evaluation": card["evaluation"],
        "qualification": card["qualification"],
        "tags": listing.get("tags", []),
        "distribution": listing.get("distribution", "metadata_only"),
        "download_url": listing.get("download_url"),
        "status": listing.get("status", "published"),
        "withdrawn_reason": listing.get("withdrawn_reason"),
        "withdrawn_at": listing.get("withdrawn_at"),
        "published_at": listing["published_at"],
        "code": listing.get("code") or f"F-{fallback_idx:02d}",
        "accent": listing.get("accent") or default_accent,
        "bg": listing.get("bg") or default_bg,
        "reports": reports,
    }


def collect_catalog_entries(root: Path) -> list[dict[str, Any]]:
    cassettes_dir = root / "cassettes"
    if not cassettes_dir.is_dir():
        return []
    dirs = sorted(p for p in cassettes_dir.iterdir() if p.is_dir() or p.is_symlink())
    entries = [load_cassette_entry(entry_dir, idx + 1) for idx, entry_dir in enumerate(dirs)]
    entries.sort(key=lambda e: e["slug"])
    entries.sort(key=lambda e: e["published_at"], reverse=True)
    return entries


def render_sitemap_xml(lastmod: str) -> str:
    rows = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for path in SITEMAP_PATHS:
        rows.append("  <url>")
        rows.append(f"    <loc>{BASE_URL}{path}</loc>")
        rows.append(f"    <lastmod>{lastmod}</lastmod>")
        rows.append("  </url>")
    rows.append("</urlset>")
    return "\n".join(rows) + "\n"


def build_catalog(root: Path, generated_at: str | None = None) -> dict[str, Any]:
    entries = collect_catalog_entries(root)
    catalog_path = root / "site" / "cassettes" / "catalog.json"
    timestamp = generated_at
    if timestamp is None and catalog_path.is_file():
        try:
            existing = read_json_object(catalog_path, "catalog.json")
            if existing.get("schema") == CATALOG_SCHEMA_VERSION and existing.get("cassettes") == entries:
                existing_ts = existing.get("generated_at")
                if isinstance(existing_ts, str) and existing_ts.strip():
                    timestamp = existing_ts
        except SiteError:
            pass
    effective_ts = timestamp or utc_now_iso()
    catalog = {
        "schema": CATALOG_SCHEMA_VERSION,
        "generated_at": effective_ts,
        "cassettes": entries,
    }
    atomic_write_json(catalog_path, catalog)

    sitemap_path = root / "site" / "sitemap.xml"
    lastmod = effective_ts[:10]
    atomic_write_text(sitemap_path, render_sitemap_xml(lastmod))
    return catalog


def validate_site(root: Path) -> None:
    site_dir = root / "site"
    for rel in REQUIRED_SITE_FILES:
        target = site_dir / rel
        if target.is_symlink() or not target.is_file():
            raise SiteError(f"missing required regular site file: {target}")

    for path in sorted(site_dir.rglob("*")):
        if path.is_symlink():
            raise SiteError(f"symlink is forbidden under site/: {path}")
        if not path.is_file() or path.suffix not in {".html", ".css", ".js", ".json", ".xml", ".txt"}:
            continue
        text = path.read_text(encoding="utf-8")
        lowered = text.lower()
        for forbidden in FORBIDDEN_DEMO_STRINGS:
            if forbidden.lower() in lowered:
                raise SiteError(f"forbidden demo/prototype text {forbidden!r} found in {path}")
        if path.suffix == ".html":
            scanner = _HtmlSecurityScanner(path)
            scanner.feed(text)
            scanner.close()

    entries = collect_catalog_entries(root)
    catalog_path = site_dir / "cassettes" / "catalog.json"
    catalog = read_json_object(catalog_path, "catalog.json")
    if type(catalog.get("schema")) is not int or catalog.get("schema") != CATALOG_SCHEMA_VERSION:
        raise SiteError(f"invalid catalog.json schema: {catalog.get('schema')!r}")
    if catalog.get("cassettes") != entries:
        raise SiteError("site/cassettes/catalog.json is out of date; run 'cassette_ctl.py build'")


def cmd_add(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    card_path = Path(args.card).resolve()
    card = validate_card_metadata(read_json_object(card_path, "card.json"))
    slug = validate_slug(args.slug) if args.slug else derive_slug(card["name"], card["version"])
    validate_distribution(args.distribution, args.download_url, "published")

    for color_name, color_val in (("accent", args.accent), ("bg", args.bg)):
        if color_val and not HEX_COLOR_RE.fullmatch(color_val):
            raise SiteError(f"--{color_name} must be a #RRGGBB hex color")

    dest_dir = root / "cassettes" / slug
    if dest_dir.exists():
        raise SiteError(f"cassette {slug!r} already exists at {dest_dir}")

    listing: dict[str, Any] = {
        "schema": LISTING_SCHEMA_VERSION,
        "slug": slug,
        "author": args.author.strip(),
        "summary": args.summary.strip(),
        "specialty": (args.specialty or card["specialist_mode"]).strip(),
        "base_label": args.base_label.strip() if args.base_label else None,
        "base_revision": args.base_revision.strip() if args.base_revision else None,
        "quantization": args.quantization.strip() if args.quantization else None,
        "shard_layout": args.shard_layout.strip() if args.shard_layout else None,
        "tags": [t.strip() for t in (args.tag or []) if t.strip()],
        "distribution": args.distribution,
        "download_url": args.download_url,
        "status": "published",
        "withdrawn_reason": None,
        "withdrawn_at": None,
        "published_at": args.published_at or utc_now_iso(),
        "code": args.code.strip() if args.code else None,
        "accent": args.accent,
        "bg": args.bg,
    }
    validate_listing(listing, slug)

    dest_dir.mkdir(parents=True, exist_ok=False)
    atomic_write_json(dest_dir / "card.json", card)
    atomic_write_json(dest_dir / "listing.json", listing)
    build_catalog(root)
    print(f"added cassette {slug!r} and rebuilt catalog.json")
    return 0


def cmd_add_report(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    slug = validate_slug(args.slug)
    entry_dir = root / "cassettes" / slug
    if not entry_dir.is_dir() or entry_dir.is_symlink():
        raise SiteError(f"unknown cassette {slug!r}")

    if args.file:
        report = read_json_object(Path(args.file), "report")
        report.setdefault("schema", REPORT_SCHEMA_VERSION)
        report.setdefault("created_at", utc_now_iso())
    else:
        missing = [
            flag
            for flag, val in (
                ("--reviewer", args.reviewer),
                ("--verdict", args.verdict),
                ("--summary", args.summary),
                ("--fifi-rev", args.fifi_rev),
                ("--backend", args.backend),
                ("--device", args.device),
            )
            if not val
        ]
        if missing:
            raise SiteError(f"add-report requires --file or all of {', '.join(missing)}")
        report = {
            "schema": REPORT_SCHEMA_VERSION,
            "reviewer": args.reviewer.strip(),
            "verdict": args.verdict,
            "summary": args.summary.strip(),
            "fifi_rev": args.fifi_rev.strip(),
            "backend": args.backend.strip(),
            "device": args.device.strip(),
            "base_build": args.base_build.strip() if args.base_build else None,
            "regressions": args.regressions.strip() if args.regressions else None,
            "created_at": args.created_at or utc_now_iso(),
        }

    validate_report(report)
    safe_reviewer = re.sub(r"[^a-z0-9-]+", "-", report["reviewer"].lower()).strip("-") or "reviewer"
    stamp = re.sub(r"[^0-9T]+", "", report["created_at"])[:15] or "report"
    reports_dir = entry_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = reports_dir / f"{stamp}-{safe_reviewer}.json"
    suffix = 2
    while report_path.exists():
        report_path = reports_dir / f"{stamp}-{safe_reviewer}-{suffix}.json"
        suffix += 1
    atomic_write_json(report_path, report)
    build_catalog(root)
    print(f"added report {report_path.name} to {slug!r} and rebuilt catalog.json")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    entries = collect_catalog_entries(root)
    if not entries:
        print("No cassettes published.")
        return 0
    for item in entries:
        print(
            f"{item['slug']:<28} v{item['version']:<10} @{item['author']:<14} "
            f"{item['status']:<10} {item['distribution']:<18} reports={len(item['reports'])}"
        )
    return 0


def cmd_withdraw(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    slug = validate_slug(args.slug)
    listing_path = root / "cassettes" / slug / "listing.json"
    if not listing_path.is_file() or listing_path.is_symlink():
        raise SiteError(f"unknown cassette {slug!r}")
    listing = read_json_object(listing_path, "listing.json")
    listing["status"] = "withdrawn"
    listing["withdrawn_reason"] = args.reason.strip()
    listing["withdrawn_at"] = utc_now_iso()
    listing["distribution"] = "metadata_only"
    listing["download_url"] = None
    validate_listing(listing, slug)
    atomic_write_json(listing_path, listing)
    build_catalog(root)
    print(f"withdrew cassette {slug!r} and rebuilt catalog.json")
    return 0


def cmd_remove(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    slug = validate_slug(args.slug)
    entry_dir = root / "cassettes" / slug
    if entry_dir.is_symlink() or not entry_dir.is_dir():
        raise SiteError(f"unknown cassette {slug!r}")
    shutil.rmtree(entry_dir)
    build_catalog(root)
    print(f"removed cassette {slug!r} and rebuilt catalog.json")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    catalog = build_catalog(root, generated_at=args.generated_at)
    print(f"built site/cassettes/catalog.json and site/sitemap.xml ({len(catalog['cassettes'])} cassettes)")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    validate_site(root)
    count = len(collect_catalog_entries(root))
    print(f"site validation passed ({count} cassettes, zero demo data)")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    site_dir = root / "site"
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site_dir))
    with http.server.ThreadingHTTPServer((args.host, args.port), handler) as server:
        print(f"serving {site_dir} at http://{args.host}:{args.port}/")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        default=str(default_root()),
        help="Path to the fifillm.com repository root",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="Add a cassette from a validated v1 card.json")
    p_add.add_argument("--card", required=True)
    p_add.add_argument("--author", required=True)
    p_add.add_argument("--summary", required=True)
    p_add.add_argument("--slug")
    p_add.add_argument("--specialty")
    p_add.add_argument("--base-label")
    p_add.add_argument("--base-revision")
    p_add.add_argument("--quantization")
    p_add.add_argument("--shard-layout")
    p_add.add_argument("--tag", action="append")
    p_add.add_argument("--distribution", choices=VALID_DISTRIBUTIONS, default="metadata_only")
    p_add.add_argument("--download-url")
    p_add.add_argument("--published-at")
    p_add.add_argument("--code")
    p_add.add_argument("--accent")
    p_add.add_argument("--bg")
    p_add.set_defaults(func=cmd_add)

    p_rep = sub.add_parser("add-report", help="Add an evaluation report for a cassette")
    p_rep.add_argument("slug")
    p_rep.add_argument("--file")
    p_rep.add_argument("--reviewer")
    p_rep.add_argument("--verdict", choices=VALID_VERDICTS)
    p_rep.add_argument("--summary")
    p_rep.add_argument("--fifi-rev")
    p_rep.add_argument("--backend")
    p_rep.add_argument("--device")
    p_rep.add_argument("--base-build")
    p_rep.add_argument("--regressions")
    p_rep.add_argument("--created-at")
    p_rep.set_defaults(func=cmd_add_report)

    p_list = sub.add_parser("list", help="List published and withdrawn cassettes")
    p_list.set_defaults(func=cmd_list)

    p_wd = sub.add_parser("withdraw", help="Withdraw a cassette and remove any download URL")
    p_wd.add_argument("slug")
    p_wd.add_argument("--reason", required=True)
    p_wd.set_defaults(func=cmd_withdraw)

    p_rm = sub.add_parser("remove", help="Remove a cassette directory and rebuild catalog")
    p_rm.add_argument("slug")
    p_rm.set_defaults(func=cmd_remove)

    p_build = sub.add_parser("build", help="Rebuild site/cassettes/catalog.json and sitemap.xml")
    p_build.add_argument("--generated-at")
    p_build.set_defaults(func=cmd_build)

    p_val = sub.add_parser("validate", help="Validate site files, CSP hygiene, and catalog")
    p_val.set_defaults(func=cmd_validate)

    p_srv = sub.add_parser("serve", help="Serve site/ locally for preview")
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=8080)
    p_srv.set_defaults(func=cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (SiteError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
