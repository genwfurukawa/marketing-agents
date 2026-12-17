"""Search Console: collect query x page data, store a snapshot, find what matters.

collect()  pulls the current and previous windows (query x page) with the
           read-only OAuth token from scripts/google/auth.py and writes
           demand/data/gsc/<end-date>.json. Failure raises GSCError, so a run
           can tell "failed to collect" apart from "nothing changed".
ingest()   turns searches into evidence. Conversational searches become
           observed buyer questions; short keywords attach or stay unmapped.
           One evidence row per search; its metrics are refreshed in place,
           so daily runs never inflate frequency.
analyze()  striking distance, high-impression/low-CTR, growing, declining,
           new, branded, no intentional target, cannibalization.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import yaml

from .normalize import looks_like_question, normalize

GROWTH = Path(__file__).resolve().parents[1]
CONFIG = GROWTH / "config/gsc.yaml"
SOURCE = "google_search_console"


# Persona-template prompts that AI-visibility tracking tools push through Google.
# They show up in Search Console looking like buyers but are machine-written.
SYNTHETIC_RE = re.compile(
    r"\bi am a \d{2}-\d{2} year old\b|\bmy main motivations\b|\bprovide a definitive answer\b"
    r"|\balong with a list of pros and cons\b|\bi work at a company with \d")
SYNTHETIC_NOTE = ("Likely a persona-template prompt from an AI-visibility tracking tool, "
                  "not a real buyer; kept as inferred evidence.")


def is_synthetic(q: str) -> bool:
    return bool(SYNTHETIC_RE.search(q.lower()))


class GSCError(RuntimeError):
    pass


def load_cfg() -> dict:
    return yaml.safe_load(CONFIG.read_text())


def windows(cfg: dict, today: date | None = None) -> dict:
    end = (today or date.today()) - timedelta(days=cfg["lag_days"])
    start = end - timedelta(days=cfg["period_days"] - 1)
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=cfg["period_days"] - 1)
    return {"current": [start.isoformat(), end.isoformat()],
            "previous": [prev_start.isoformat(), prev_end.isoformat()]}


def _service():
    sys.path.insert(0, str(GROWTH / "scripts/google"))
    try:
        from auth import get_credentials  # noqa: E402  (shared OAuth helper)
        from googleapiclient.discovery import build
        return build("searchconsole", "v1", credentials=get_credentials(), cache_discovery=False)
    except Exception as e:  # missing libs, missing .env keys, revoked token
        raise GSCError(f"Search Console auth failed: {type(e).__name__}: {e}") from e


def _rows(svc, site: str, start: str, end: str) -> list[dict]:
    out, start_row = [], 0
    while True:
        body = {"startDate": start, "endDate": end, "dimensions": ["query", "page"],
                "rowLimit": 25000, "startRow": start_row}
        try:
            batch = svc.searchanalytics().query(siteUrl=site, body=body).execute().get("rows", [])
        except Exception as e:
            raise GSCError(f"Search Console query failed: {type(e).__name__}: {e}") from e
        out += [{"query": r["keys"][0], "page": r["keys"][1], "clicks": r["clicks"],
                 "impressions": r["impressions"], "ctr": round(r["ctr"], 4),
                 "position": round(r["position"], 2)} for r in batch]
        if len(batch) < 25000:
            return out
        start_row += 25000


def collect(data_dir: Path, cfg: dict | None = None, svc=None, today: date | None = None) -> dict:
    cfg = cfg or load_cfg()
    w = windows(cfg, today)
    svc = svc or _service()
    snap = {"site": cfg["site"], "windows": w,
            "current": _rows(svc, cfg["site"], *w["current"]),
            "previous": _rows(svc, cfg["site"], *w["previous"])}
    out = Path(data_dir) / "gsc" / f"{w['current'][1]}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snap, indent=1, sort_keys=True) + "\n")
    return snap


def latest(data_dir: Path) -> dict | None:
    files = sorted((Path(data_dir) / "gsc").glob("*.json"))
    return json.loads(files[-1].read_text()) if files else None


# ---- aggregation -----------------------------------------------------------------
def by_query(rows: list[dict]) -> dict[str, dict]:
    """Sum across pages; position is impression-weighted."""
    agg: dict[str, dict] = {}
    for r in rows:
        a = agg.setdefault(r["query"], {"clicks": 0, "impressions": 0, "_pos": 0.0, "pages": {}})
        a["clicks"] += r["clicks"]
        a["impressions"] += r["impressions"]
        a["_pos"] += r["position"] * r["impressions"]
        a["pages"][r["page"]] = a["pages"].get(r["page"], 0) + r["impressions"]
    for a in agg.values():
        imp = a["impressions"] or 1
        a["position"] = round(a.pop("_pos") / imp, 2)
        a["ctr"] = round(a["clicks"] / imp, 4)
    return agg


def is_question(q: str, cfg: dict) -> bool:
    return looks_like_question(q) or len(q.split()) >= cfg["question_min_words"]


def is_branded(q: str, cfg: dict) -> bool:
    n = normalize(q)
    return any(normalize(b) in n for b in cfg["branded"])


# ---- evidence --------------------------------------------------------------------
def ingest(resolver, snap: dict, cfg: dict | None = None) -> dict:
    """New searches become evidence; existing rows get their metrics refreshed."""
    cfg = cfg or load_cfg()
    cur, prev = by_query(snap["current"]), by_query(snap["previous"])
    end = snap["windows"]["current"][1]
    existing = {e["raw_wording"]: e for e in resolver.store.evidence.values() if e["source"] == SOURCE}
    new_obs, refreshed = [], 0
    for q, m in cur.items():
        metrics = {"window": snap["windows"]["current"], "impressions": m["impressions"],
                   "clicks": m["clicks"], "ctr": m["ctr"], "position": m["position"],
                   "top_page": max(m["pages"], key=m["pages"].get),
                   "prev_impressions": prev.get(q, {}).get("impressions", 0)}
        synthetic = is_synthetic(q)
        if q in existing:
            if synthetic and existing[q]["evidence_class"] == "observed":
                existing[q].update(evidence_class="inferred", limitations=SYNTHETIC_NOTE)
            existing[q]["engagement"] = metrics
            existing[q]["attrs"] = {**(existing[q]["attrs"] or {}), "last_seen": end,
                                    "branded": is_branded(q, cfg)}
            refreshed += 1
            continue
        new_obs.append({
            "kind": "question" if is_question(q, cfg) else "query", "raw_wording": q,
            "evidence_class": "inferred" if synthetic else "observed", "source": SOURCE,
            "source_type": "search_console", "limitations": SYNTHETIC_NOTE if synthetic else None,
            "observed_date": end, "confidence": "high", "engagement": metrics,
            "context": "Search Console query (Google Search incl. AI Overviews / AI Mode)",
            "attrs": {"first_seen": end, "last_seen": end, "branded": is_branded(q, cfg)}})
    rep = resolver.ingest(new_obs)
    return {"new_searches": len(new_obs), "refreshed": refreshed, "report": rep}


def roll_up(resolver) -> None:
    """question.search_demand = summed Search Console metrics of its searches."""
    sums: dict[str, dict] = {}
    for e in resolver.store.evidence.values():
        if e["source"] != SOURCE or not e["question_id"] or not e["engagement"]:
            continue
        s = sums.setdefault(e["question_id"], {"impressions": 0, "clicks": 0, "searches": 0, "best_position": None})
        m = e["engagement"]
        s["impressions"] += m["impressions"]
        s["clicks"] += m["clicks"]
        s["searches"] += 1
        s["best_position"] = m["position"] if s["best_position"] is None else min(s["best_position"], m["position"])
    for q in resolver.store.questions.values():
        q["search_demand"] = sums.get(q["id"])


# ---- findings --------------------------------------------------------------------
def analyze(snap: dict, cfg: dict | None = None, page_types: dict[str, str] | None = None) -> dict:
    cfg = cfg or load_cfg()
    f = cfg["findings"]
    cur, prev = by_query(snap["current"]), by_query(snap["previous"])
    page_types = page_types or {}
    out = {k: [] for k in ("striking_distance", "low_ctr", "growing", "declining", "new",
                           "branded", "no_intentional_target", "cannibalization")}
    for q, m in cur.items():
        row = {"query": q, **{k: m[k] for k in ("impressions", "clicks", "ctr", "position")},
               "top_page": max(m["pages"], key=m["pages"].get)}
        p = prev.get(q)
        if is_branded(q, cfg):
            out["branded"].append(row)
        sd = f["striking_distance"]
        if sd["min_position"] <= m["position"] <= sd["max_position"] and m["impressions"] >= sd["min_impressions"]:
            out["striking_distance"].append(row)
        lc = f["low_ctr"]
        if m["impressions"] >= lc["min_impressions"] and m["position"] <= lc["max_position"] and m["ctr"] <= lc["max_ctr"]:
            out["low_ctr"].append(row)
        if p is None:
            if m["impressions"] >= f["new"]["min_impressions"]:
                out["new"].append(row)
        elif m["impressions"] >= f["growing"]["min_impressions"] and m["impressions"] >= f["growing"]["min_ratio"] * p["impressions"]:
            out["growing"].append({**row, "prev_impressions": p["impressions"]})
        if page_types.get(row["top_page"].replace("https://www.", "https://")) in ("home", "hub", "utility"):
            out["no_intentional_target"].append(row)
        cn = f["cannibalization"]
        if m["impressions"] >= cn["min_impressions"]:
            shares = {pg: i / m["impressions"] for pg, i in m["pages"].items() if i / m["impressions"] >= cn["min_share"]}
            if len(shares) >= 2:
                out["cannibalization"].append({**row, "pages": {k: round(v, 2) for k, v in sorted(shares.items())}})
    dc = f["declining"]
    for q, p in prev.items():
        now = cur.get(q, {}).get("impressions", 0)
        if p["impressions"] >= dc["min_prev_impressions"] and now <= dc["max_ratio"] * p["impressions"]:
            out["declining"].append({"query": q, "impressions": now, "prev_impressions": p["impressions"]})
    for k in out:
        out[k].sort(key=lambda r: -r.get("impressions", 0))
    pages = {}
    for r in snap["current"]:
        pages[r["page"]] = pages.get(r["page"], 0) + r["impressions"]
    total = sum(pages.values()) or 1
    out["page_share"] = sorted(({"page": pg, "impressions": i, "share": round(i / total, 3)} for pg, i in pages.items()),
                               key=lambda x: -x["impressions"])
    out["totals"] = {"queries": len(cur), "impressions": sum(m["impressions"] for m in cur.values()),
                     "clicks": sum(m["clicks"] for m in cur.values()),
                     "prev_queries": len(prev), "prev_impressions": sum(m["impressions"] for m in prev.values())}
    return out


def apply_cannibalization(resolver, findings: dict, page_types: dict[str, str]) -> int:
    """A question whose searches split impressions across 2+ of our editorial pages: CONSOLIDATE."""
    by_query = {f["query"]: f for f in findings["cannibalization"]}
    hits = 0
    for e in resolver.store.evidence.values():
        f = by_query.get(e["raw_wording"]) if e["source"] == SOURCE else None
        q = resolver.store.questions.get(e["question_id"] or "")
        if not f or not q or q["status"] == "merged":
            continue
        editorial = [pg for pg in f["pages"] if page_types.get(pg.replace("https://www.", "https://")) in ("post", "guide", "case-study")]
        if len(editorial) >= 2:
            q["recommended_action"] = "CONSOLIDATE"
            q["coverage"] = {**(q["coverage"] or {}), "cannibalized_pages": editorial,
                             "cannibalized_by": e["raw_wording"]}
            hits += 1
    return hits
