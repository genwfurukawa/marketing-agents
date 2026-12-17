"""Content inventory, generated from the site's files (config/site.yaml). No network.

One row per page: clean URL, page type, title, description, headings, FAQ
questions, dates, word count, sitemap/noindex flags, theme, and a content hash.
Body text is not stored; coverage.py re-reads it from the site files.

inventory.jsonl is a cache of the site, not a source of truth: regenerate any
time. Diffing the new build against the previous one gives "what changed on
the site" for the daily report.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
from html.parser import HTMLParser
from pathlib import Path

from .site import cfg as _site_cfg, site_dir

SITE = site_dir()
BASE_URL = _site_cfg()["base_url"].rstrip("/")
CONTENT_DIRS = _site_cfg()["content_dirs"]
HOME_SOURCES = _site_cfg()["home_sources"]

PAGE_TYPES = {"index": "home", **_site_cfg()["page_types"]}  # slug -> type (site.yaml)
# Hubs and utility pages list other pages; they never "cover" a buyer question.
NON_COVERING = {"hub", "utility"}
SKIP_TAGS = {"script", "style", "svg", "nav", "footer", "noscript", "template"}


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.description, self.noindex = "", "", False
        self.headings: list[tuple[str, str]] = []
        self.text: list[str] = []
        self.jsonld: list[str] = []
        self._skip = 0
        self._cur: str | None = None
        self._buf: list[str] = []
        self._in_title = self._in_ld = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            if (a.get("name") or "").lower() == "description":
                self.description = a.get("content") or ""
            if (a.get("name") or "").lower() == "robots" and "noindex" in (a.get("content") or "").lower():
                self.noindex = True
        if tag == "script" and a.get("type") == "application/ld+json":
            self._in_ld = True
            return
        if tag in SKIP_TAGS:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in ("h1", "h2", "h3") and not self._skip:
            self._cur, self._buf = tag, []

    def handle_endtag(self, tag):
        if tag == "script" and self._in_ld:
            self._in_ld = False
            return
        if tag in SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False
        elif tag == self._cur:
            text = re.sub(r"\s+", " ", " ".join(self._buf)).strip()
            if text:
                self.headings.append((tag, text))
            self._cur = None

    def handle_data(self, data):
        if self._in_ld:
            self.jsonld.append(data)
        elif self._in_title:
            self.title += data
        elif not self._skip:
            self.text.append(data)
            if self._cur:
                self._buf.append(data)


def _jsonld(chunks: list[str]) -> list[dict]:
    out = []
    for c in chunks:
        try:
            data = json.loads(c)
        except json.JSONDecodeError:
            continue
        stack = [data]
        while stack:
            d = stack.pop()
            if isinstance(d, list):
                stack.extend(d)
            elif isinstance(d, dict):
                out.append(d)
                stack.extend(v for v in d.values() if isinstance(v, (dict, list)))
    return out


def _jsx_text(path: Path) -> str:
    """Visible copy from the React homepage sources: JSX text nodes and long string literals."""
    if not path.exists():
        return ""
    src = path.read_text()
    bits = re.findall(r">([^<>{}]{3,})<", src) + re.findall(r'"([^"\n]{30,})"', src)
    return " ".join(b.strip() for b in bits if not re.search(r"[=;]|className|https?:", b))


def _url_key(url: str) -> str:
    """Sitemap uses www.; the inventory doesn't. Compare host-insensitively."""
    return re.sub(r"^https?://(www\.)?", "", url).rstrip("/")


def sitemap_urls() -> set[str]:
    p = SITE / "sitemap.xml"
    return set(re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", p.read_text())) if p.exists() else set()


def page_files() -> list[Path]:
    files = []
    for d in CONTENT_DIRS:
        files += sorted((SITE / d).glob("*.html"))
    return files


def url_for(path: Path) -> str:
    rel = path.relative_to(SITE).with_suffix("")
    return BASE_URL + ("/" if str(rel) == "index" else "/" + str(rel))


def page_type(path: Path, types: set[str]) -> str:
    rel = path.relative_to(SITE)
    slug = rel.stem
    if len(rel.parts) == 2:
        return {"aeo": "guide", "case-studies": "case-study", "lab": "lab"}[rel.parts[0]]
    if slug in PAGE_TYPES:
        return PAGE_TYPES[slug]
    if (SITE / f"{slug}.js").exists():
        return "tool"
    if "Person" in types or "BlogPosting" in types or "Article" in types:
        return "post"
    return "other"


def parse(path: Path) -> tuple[dict, str]:
    """Returns (inventory row, body text)."""
    p = _Page()
    raw = path.read_text()
    p.feed(raw)
    ld = _jsonld(p.jsonld)
    types = {d.get("@type") for d in ld if isinstance(d.get("@type"), str)}
    body = html.unescape(" ".join(p.text))
    if path.name == "index.html" and path.parent == SITE:
        body += " " + " ".join(_jsx_text(SITE / f) for f in HOME_SOURCES)
    body = re.sub(r"\s+", " ", body).strip()
    faq = [d.get("name", "").strip() for d in ld if d.get("@type") == "Question" and d.get("name")]
    published = next((d["datePublished"] for d in ld if d.get("datePublished")), None)
    modified = next((d["dateModified"] for d in ld if d.get("dateModified")), None)
    h1 = next((t for tag, t in p.headings if tag == "h1"), "")
    row = {
        "url": url_for(path), "file": str(path.relative_to(SITE)), "page_type": page_type(path, types),
        "title": re.sub(r"\s*·\s*SuperMarketers\s*$", "", html.unescape(p.title).strip()),
        "description": html.unescape(p.description).strip(), "h1": h1,
        "headings": [t for tag, t in p.headings if tag != "h1"], "faq": faq,
        "date_published": (published or "")[:10] or None, "date_modified": (modified or "")[:10] or None,
        "word_count": len(body.split()), "noindex": p.noindex,
        "content_hash": hashlib.sha1(body.encode()).hexdigest()[:12],
    }
    return row, body


def build(themes=None) -> tuple[list[dict], dict[str, str]]:
    in_sitemap = sitemap_urls()
    rows, bodies = [], {}
    for f in page_files():
        row, body = parse(f)
        row["in_sitemap"] = _url_key(row["url"]) in {_url_key(u) for u in in_sitemap}
        if themes:
            t = themes.classify(" ".join([row["title"], row["h1"], row["description"]]))
            row["theme"] = t["id"] if t else None
        rows.append(row)
        bodies[row["url"]] = body
    return rows, bodies


def diff(old: list[dict], new: list[dict]) -> dict[str, list[str]]:
    o, n = {r["url"]: r for r in old}, {r["url"]: r for r in new}
    return {
        "added": sorted(set(n) - set(o)),
        "removed": sorted(set(o) - set(n)),
        "changed": sorted(u for u in set(o) & set(n) if o[u]["content_hash"] != n[u]["content_hash"]),
    }
