#!/usr/bin/env python3
"""Build the static fifillm.com/docs/ portal and OpenAPI 3.1 API reference.

Reads public Diataxis documentation and api/openapi.yaml exclusively from the
public fifi repository (/home/dan/git/fifi-public by default) and emits static,
CSP-safe HTML, CSS/JS-wired pages, downloadable OpenAPI specs, and a local
search index under site/docs/.
"""

from __future__ import annotations

import argparse
import dataclasses
import html
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import markdown
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE = Path("/home/dan/git/fifi-public")
SITE_DIR = REPO_ROOT / "site"
DOCS_OUT = SITE_DIR / "docs"
PUBLIC_BASE = "https://fifillm.com"
GITHUB_BLOB_BASE = "https://github.com/zbrdc/fifi/blob/main"
GA_MEASUREMENT_ID = "G-M5EQJ1ZFLM"
DOC_DATE = "2026-12-30"
HTTP_METHODS = ("get", "post", "put", "patch", "delete", "head", "options")

# Explicit Diataxis navigation order covering all 21 public doc/ pages.
NAV_GROUPS: tuple[tuple[str, tuple[tuple[str, str, str], ...]], ...] = (
    (
        "Start",
        (
            ("overview", "Overview", "/docs/"),
            ("doc/getting-started.md", "Getting started", "/docs/getting-started/"),
            ("api", "API Reference (OpenAPI)", "/docs/api/"),
        ),
    ),
    (
        "Reference",
        (
            ("doc/reference/http-api.md", "HTTP API guide", "/docs/reference/http-api/"),
            ("doc/reference/configuration.md", "Configuration file", "/docs/reference/configuration/"),
            ("doc/reference/environment.md", "Environment variables", "/docs/reference/environment/"),
            ("doc/reference/models.md", "Models", "/docs/reference/models/"),
        ),
    ),
    (
        "How-to guides",
        (
            ("doc/how-to/serve-a-model.md", "Serve without a config", "/docs/how-to/serve-a-model/"),
            ("doc/how-to/clients.md", "Connect a client", "/docs/how-to/clients/"),
            ("doc/how-to/web-ui.md", "Use the web UI", "/docs/how-to/web-ui/"),
            ("doc/how-to/diagnostics.md", "Diagnostics & doctor", "/docs/how-to/diagnostics/"),
            ("doc/how-to/single-gpu-residency.md", "Share one GPU", "/docs/how-to/single-gpu-residency/"),
            ("doc/how-to/qwen36.md", "Run Qwen3.6", "/docs/how-to/qwen36/"),
            ("doc/how-to/nemotron.md", "Run Nemotron 3.5 Super", "/docs/how-to/nemotron/"),
            ("doc/how-to/flint.md", "Run Flint", "/docs/how-to/flint/"),
            ("doc/how-to/inkling.md", "Run Inkling (Mac)", "/docs/how-to/inkling/"),
            ("doc/how-to/inkling-loop.md", "Run Inkling (CPU/CUDA)", "/docs/how-to/inkling-loop/"),
        ),
    ),
    (
        "Explanation",
        (
            ("doc/explanation/architecture.md", "Architecture", "/docs/explanation/architecture/"),
            ("doc/explanation/memory.md", "Memory planning", "/docs/explanation/memory/"),
            ("doc/explanation/prefix-reuse.md", "Prefix & state reuse", "/docs/explanation/prefix-reuse/"),
            ("doc/explanation/benchmarks.md", "Benchmarks", "/docs/explanation/benchmarks/"),
            ("doc/explanation/kld-vs-llamacpp.md", "KLD vs llama.cpp", "/docs/explanation/kld-vs-llamacpp/"),
            ("doc/explanation/status.md", "Current status", "/docs/explanation/status/"),
        ),
    ),
)

API_GROUPS: tuple[tuple[str, str, str], ...] = (
    ("health", "Health & Readiness", "Liveness, readiness, and Prometheus metrics exposition."),
    ("models", "Models & System", "Loaded model inventory, host capabilities, and loopback web sessions."),
    ("inference", "Inference", "OpenAI-compatible Chat, Completions, stateless Responses, and Anthropic Messages endpoints."),
    ("decision", "Decision & Scoring", "Structured classification decisions and conditional token/sequence scoring."),
    ("tokens", "Tokenization & Utilities", "Tokenize, detokenize, render chat templates, and spell-check helpers."),
    ("observability", "Observability & Traces", "Sampler traces, GPU telemetry, request logs, server events, and MoE routing traces."),
    ("engines", "Engines & SLO", "Runtime engine lifecycle, SLO controls, staging, and MoE routing-heat counters."),
    ("cassettes", "MoE Cassettes", "Inspect, register, select, and unload reversible MoE expert patches."),
    ("hf", "Hugging Face Hub", "Hub search, file listings, local cache inspection, and download jobs."),
)

HREF_RE = re.compile(r'href="([^"]+)"')
SRC_RE = re.compile(r'(src|srcset)="([^"]+)"')
TAG_RE = re.compile(r"<[^>]+>")
NON_SLUG_RE = re.compile(r"[^a-z0-9\s_-]+")
SPACE_RE = re.compile(r"\s+")
CODE_BLOCK_RE = re.compile(r"<pre><code([^>]*)>(.*?)</code></pre>", re.DOTALL)
TABLE_RE = re.compile(r"<table>(.*?)</table>", re.DOTALL)
STYLE_ALIGN_RE = re.compile(r'\s+style="text-align:\s*(left|right|center);?"')


def strip_inline_table_align(html_fragment: str) -> str:
    return STYLE_ALIGN_RE.sub(lambda m: f' class="align-{m.group(1)}"', html_fragment)


@dataclasses.dataclass(frozen=True)
class NavItem:
    key: str
    label: str
    url: str
    group: str


def flat_nav_items() -> list[NavItem]:
    items: list[NavItem] = []
    for group_name, entries in NAV_GROUPS:
        for key, label, url in entries:
            items.append(NavItem(key=key, label=label, url=url, group=group_name))
    return items


def doc_url_map() -> dict[str, str]:
    return {item.key: item.url for item in flat_nav_items() if item.key.endswith(".md")}


def gh_slugify(value: str, separator: str = "-") -> str:
    """Match GitHub-style heading anchors closely for cross-document #fragments."""
    text = value.lower().strip()
    text = NON_SLUG_RE.sub("", text)
    text = text.replace(" ", separator)
    return re.sub(rf"{re.escape(separator)}+", separator, text).strip(separator) or "section"


def strip_html(fragment: str) -> str:
    return html.unescape(SPACE_RE.sub(" ", TAG_RE.sub(" ", fragment)).strip())


def truncate(text: str, limit: int = 160) -> str:
    clean = SPACE_RE.sub(" ", text).strip()
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def api_category(path: str) -> str:
    if path in ("/health", "/ready", "/metrics"):
        return "health"
    if path in ("/v1/models", "/v1/system", "/v1/web-session"):
        return "models"
    if path in (
        "/v1/chat/completions",
        "/v1/completions",
        "/v1/responses",
        "/v1/messages",
        "/v1/messages/count_tokens",
    ):
        return "inference"
    if path in ("/v1/decision", "/v1/score"):
        return "decision"
    if path in ("/v1/token/encode", "/v1/token/decode", "/v1/apply-template", "/v1/spell-check"):
        return "tokens"
    if path in (
        "/v1/sampler-trace",
        "/v1/telemetry",
        "/v1/recent-requests",
        "/v1/logs",
        "/v1/route-trace",
    ):
        return "observability"
    if path.startswith("/v1/hf/"):
        return "hf"
    if "cassettes" in path:
        return "cassettes"
    return "engines"


def op_anchor(method: str, path: str) -> str:
    raw = f"{method.lower()}-{path.strip('/').replace('/', '-').replace('{', '').replace('}', '')}"
    return re.sub(r"[^a-z0-9-]+", "-", raw).strip("-")


def schema_anchor(name: str) -> str:
    return "schema-" + re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")


def resolve_ref(spec: dict[str, Any], node: Any) -> tuple[Any, str | None]:
    """Resolve one local OpenAPI #/components/... $ref."""
    if not isinstance(node, dict) or "$ref" not in node:
        return node, None
    ref = str(node["$ref"])
    if not ref.startswith("#/"):
        return node, None
    cur: Any = spec
    parts = ref[2:].split("/")
    for part in parts:
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return node, parts[-1]
    return cur, parts[-1]


def schema_type_label(spec: dict[str, Any], schema: Any, depth: int = 0) -> str:
    if not isinstance(schema, dict) or depth > 4:
        return "any"
    resolved, ref_name = resolve_ref(spec, schema)
    if ref_name and ref_name in spec.get("components", {}).get("schemas", {}):
        return ref_name
    if not isinstance(resolved, dict):
        return "any"
    if "oneOf" in resolved:
        parts = [schema_type_label(spec, s, depth + 1) for s in resolved["oneOf"][:4]]
        return " | ".join(parts) + (" | …" if len(resolved["oneOf"]) > 4 else "")
    if "anyOf" in resolved:
        parts = [schema_type_label(spec, s, depth + 1) for s in resolved["anyOf"][:4]]
        return " | ".join(parts) + (" | …" if len(resolved["anyOf"]) > 4 else "")
    t = resolved.get("type")
    if isinstance(t, list):
        return " | ".join(str(x) for x in t)
    if t == "array":
        item_t = schema_type_label(spec, resolved.get("items", {}), depth + 1)
        return f"array[{item_t}]"
    if "enum" in resolved and not t:
        return "enum"
    fmt = resolved.get("format")
    if t and fmt:
        return f"{t} ({fmt})"
    if t:
        return str(t)
    if "properties" in resolved:
        return "object"
    return "any"


def render_markdown_fragment(text: str) -> str:
    if not text:
        return ""
    md = markdown.Markdown(extensions=["tables", "fenced_code"])
    rendered = strip_inline_table_align(md.convert(text))
    rendered = TABLE_RE.sub(lambda m: f'<div class="docs-table-wrap"><table>{m.group(1)}</table></div>', rendered)
    rendered = CODE_BLOCK_RE.sub(
        lambda m: f'<div class="docs-code-block"><pre><code{m.group(1)}>{m.group(2)}</code></pre></div>',
        rendered,
    )
    return rendered


def render_inline_type_html(spec: dict[str, Any], schema: Any) -> str:
    label = schema_type_label(spec, schema)
    schemas = spec.get("components", {}).get("schemas", {})
    if isinstance(schema, dict) and "$ref" in schema:
        _, ref_name = resolve_ref(spec, schema)
        if ref_name and ref_name in schemas:
            return f'<a class="api-schema-link" href="#{esc(schema_anchor(ref_name))}">{esc(ref_name)}</a>'
    if label in schemas:
        return f'<a class="api-schema-link" href="#{esc(schema_anchor(label))}">{esc(label)}</a>'
    return f"<code>{esc(label)}</code>"


def collect_schema_constraints(schema: dict[str, Any]) -> str:
    notes: list[str] = []
    if "default" in schema:
        notes.append(f"default: <code>{esc(json.dumps(schema['default']))}</code>")
    if "enum" in schema:
        vals = ", ".join(f"<code>{esc(json.dumps(v))}</code>" for v in schema["enum"][:8])
        suffix = ", …" if len(schema["enum"]) > 8 else ""
        notes.append(f"enum: {vals}{suffix}")
    if "minimum" in schema:
        notes.append(f"min: {esc(schema['minimum'])}")
    if "maximum" in schema:
        notes.append(f"max: {esc(schema['maximum'])}")
    if "minLength" in schema:
        notes.append(f"minLength: {esc(schema['minLength'])}")
    if "maxLength" in schema:
        notes.append(f"maxLength: {esc(schema['maxLength'])}")
    if "nullable" in schema and schema["nullable"]:
        notes.append("nullable")
    return "; ".join(notes)


def render_schema_properties(
    spec: dict[str, Any],
    schema: Any,
    *,
    seen: frozenset[str] = frozenset(),
    depth: int = 0,
) -> str:
    if not isinstance(schema, dict) or depth > 3:
        return ""
    resolved, ref_name = resolve_ref(spec, schema)
    if ref_name:
        if ref_name in seen:
            return f'<p class="api-muted">Recursive reference to <code>{esc(ref_name)}</code>.</p>'
        seen = seen | {ref_name}
    if not isinstance(resolved, dict):
        return ""
    if resolved.get("type") == "array" and isinstance(resolved.get("items"), dict):
        return (
            f'<p class="api-muted">Array items: {render_inline_type_html(spec, resolved["items"])}</p>'
            + render_schema_properties(spec, resolved["items"], seen=seen, depth=depth + 1)
        )
    props = resolved.get("properties")
    if not isinstance(props, dict) or not props:
        for combiner in ("oneOf", "anyOf", "allOf"):
            variants = resolved.get(combiner)
            if isinstance(variants, list) and variants:
                chips = " · ".join(render_inline_type_html(spec, v) for v in variants[:6])
                return f'<p class="api-muted">{esc(combiner)}: {chips}</p>'
        desc = resolved.get("description")
        if desc:
            return f'<div class="api-desc">{render_markdown_fragment(str(desc))}</div>'
        return ""
    required = set(resolved.get("required") or [])
    rows: list[str] = []
    for prop_name, prop_schema in props.items():
        if not isinstance(prop_schema, dict):
            continue
        p_res, _ = resolve_ref(spec, prop_schema)
        p_dict = p_res if isinstance(p_res, dict) else prop_schema
        req_badge = ' <span class="api-req">required</span>' if prop_name in required else ""
        type_html = render_inline_type_html(spec, prop_schema)
        desc_raw = prop_schema.get("description") or p_dict.get("description") or ""
        constraints = collect_schema_constraints(p_dict)
        desc_html = render_markdown_fragment(str(desc_raw)) if desc_raw else ""
        if constraints:
            desc_html += f'<div class="api-constraints">{constraints}</div>'
        rows.append(
            f"<tr><td><code>{esc(prop_name)}</code>{req_badge}</td>"
            f"<td>{type_html}</td>"
            f"<td>{desc_html or '<span class=\"api-muted\">—</span>'}</td></tr>"
        )
    return (
        '<div class="docs-table-wrap"><table class="api-table">'
        "<thead><tr><th>Field</th><th>Type</th><th>Description</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def example_from_schema(
    spec: dict[str, Any],
    schema: Any,
    *,
    seen: frozenset[str] = frozenset(),
    depth: int = 0,
) -> Any:
    if not isinstance(schema, dict) or depth > 3:
        return None
    if "example" in schema:
        return schema["example"]
    resolved, ref_name = resolve_ref(spec, schema)
    if ref_name:
        if ref_name in seen:
            return {}
        seen = seen | {ref_name}
    if not isinstance(resolved, dict):
        return None
    if "example" in resolved:
        return resolved["example"]
    if "default" in resolved:
        return resolved["default"]
    if "enum" in resolved and resolved["enum"]:
        return resolved["enum"][0]
    t = resolved.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), t[0] if t else "string")
    if t == "object" or "properties" in resolved:
        out: dict[str, Any] = {}
        req = list(resolved.get("required") or [])
        props = resolved.get("properties") or {}
        keys = req if req else list(props.keys())[:4]
        for k in keys[:6]:
            if k in props:
                out[k] = example_from_schema(spec, props[k], seen=seen, depth=depth + 1)
        return out
    if t == "array":
        item = example_from_schema(spec, resolved.get("items", {}), seen=seen, depth=depth + 1)
        return [item] if item is not None else []
    if t == "integer":
        return 1
    if t == "number":
        return 0.7
    if t == "boolean":
        return True
    if t == "string":
        return "string"
    if "oneOf" in resolved and resolved["oneOf"]:
        return example_from_schema(spec, resolved["oneOf"][0], seen=seen, depth=depth + 1)
    return None


def build_curl_example(spec: dict[str, Any], method: str, path: str, op: dict[str, Any]) -> str:
    url = f"http://127.0.0.1:18791{path}"
    lines = [f"curl -sS -X {method.upper()} {url}"]
    security = op.get("security") if "security" in op else spec.get("security", [])
    if security:
        lines.append('  -H "Authorization: Bearer $FIFI_API_KEY"')
    body = op.get("requestBody")
    if isinstance(body, dict):
        body_res, _ = resolve_ref(spec, body)
        content = body_res.get("content", {}) if isinstance(body_res, dict) else {}
        json_media = content.get("application/json")
        if isinstance(json_media, dict):
            lines.append('  -H "Content-Type: application/json"')
            example = json_media.get("example")
            if example is None and isinstance(json_media.get("examples"), dict):
                first = next(iter(json_media["examples"].values()), None)
                if isinstance(first, dict):
                    example = first.get("value")
            if example is None:
                example = example_from_schema(spec, json_media.get("schema", {}))
            if example is not None:
                dumped = json.dumps(example, indent=2)
                lines.append(f"  -d '{dumped}'")
    return " \\\n".join(lines)


def auth_label(spec: dict[str, Any], op: dict[str, Any]) -> tuple[str, bool]:
    security = op.get("security") if "security" in op else spec.get("security", [])
    if not security:
        return "Public", False
    schemes: list[str] = []
    for req in security:
        if isinstance(req, dict):
            for name in req:
                if name == "apiKey":
                    schemes.append("Bearer")
                elif name == "apiKeyHeader":
                    schemes.append("x-api-key")
                else:
                    schemes.append(name)
    deduped = list(dict.fromkeys(schemes))
    return " / ".join(deduped) if deduped else "API key", True


def rewrite_doc_links(html_body: str, rel_source: str, url_map: dict[str, str]) -> str:
    source_path = Path(rel_source)

    def replace_href(match: re.Match[str]) -> str:
        raw_href = html.unescape(match.group(1))
        if raw_href.startswith(("http://", "https://", "mailto:", "#", "/")):
            return match.group(0)
        parts = urlsplit(raw_href)
        target_rel = parts.path
        if not target_rel:
            return match.group(0)
        resolved = Path(*((source_path.parent / target_rel).parts))
        # Normalize '..' segments without hitting filesystem.
        norm_parts: list[str] = []
        for seg in resolved.parts:
            if seg in ("", "."):
                continue
            if seg == "..":
                if norm_parts:
                    norm_parts.pop()
            else:
                norm_parts.append(seg)
        norm = "/".join(norm_parts)
        if norm in url_map:
            new_url = urlunsplit(("", "", url_map[norm], parts.query, parts.fragment))
            return f'href="{esc(new_url)}"'
        if norm == "api/openapi.yaml":
            return 'href="/docs/api/"'
        if norm.startswith("engine/") or norm.startswith("api/"):
            return f'href="{esc(f"{GITHUB_BLOB_BASE}/{norm}")}"'
        raise RuntimeError(f"Unmapped relative link in {rel_source}: {raw_href!r} -> {norm!r}")

    return HREF_RE.sub(replace_href, html_body)


def rewrite_doc_assets(
    html_body: str,
    rel_source: str,
    source_root: Path,
    copied_assets: dict[Path, str],
) -> str:
    source_path = Path(rel_source)

    def replace_src(match: re.Match[str]) -> str:
        attr = match.group(1)
        raw_val = html.unescape(match.group(2))
        if raw_val.startswith(("http://", "https://", "data:", "/")):
            return match.group(0)
        parts = urlsplit(raw_val)
        resolved = Path(*((source_path.parent / parts.path).parts))
        norm_parts: list[str] = []
        for seg in resolved.parts:
            if seg in ("", "."):
                continue
            if seg == "..":
                if norm_parts:
                    norm_parts.pop()
            else:
                norm_parts.append(seg)
        norm = "/".join(norm_parts)
        asset_file = source_root / norm
        if not asset_file.is_file():
            raise RuntimeError(f"Missing relative asset in {rel_source}: {raw_val!r} -> {norm!r}")
        rel_out = Path(norm)
        if rel_out not in copied_assets:
            copied_assets[rel_out] = asset_file.read_text(encoding="utf-8")
        new_url = urlunsplit(("", "", f"/docs/{norm}", parts.query, parts.fragment))
        return f'{attr}="{esc(new_url)}"'

    return SRC_RE.sub(replace_src, html_body)


DOC_COPY_REPLACEMENTS = (
    ("## 1. Install Rust", "## 1. Install the toolchain"),
    (
        "fifi uses Rust. Install the Rust toolchain with `rustup`:",
        "fifi builds from source. Install the pinned toolchain with `rustup`:",
    ),
    (
        "The repository pins the exact Rust version it needs.",
        "The repository pins the exact toolchain version it needs.",
    ),
    (
        "The repository also pins the Rust toolchain (1.98.1).",
        "The repository also pins the toolchain (1.98.1).",
    ),
)


def render_markdown_doc(
    source_root: Path,
    rel_source: str,
    url_map: dict[str, str],
    copied_assets: dict[Path, str],
) -> tuple[str, str, str, list[tuple[int, str, str]], list[str]]:
    """Convert one public markdown document into HTML body, title, description, TOC, and headings."""
    md_path = source_root / rel_source
    raw = md_path.read_text(encoding="utf-8")
    md = markdown.Markdown(
        extensions=["tables", "fenced_code", "toc"],
        extension_configs={"toc": {"slugify": gh_slugify, "toc_depth": "2-3"}},
    )
    # Site presentation filter: describe what fifi does, not its implementation language.
    # The language stays in the source repository on GitHub.
    for old, new in DOC_COPY_REPLACEMENTS:
        raw = raw.replace(old, new)
    body = strip_inline_table_align(md.convert(raw))
    body = rewrite_doc_links(body, rel_source, url_map)
    body = rewrite_doc_assets(body, rel_source, source_root, copied_assets)
    body = TABLE_RE.sub(lambda m: f'<div class="docs-table-wrap"><table>{m.group(1)}</table></div>', body)
    body = CODE_BLOCK_RE.sub(
        lambda m: f'<div class="docs-code-block"><pre><code{m.group(1)}>{m.group(2)}</code></pre></div>',
        body,
    )

    h1_match = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.DOTALL)
    title = strip_html(h1_match.group(1)) if h1_match else Path(rel_source).stem
    first_p = re.search(r"<p>(.*?)</p>", body, re.DOTALL)
    description = truncate(strip_html(first_p.group(1)), 158) if first_p else f"Documentation for {title} in fifi."

    toc_entries: list[tuple[int, str, str]] = []
    search_headings: list[str] = []
    for token in getattr(md, "toc_tokens", []):
        if token["level"] == 1:
            for child in token.get("children", []):
                toc_entries.append((child["level"], child["name"], child["id"]))
                search_headings.append(child["name"])
                for grand in child.get("children", []):
                    if grand["level"] <= 3:
                        toc_entries.append((grand["level"], grand["name"], grand["id"]))
                        search_headings.append(grand["name"])
        elif token["level"] in (2, 3):
            toc_entries.append((token["level"], token["name"], token["id"]))
            search_headings.append(token["name"])
            for child in token.get("children", []):
                if child["level"] <= 3:
                    toc_entries.append((child["level"], child["name"], child["id"]))
                    search_headings.append(child["name"])
    return body, title, description, toc_entries, search_headings


def render_sidebar(active_url: str) -> str:
    sections: list[str] = []
    for group_name, entries in NAV_GROUPS:
        links = []
        for _key, label, url in entries:
            current = ' aria-current="page" class="active"' if url == active_url else ""
            links.append(f'<li><a href="{esc(url)}"{current}>{esc(label)}</a></li>')
        sections.append(
            f'<div class="docs-nav-group"><h2>{esc(group_name)}</h2><ul>{"".join(links)}</ul></div>'
        )
    return (
        '<aside class="docs-sidebar" id="docs-sidebar" aria-label="Documentation navigation">'
        '<div class="docs-search-wrap">'
        '<label class="sr-only" for="docs-search">Search docs and API</label>'
        '<input id="docs-search" type="search" placeholder="Search docs &amp; API…  /" autocomplete="off" data-docs-search>'
        '<div class="docs-search-results" id="docs-search-results" hidden></div>'
        "</div>"
        f'{"".join(sections)}'
        '<div class="docs-nav-group"><h2>Downloads</h2><ul>'
        '<li><a href="/docs/openapi.yaml">OpenAPI 3.1 YAML</a></li>'
        '<li><a href="/docs/openapi.json">OpenAPI 3.1 JSON</a></li>'
        f'<li><a href="{GITHUB_BLOB_BASE}/doc/">GitHub source ↗</a></li>'
        "</ul></div>"
        "</aside>"
    )


def render_toc(entries: list[tuple[int, str, str]]) -> str:
    if not entries:
        return '<aside class="docs-toc" aria-label="On this page"></aside>'
    items = []
    for level, name, anchor in entries:
        cls = "toc-sub" if level >= 3 else "toc-top"
        items.append(f'<li class="{cls}"><a href="#{esc(anchor)}">{esc(name)}</a></li>')
    return (
        '<aside class="docs-toc" aria-label="On this page">'
        "<h2>On this page</h2>"
        f'<ul>{"".join(items)}</ul>'
        "</aside>"
    )


def render_page_shell(
    *,
    title: str,
    meta_title: str,
    description: str,
    canonical_path: str,
    breadcrumb_name: str,
    schema_type: str,
    content_html: str,
    toc_entries: list[tuple[int, str, str]],
    prev_item: NavItem | None,
    next_item: NavItem | None,
    source_link: str | None,
    is_api_page: bool = False,
) -> str:
    canonical = f"{PUBLIC_BASE}{canonical_path}"
    primary_node: dict[str, Any] = {
        "@type": schema_type,
        "name": meta_title,
        "url": canonical,
        "description": description,
        "image": f"{PUBLIC_BASE}/og-card.png",
        "inLanguage": "en",
        "datePublished": DOC_DATE,
        "dateModified": DOC_DATE,
        "author": {
            "@type": "Person",
            "@id": f"{PUBLIC_BASE}/about/#author",
            "name": "Dan Campos",
            "url": f"{PUBLIC_BASE}/about/",
        },
    }
    if schema_type == "TechArticle":
        primary_node["headline"] = meta_title
    ld_graph: list[dict[str, Any]] = [
        primary_node,
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "fifi", "item": f"{PUBLIC_BASE}/"},
                {"@type": "ListItem", "position": 2, "name": "Docs", "item": f"{PUBLIC_BASE}/docs/"},
            ],
        },
    ]
    if canonical_path != "/docs/":
        ld_graph[1]["itemListElement"].append(
            {"@type": "ListItem", "position": 3, "name": breadcrumb_name, "item": canonical}
        )
    ld_json = json.dumps({"@context": "https://schema.org", "@graph": ld_graph}, indent=2)

    pager_parts = []
    if prev_item is not None:
        pager_parts.append(
            f'<a class="docs-pager-link prev" href="{esc(prev_item.url)}">'
            f'<small>← Previous</small><span>{esc(prev_item.label)}</span></a>'
        )
    else:
        pager_parts.append("<span></span>")
    if next_item is not None:
        pager_parts.append(
            f'<a class="docs-pager-link next" href="{esc(next_item.url)}">'
            f'<small>Next →</small><span>{esc(next_item.label)}</span></a>'
        )
    source_html = (
        f'<a class="docs-source-link" href="{esc(source_link)}">View source on GitHub ↗</a>'
        if source_link
        else ""
    )
    crumb_tail = (
        f' <span aria-hidden="true">/</span> <span>{esc(breadcrumb_name)}</span>'
        if canonical_path != "/docs/"
        else ""
    )
    main_cls = "docs-content docs-api-main" if is_api_page else "docs-content"
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{esc(meta_title)}</title>
    <meta name="description" content="{esc(description)}">
    <meta name="author" content="Dan Campos">
    <meta property="article:published_time" content="{DOC_DATE}">
    <meta property="article:modified_time" content="{DOC_DATE}">
    <link rel="canonical" href="{esc(canonical)}">
    <meta property="og:type" content="article">
    <meta property="og:site_name" content="fifi">
    <meta property="og:title" content="{esc(meta_title)}">
    <meta property="og:description" content="{esc(description)}">
    <meta property="og:url" content="{esc(canonical)}">
    <meta property="og:image" content="{PUBLIC_BASE}/og-card.png">
    <meta property="og:image:width" content="1200">
    <meta property="og:image:height" content="630">
    <meta property="og:image:alt" content="fifi mascot peeking over stacked computer chips">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{esc(meta_title)}">
    <meta name="twitter:description" content="{esc(description)}">
    <meta name="twitter:image" content="{PUBLIC_BASE}/og-card.png">
    <link rel="icon" href="/fifi-logo.svg" type="image/svg+xml">
    <link rel="preload" as="image" href="/fifi-logo.svg">
    <meta name="color-scheme" content="light dark">
    <meta name="theme-color" content="#fafafa" media="(prefers-color-scheme: light)">
    <meta name="theme-color" content="#121212" media="(prefers-color-scheme: dark)">
    <script src="/theme.js"></script>
    <script async src="https://www.googletagmanager.com/gtag/js?id={GA_MEASUREMENT_ID}"></script>
    <script src="/analytics.js" defer></script>
    <link rel="stylesheet" href="/styles.css">
    <link rel="stylesheet" href="/docs/docs.css">
    <script src="/docs/docs.js" defer></script>
    <script type="application/ld+json">
{ld_json}
    </script>
  </head>
  <body>
    <header>
      <a href="/"><img src="/fifi-logo.svg" alt="fifi home" width="89" height="45"></a>
      <nav aria-label="Primary">
        <a href="/#models">Models</a>
        <a href="/docs/" aria-current="page">Docs</a>
        <a href="/tools/">Tools</a>
        <a href="/guides/">Guides</a>
        <a href="/cassettes/">Cassettes</a>
      </nav>
      <div class="header-actions">
        <button type="button" class="theme-toggle" data-theme-toggle aria-label="Switch to dark mode" aria-pressed="false" title="Switch to dark mode">
          <svg class="icon-moon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M21 12.79A9 9 0 1 1 11.21 3a7 7 0 0 0 9.79 9.79z"/>
          </svg>
          <svg class="icon-sun" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <circle cx="12" cy="12" r="4"/>
            <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l1.41 1.41"/>
          </svg>
        </button>
        <a class="btn" href="https://github.com/zbrdc/fifi">GitHub ↗</a>
      </div>
    </header>

    <div class="docs-mobile-bar">
      <button type="button" class="docs-menu-btn" data-docs-nav-toggle aria-expanded="false" aria-controls="docs-sidebar">
        Docs menu
      </button>
      <span class="docs-mobile-crumb">{esc(title)}</span>
    </div>
    <div class="docs-backdrop" data-docs-backdrop hidden></div>

    <div class="docs-shell">
      {render_sidebar(canonical_path)}
      <main class="{main_cls}">
        <div class="docs-topbar">
          <nav class="docs-breadcrumb" aria-label="Breadcrumb">
            <a href="/">fifi</a> <span aria-hidden="true">/</span> <a href="/docs/">Docs</a>{crumb_tail}
          </nav>
          {source_html}
        </div>
        <article class="docs-article">
          {content_html}
        </article>
        <nav class="docs-pager" aria-label="Previous and next documentation pages">
          {"".join(pager_parts)}
        </nav>
      </main>
      {render_toc(toc_entries)}
    </div>

    <footer>
      <img src="/fifi-logo.svg" alt="fifi" width="80" height="40">
      <a href="/docs/">Docs</a>
      <a href="/tools/">Tools</a>
      <a href="/guides/">Guides</a>
      <a href="/cassettes/">Cassettes</a>
      <a href="/about/">About</a>
      <a href="/privacy/">Privacy</a>
      <a href="/contact/">Contact</a>
      <span class="credit">© 2026 Dan Campos</span>
    </footer>
  </body>
</html>
"""


def build_overview_html(op_count: int, path_count: int, schema_count: int) -> str:
    cards: list[str] = []
    group_blurb = {
        "Reference": "Exact HTTP routes, server JSON keys, environment variables, and model compatibility rules.",
        "How-to guides": "Task-focused walkthroughs for serving models, connecting clients, sharing one GPU, and diagnostics.",
        "Explanation": "Architecture, fail-closed memory planning, prefix/state reuse, benchmarks, and current status.",
    }
    for group_name, entries in NAV_GROUPS:
        if group_name == "Start":
            continue
        links_html = "".join(
            f'<li><a href="{esc(url)}">{esc(label)}</a></li>' for _key, label, url in entries
        )
        cards.append(
            '<section class="docs-card">'
            f"<h3>{esc(group_name)}</h3>"
            f"<p>{esc(group_blurb.get(group_name, ''))}</p>"
            f"<ul>{links_html}</ul>"
            "</section>"
        )
    return f"""<h1>fifi Documentation</h1>
<p class="docs-lead">Complete user and API documentation for <code>fifi</code> and the <code>fifisrv</code> local inference server — generated directly from the public repository's Diataxis docs and OpenAPI 3.1 contract.</p>

<div class="docs-hero-grid">
  <a class="docs-hero-card" href="/docs/getting-started/">
    <h2>Getting started →</h2>
    <p>Build <code>fifisrv</code> on Linux (NVIDIA CUDA, opt-in Vulkan, CPU) or macOS (Apple Silicon Metal &amp; MLX) and run your first local model.</p>
  </a>
  <a class="docs-hero-card docs-hero-card-accent" href="/docs/api/">
    <h2>API Reference →</h2>
    <p>Interactive reference for all <strong>{path_count} paths</strong>, <strong>{op_count} operations</strong>, and <strong>{schema_count} schemas</strong>, with live filtering and <code>curl</code> examples.</p>
  </a>
</div>

<h2 id="quick-serve">Serve and query in two commands</h2>
<div class="docs-code-block"><pre><code class="language-bash">fifisrv serve --model /path/to/model.gguf
curl -sS http://127.0.0.1:18791/v1/chat/completions \
  -H "Authorization: Bearer $(cat ~/.config/fifi/loopback-key)" \
  -H "Content-Type: application/json" \
  -d '{{"model":"default","messages":[{{"role":"user","content":"Hello"}}]}}'</code></pre></div>

<h2 id="browse-by-section">Browse by section</h2>
<div class="docs-card-grid">
  {"".join(cards)}
</div>

<h2 id="openapi-downloads">Machine-readable specs</h2>
<p>Import the live contract into Postman, Insomnia, SDK generators, or contract tests:</p>
<ul>
  <li><a href="/docs/openapi.yaml">Download OpenAPI 3.1 YAML (<code>openapi.yaml</code>)</a></li>
  <li><a href="/docs/openapi.json">Download OpenAPI 3.1 JSON (<code>openapi.json</code>)</a></li>
  <li><a href="/docs/reference/http-api/">Read the HTTP API narrative guide</a></li>
</ul>
"""


def render_parameters_table(spec: dict[str, Any], params: list[Any]) -> str:
    if not params:
        return ""
    rows: list[str] = []
    for raw_p in params:
        p, _ = resolve_ref(spec, raw_p)
        if not isinstance(p, dict):
            continue
        name = p.get("name", "")
        loc = p.get("in", "")
        req = ' <span class="api-req">required</span>' if p.get("required") else ""
        schema = p.get("schema", {})
        type_html = render_inline_type_html(spec, schema)
        desc = render_markdown_fragment(str(p.get("description", "")))
        rows.append(
            f"<tr><td><code>{esc(name)}</code>{req}</td><td><code>{esc(loc)}</code></td>"
            f"<td>{type_html}</td><td>{desc or '<span class=\"api-muted\">—</span>'}</td></tr>"
        )
    if not rows:
        return ""
    return (
        "<h4>Parameters</h4>"
        '<div class="docs-table-wrap"><table class="api-table">'
        "<thead><tr><th>Name</th><th>In</th><th>Type</th><th>Description</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def render_request_body(spec: dict[str, Any], op: dict[str, Any]) -> str:
    raw_body = op.get("requestBody")
    if not isinstance(raw_body, dict):
        return ""
    body, _ = resolve_ref(spec, raw_body)
    if not isinstance(body, dict):
        return ""
    content = body.get("content", {})
    parts: list[str] = ["<h4>Request body</h4>"]
    if body.get("description"):
        parts.append(f'<div class="api-desc">{render_markdown_fragment(str(body["description"]))}</div>')
    for media_type, media_obj in content.items():
        if not isinstance(media_obj, dict):
            continue
        schema = media_obj.get("schema", {})
        parts.append(
            f'<p class="api-media-label"><code>{esc(media_type)}</code> — '
            f"{render_inline_type_html(spec, schema)}</p>"
        )
        parts.append(render_schema_properties(spec, schema))
    return "".join(parts)


def render_responses(spec: dict[str, Any], responses: dict[str, Any]) -> str:
    if not responses:
        return ""
    rows: list[str] = []
    for status_code, raw_resp in responses.items():
        resp, _ = resolve_ref(spec, raw_resp)
        if not isinstance(resp, dict):
            continue
        desc = render_markdown_fragment(str(resp.get("description", "")))
        content = resp.get("content", {})
        schema_parts = []
        for media_type, media_obj in content.items():
            if isinstance(media_obj, dict) and "schema" in media_obj:
                schema_parts.append(
                    f'<div><code>{esc(media_type)}</code> {render_inline_type_html(spec, media_obj["schema"])}</div>'
                )
        status_cls = "api-status-ok" if str(status_code).startswith("2") else "api-status-err"
        rows.append(
            f'<tr><td><span class="api-status {status_cls}">{esc(status_code)}</span></td>'
            f"<td>{desc}</td><td>{''.join(schema_parts) or '<span class=\"api-muted\">—</span>'}</td></tr>"
        )
    return (
        "<h4>Responses</h4>"
        '<div class="docs-table-wrap"><table class="api-table">'
        "<thead><tr><th>Status</th><th>Description</th><th>Schema</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def build_api_reference(
    spec: dict[str, Any],
) -> tuple[str, list[tuple[int, str, str]], list[dict[str, str]], int, int, int]:
    info = spec.get("info", {})
    servers = spec.get("servers", [])
    paths = spec.get("paths", {})
    schemas = spec.get("components", {}).get("schemas", {})

    grouped: dict[str, list[tuple[str, str, dict[str, Any], list[Any]]]] = {
        gid: [] for gid, _title, _desc in API_GROUPS
    }
    op_count = 0
    search_items: list[dict[str, str]] = []
    for path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        shared_params = path_item.get("parameters") or []
        for method in HTTP_METHODS:
            op = path_item.get(method)
            if not isinstance(op, dict):
                continue
            op_count += 1
            gid = api_category(path)
            grouped[gid].append((method, path, op, shared_params))
            anchor = op_anchor(method, path)
            summary = str(op.get("summary", ""))
            search_items.append(
                {
                    "title": f"{method.upper()} {path}",
                    "url": f"/docs/api/#{anchor}",
                    "section": "API Endpoint",
                    "excerpt": truncate(summary or str(op.get("description", "")), 140),
                }
            )

    method_chips = [
        '<button type="button" class="api-chip active" data-api-method="all" aria-pressed="true">All</button>'
    ]
    present_methods = sorted({m for rows in grouped.values() for m, _p, _o, _sp in rows})
    for m in present_methods:
        method_chips.append(
            f'<button type="button" class="api-chip" data-api-method="{esc(m)}" aria-pressed="false">{esc(m.upper())}</button>'
        )

    sec_chips = [
        '<button type="button" class="api-chip active" data-api-group="all" aria-pressed="true">All sections</button>'
    ]
    toc_entries: list[tuple[int, str, str]] = [
        (2, "Overview & Auth", "api-overview"),
    ]
    sections_html: list[str] = []
    for gid, gtitle, gdesc in API_GROUPS:
        ops = grouped[gid]
        if not ops:
            continue
        sec_chips.append(
            f'<button type="button" class="api-chip" data-api-group="{esc(gid)}" aria-pressed="false">{esc(gtitle)}</button>'
        )
        toc_entries.append((2, gtitle, f"group-{gid}"))
        op_blocks: list[str] = []
        for method, path, op, shared_params in ops:
            anchor = op_anchor(method, path)
            summary = str(op.get("summary", ""))
            desc = str(op.get("description", ""))
            auth_text, requires_auth = auth_label(spec, op)
            auth_cls = "api-auth" if requires_auth else "api-auth api-auth-public"
            all_params = list(shared_params) + list(op.get("parameters") or [])
            curl_cmd = build_curl_example(spec, method, path, op)
            search_blob = f"{method} {path} {summary} {strip_html(desc)}".lower()
            toc_entries.append((3, f"{method.upper()} {path}", anchor))
            op_blocks.append(
                f'<details class="api-op" id="{esc(anchor)}" data-api-op '
                f'data-method="{esc(method)}" data-group="{esc(gid)}" '
                f'data-search="{esc(search_blob)}">'
                "<summary>"
                f'<span class="api-method">{esc(method.upper())}</span>'
                f'<code class="api-path">{esc(path)}</code>'
                f'<span class="api-summary">{esc(summary)}</span>'
                f'<span class="{auth_cls}">{esc(auth_text)}</span>'
                "</summary>"
                '<div class="api-op-body">'
                f'{f"<div class=\"api-desc\">{render_markdown_fragment(desc)}</div>" if desc else ""}'
                f"{render_parameters_table(spec, all_params)}"
                f"{render_request_body(spec, op)}"
                f"{render_responses(spec, op.get('responses') or {})}"
                "<h4>Example request</h4>"
                f'<div class="docs-code-block"><pre><code class="language-bash">{esc(curl_cmd)}</code></pre></div>'
                "</div></details>"
            )
        sections_html.append(
            f'<section class="api-group" id="group-{esc(gid)}" data-api-group-section="{esc(gid)}">'
            f"<h2>{esc(gtitle)}</h2>"
            f'<p class="api-group-desc">{esc(gdesc)}</p>'
            f'{"".join(op_blocks)}'
            "</section>"
        )

    toc_entries.append((2, "Schemas", "schemas"))
    schema_blocks: list[str] = []
    for sname, sdef in schemas.items():
        s_anchor = schema_anchor(sname)
        s_desc = str(sdef.get("description", "")) if isinstance(sdef, dict) else ""
        s_type = schema_type_label(spec, sdef)
        schema_blocks.append(
            f'<details class="api-schema-card" id="{esc(s_anchor)}" data-api-schema '
            f'data-search="{esc(sname.lower())} {esc(strip_html(s_desc).lower())}">'
            f'<summary><code>{esc(sname)}</code><span class="api-summary">{esc(s_type)}</span></summary>'
            '<div class="api-op-body">'
            f'{f"<div class=\"api-desc\">{render_markdown_fragment(s_desc)}</div>" if s_desc else ""}'
            f"{render_schema_properties(spec, sdef, seen=frozenset({sname}))}"
            "</div></details>"
        )

    server_rows = "".join(
        f'<li><code>{esc(s.get("url", ""))}</code> — {render_markdown_fragment(str(s.get("description", "")))}</li>'
        for s in servers
        if isinstance(s, dict)
    )
    sec_schemes = spec.get("components", {}).get("securitySchemes", {})
    auth_rows = "".join(
        f"<li><strong>{esc(name)}</strong> (<code>{esc(s.get('scheme') or s.get('name') or s.get('type', ''))}</code>): "
        f"{render_markdown_fragment(str(s.get('description', '')))}</li>"
        for name, s in sec_schemes.items()
        if isinstance(s, dict)
    )
    version = str(info.get("version", "0.1.0"))
    api_desc = render_markdown_fragment(str(info.get("description", "")))

    body_html = f"""<section id="api-overview">
  <div class="api-title-row">
    <h1>fifisrv HTTP API Reference</h1>
    <span class="api-version-badge">OpenAPI {esc(spec.get("openapi", "3.1.0"))} · v{esc(version)}</span>
  </div>
  <p class="docs-lead">{len(paths)} paths · {op_count} operations · {len(schemas)} component schemas.</p>
  <div class="api-download-row">
    <a class="btn" href="/docs/openapi.yaml">Download openapi.yaml</a>
    <a class="btn" href="/docs/openapi.json">Download openapi.json</a>
    <a class="btn" href="/docs/reference/http-api/">Narrative HTTP API guide →</a>
  </div>
  <div class="api-desc">{api_desc}</div>
  <div class="docs-card-grid api-meta-grid">
    <section class="docs-card">
      <h3>Base server URL</h3>
      <ul>{server_rows}</ul>
    </section>
    <section class="docs-card">
      <h3>Authentication</h3>
      <ul>{auth_rows}</ul>
    </section>
  </div>
</section>

<section class="api-controls" aria-label="Filter API endpoints">
  <div class="api-filter-row">
    <label class="sr-only" for="api-filter">Filter endpoints</label>
    <input id="api-filter" type="search" placeholder="Filter endpoints by path, method, or keyword…" autocomplete="off" data-api-filter>
    <div class="api-bulk-btns">
      <button type="button" class="btn" data-api-expand-all>Expand all</button>
      <button type="button" class="btn" data-api-collapse-all>Collapse all</button>
    </div>
  </div>
  <div class="api-chip-row" aria-label="HTTP method filter">{"".join(method_chips)}</div>
  <div class="api-chip-row" aria-label="Section filter">{"".join(sec_chips)}</div>
  <p class="api-count" id="api-count" aria-live="polite">Showing {op_count} of {op_count} operations</p>
</section>

{"".join(sections_html)}

<section class="api-group" id="schemas">
  <h2>Component schemas ({len(schemas)})</h2>
  <p class="api-group-desc">Reusable JSON request and response definitions from <code>components.schemas</code>.</p>
  {"".join(schema_blocks)}
</section>
"""
    return body_html, toc_entries, search_items, len(paths), op_count, len(schemas)


def generate_all(source_root: Path) -> dict[Path, str]:
    """Generate every artifact path relative to site/docs/ in memory."""
    spec_path = source_root / "api" / "openapi.yaml"
    if not spec_path.is_file():
        raise SystemExit(f"OpenAPI spec not found: {spec_path}")
    raw_yaml = spec_path.read_text(encoding="utf-8")
    spec = yaml.safe_load(raw_yaml)
    if not isinstance(spec, dict) or "paths" not in spec:
        raise SystemExit(f"Invalid OpenAPI spec: {spec_path}")

    nav = flat_nav_items()
    url_map = doc_url_map()
    outputs: dict[Path, str] = {}
    copied_assets: dict[Path, str] = {}
    search_index: list[dict[str, str]] = []

    api_html, api_toc, api_search, path_count, op_count, schema_count = build_api_reference(spec)

    for idx, item in enumerate(nav):
        prev_item = nav[idx - 1] if idx > 0 else None
        next_item = nav[idx + 1] if idx + 1 < len(nav) else None
        out_rel = Path(item.url.removeprefix("/docs/").strip("/")) / "index.html" if item.url != "/docs/" else Path("index.html")

        if item.key == "overview":
            overview_body = build_overview_html(op_count, path_count, schema_count)
            html_doc = render_page_shell(
                title="Documentation",
                meta_title="fifi Documentation & API Reference — Local LLM & AI Engine",
                description="Official Read-the-Docs portal and OpenAPI 3.1 API reference for fifi and fifisrv: setup, HTTP endpoints, config, models, and architecture.",
                canonical_path="/docs/",
                breadcrumb_name="Overview",
                schema_type="CollectionPage",
                content_html=overview_body,
                toc_entries=[
                    (2, "Serve in two commands", "quick-serve"),
                    (2, "Browse by section", "browse-by-section"),
                    (2, "Machine-readable specs", "openapi-downloads"),
                ],
                prev_item=None,
                next_item=next_item,
                source_link=f"{GITHUB_BLOB_BASE}/doc/",
            )
            search_index.append(
                {
                    "title": "fifi Documentation Overview",
                    "url": "/docs/",
                    "section": "Start",
                    "excerpt": "Quick start, Diataxis documentation, and OpenAPI 3.1 API reference for fifi and fifisrv.",
                }
            )
        elif item.key == "api":
            html_doc = render_page_shell(
                title="API Reference",
                meta_title="fifisrv HTTP API Reference (OpenAPI 3.1) — fifi Docs",
                description=f"Interactive OpenAPI 3.1 reference for all {path_count} paths, {op_count} operations, and {schema_count} schemas served by fifisrv.",
                canonical_path="/docs/api/",
                breadcrumb_name="API Reference",
                schema_type="TechArticle",
                content_html=api_html,
                toc_entries=api_toc,
                prev_item=prev_item,
                next_item=next_item,
                source_link=f"{GITHUB_BLOB_BASE}/api/openapi.yaml",
                is_api_page=True,
            )
            search_index.append(
                {
                    "title": "fifisrv HTTP API Reference (OpenAPI 3.1)",
                    "url": "/docs/api/",
                    "section": "API Reference",
                    "excerpt": f"Interactive spec covering {path_count} paths, {op_count} operations, and {schema_count} schemas.",
                }
            )
            search_index.extend(api_search)
        else:
            body, title, desc, toc, headings = render_markdown_doc(
                source_root, item.key, url_map, copied_assets
            )
            html_doc = render_page_shell(
                title=title,
                meta_title=f"{title} — fifi Docs",
                description=desc,
                canonical_path=item.url,
                breadcrumb_name=item.label,
                schema_type="TechArticle",
                content_html=body,
                toc_entries=toc,
                prev_item=prev_item,
                next_item=next_item,
                source_link=f"{GITHUB_BLOB_BASE}/{item.key}",
            )
            search_index.append(
                {
                    "title": title,
                    "url": item.url,
                    "section": item.group,
                    "excerpt": desc,
                    "headings": " | ".join(headings[:16]),
                }
            )

        outputs[out_rel] = html_doc

    outputs.update(copied_assets)
    outputs[Path("openapi.yaml")] = raw_yaml
    outputs[Path("openapi.json")] = json.dumps(spec, indent=2, ensure_ascii=False) + "\n"
    outputs[Path("search-index.json")] = json.dumps(search_index, indent=2, ensure_ascii=False) + "\n"
    verify_generated_links(outputs)
    return outputs


def verify_generated_links(outputs: dict[Path, str]) -> None:
    valid_urls = {item.url for item in flat_nav_items()}
    valid_files = {f"/docs/{p.as_posix()}" for p in outputs} | {"/docs/docs.css", "/docs/docs.js"}
    for rel, content in outputs.items():
        if rel.suffix != ".html":
            continue
        if re.search(r'\sstyle="', content):
            raise RuntimeError(f"Inline style attribute found in generated HTML {rel} (violates strict CSP)")
        for match in HREF_RE.finditer(content):
            href = html.unescape(match.group(1))
            if href.startswith("/docs/"):
                base = urlsplit(href).path
                if base not in valid_urls and base not in valid_files:
                    raise RuntimeError(f"Broken internal /docs/ link in {rel}: {href}")
            elif not href.startswith(("http://", "https://", "mailto:", "#", "/")):
                raise RuntimeError(f"Unresolved relative href in {rel}: {href}")
        for match in SRC_RE.finditer(content):
            val = html.unescape(match.group(2))
            if val.startswith("/docs/"):
                base = urlsplit(val).path
                if base not in valid_files:
                    raise RuntimeError(f"Broken internal /docs/ asset in {rel}: {val}")
            elif not val.startswith(("http://", "https://", "data:", "/")):
                raise RuntimeError(f"Unresolved relative {match.group(1)} in {rel}: {val}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the static fifillm.com/docs/ portal.")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE, help="Path to public fifi repository.")
    parser.add_argument("--check", action="store_true", help="Fail if generated files differ from disk.")
    args = parser.parse_args(argv)

    outputs = generate_all(args.source)
    if args.check:
        mismatches: list[str] = []
        for rel, content in sorted(outputs.items()):
            target = DOCS_OUT / rel
            if not target.is_file() or target.read_text(encoding="utf-8") != content:
                mismatches.append(str(rel))
        if mismatches:
            print(f"build_docs --check: out of date files: {', '.join(mismatches)}", file=sys.stderr)
            return 1
        print(f"build_docs --check: OK ({len(outputs)} generated artifacts)")
        return 0

    for rel, content in sorted(outputs.items()):
        target = DOCS_OUT / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    print(f"build_docs: wrote {len(outputs)} files under {DOCS_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
