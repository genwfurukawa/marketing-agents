"""Site and brand settings (config/site.yaml), loaded once."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/site.yaml"


@lru_cache(maxsize=1)
def cfg() -> dict:
    c = yaml.safe_load(CONFIG.read_text()) if CONFIG.exists() else {}
    c.setdefault("base_url", "https://example.com")
    c.setdefault("alt_hosts", [])
    c.setdefault("home_sources", [])
    c.setdefault("content_dirs", [""])
    c.setdefault("page_types", {})
    c.setdefault("brand_terms", [])
    c.setdefault("watcher_user_agent", "Mozilla/5.0 (compatible; BuyerQuestionEngine/0.1)")
    return c


def site_dir() -> Path:
    env = os.environ.get("DEMAND_SITE_DIR")
    if env:
        return Path(env)
    p = Path(cfg().get("site_dir") or "site")
    return p if p.is_absolute() else (ROOT / p).resolve()


def short(url: str | None) -> str:
    """A site URL as a path ('/pricing'), for any configured host."""
    url = url or ""
    for host in [cfg()["base_url"], *cfg()["alt_hosts"]]:
        url = url.replace(host.rstrip("/"), "")
    return url or "/"
