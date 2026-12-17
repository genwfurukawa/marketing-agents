"""Read-only connection to the YouTube outlier agent (any repo with the same watchlist / outliers / keyword files).

Imports three things, never writing to that repo:
  outliers  videos from ICP-lens channels (watchlist `lens: icp`) that beat their
            channel's median by >= min_multiplier
            (latest scout report + data/outliers.csv) -> "topic" evidence
  keywords  data/keyword_universe.csv (YouTube autocomplete demand + trend) -> "topic" evidence
  backlog   data/backlog.csv video ideas -> question.planned_video, so the demand
            engine doesn't recommend a piece that's already planned as a video
Topic evidence attaches to an existing buyer question (dedup.yaml topic_attach)
and never creates one: a creator's title is not a buyer's question.
question.youtube_demand rolls up what attached.
"""
from __future__ import annotations

import csv
import json
import os
from pathlib import Path

import yaml

GROWTH = Path(__file__).resolve().parents[1]
CONFIG = GROWTH / "config/youtube.yaml"
SOURCE_OUTLIER, SOURCE_KEYWORD = "youtube_outlier", "youtube_keyword"


class YouTubeSourceError(RuntimeError):
    pass


def configured() -> bool:
    if not CONFIG.exists():
        return False
    repo = (yaml.safe_load(CONFIG.read_text()) or {}).get("repo")
    return bool(repo) and Path(os.path.expanduser(repo)).exists()


def load_cfg() -> dict:
    cfg = yaml.safe_load(CONFIG.read_text())
    cfg["repo"] = Path(os.path.expanduser(cfg["repo"]))
    return cfg


def _csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def _float(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def channel_lenses(repo: Path) -> dict[str, str]:
    """channel_id -> 'icp' | 'craft' from the agent's watchlist (unlabelled watched channels count as craft)."""
    w = yaml.safe_load((repo / "config/watchlist.yaml").read_text()) or {}
    return {c["id"]: c.get("lens", "craft") for c in (w.get("big") or []) + (w.get("small") or [])}


def read_outliers(repo: Path, min_mult: float) -> list[dict]:
    """Latest scout report first (freshest numbers), then the cumulative outliers.csv.
    Each outlier carries its channel's lens; channels no longer on the watch list are dropped."""
    lenses = channel_lenses(repo)
    out: dict[str, dict] = {}
    reports = sorted((repo / "reports/scout").glob("*.json"))
    if reports:
        rep = json.loads(reports[-1].read_text())
        for o in rep.get("outliers", []):
            out[o["video_id"]] = {"video_id": o["video_id"], "title": o["title"], "url": o["url"],
                                  "channel": o["channel_name"], "views": o.get("views"),
                                  "multiplier": o.get("multiplier"), "published": (o.get("published_at") or "")[:10],
                                  "run": rep.get("run"), "lens": lenses.get(o.get("channel_id"), "retired")}
    for r in _csv(repo / "data/outliers.csv"):
        if r["video_id"] in out:
            continue
        out[r["video_id"]] = {"video_id": r["video_id"], "title": r["title"], "url": r["url"],
                              "channel": r["channel_name"], "views": _float(r.get("views_latest")),
                              "multiplier": _float(r.get("channel_multiplier")) or _float(r.get("subs_multiplier")),
                              "published": r.get("published_at", "")[:10], "run": r.get("discovered_at"),
                              "lens": lenses.get(r.get("channel_id"), "retired")}
    return [o for o in out.values() if (o["multiplier"] or 0) >= min_mult and o["lens"] != "retired"]


def observations(cfg: dict) -> tuple[list[dict], dict]:
    repo = cfg["repo"]
    if not (repo / "config/watchlist.yaml").exists():
        raise YouTubeSourceError(f"outlier agent not found at {repo}")
    obs = []
    # Only ICP-lens outliers are evidence of what buyers want; craft-lens outliers are
    # packaging ideas and appear only in the report's format section.
    outliers = [o for o in read_outliers(repo, cfg["min_multiplier"]) if o["lens"] == "icp"]
    for o in outliers:
        obs.append({"kind": "topic", "raw_wording": o["title"], "evidence_class": "inferred",
                    "source": SOURCE_OUTLIER, "source_type": "youtube", "source_url": o["url"],
                    "observed_date": o["published"] or None, "confidence": "medium",
                    "engagement": {"views": o["views"], "multiplier": o["multiplier"], "channel": o["channel"]},
                    "context": f"YouTube outlier: {o['channel']}, {o['multiplier']:.1f}x channel median",
                    "limitations": "A creator's packaging that outperformed, not a buyer's own wording."})
    kws = _csv(repo / "data/keyword_universe.csv")
    for k in kws:
        obs.append({"kind": "topic", "raw_wording": k["keyword"], "evidence_class": "inferred",
                    "source": SOURCE_KEYWORD, "source_type": "youtube", "source_url": None,
                    "observed_date": None, "confidence": "medium",
                    "engagement": {"demand_tier": k.get("demand_tier"), "trend": k.get("trend_direction"),
                                   "autocomplete": k.get("youtube_autocomplete") == "y", "pillar": k.get("pillar")},
                    "context": f"YouTube search keyword ({k.get('demand_tier')} demand, {k.get('trend_direction')})"})
    backlog = _csv(repo / "data/backlog.csv")
    return obs, {"outliers": len(outliers), "keywords": len(kws), "backlog": backlog}


def roll_up(resolver, cfg: dict) -> None:
    tier = cfg["demand_tier_value"]
    by_q: dict[str, dict] = {}
    for e in resolver.store.evidence.values():
        if e["source"] not in (SOURCE_OUTLIER, SOURCE_KEYWORD) or not e["question_id"]:
            continue
        d = by_q.setdefault(e["question_id"], {"keywords": 0, "outliers": 0, "best_tier": None,
                                               "best_multiplier": None, "top_outlier": None})
        m = e.get("engagement") or {}
        if e["source"] == SOURCE_KEYWORD:
            d["keywords"] += 1
            t = tier.get(m.get("demand_tier") or "", 0)
            if t and (d["best_tier"] is None or t > d["best_tier"]):
                d["best_tier"] = t
        else:
            d["outliers"] += 1
            mult = m.get("multiplier") or 0
            if d["best_multiplier"] is None or mult > d["best_multiplier"]:
                d["best_multiplier"] = mult
                d["top_outlier"] = {"title": e["raw_wording"], "url": e["source_url"], "channel": m.get("channel"),
                                    "multiplier": mult}
    for q in resolver.store.questions.values():
        q["youtube_demand"] = by_q.get(q["id"])


def mark_planned(resolver, backlog: list[dict], threshold: float) -> int:
    """Questions already planned as a video in the outlier agent's backlog."""
    n = 0
    items = [(b, resolver.norm.tokens(b.get("working_title") or "")) for b in backlog if b.get("working_title")]
    for q in resolver.live_questions():
        qt = resolver.norm.tokens(q["canonical_question"])
        best = max(((resolver.sim.compare_tokens(qt, t).score, b) for b, t in items if t), default=(0, None),
                   key=lambda x: x[0])
        q["planned_video"] = ({"slug": best[1]["slug"], "title": best[1]["working_title"], "status": best[1]["status"]}
                              if best[1] and best[0] >= threshold else None)
        n += bool(q["planned_video"])
    return n


def prune(resolver, keep_urls: set[str]) -> int:
    """Drop outlier evidence that is no longer ICP-lens (channel retired or relabelled craft)."""
    gone = [k for k, e in resolver.store.evidence.items()
            if e["source"] == SOURCE_OUTLIER and e["source_url"] not in keep_urls]
    for k in gone:
        del resolver.store.evidence[k]
    return len(gone)


def run(resolver, cfg: dict | None = None) -> dict:
    cfg = cfg or load_cfg()
    obs, meta = observations(cfg)
    pruned = prune(resolver, {o["source_url"] for o in obs if o["source"] == SOURCE_OUTLIER})
    rep = resolver.ingest(obs)
    resolver.retry_unmapped()
    roll_up(resolver, cfg)
    planned = mark_planned(resolver, meta["backlog"], cfg["backlog_match"])
    attached = sum(1 for e in resolver.store.evidence.values()
                   if e["source"] in (SOURCE_OUTLIER, SOURCE_KEYWORD) and e["question_id"])
    return {"outliers": meta["outliers"], "keywords": meta["keywords"], "new_evidence": len(obs) - rep.duplicate_evidence,
            "attached": attached, "planned": planned, "pruned": pruned}
