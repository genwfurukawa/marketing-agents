"""python3 -m buyer_question_engine <command>   (run from the repo root that holds config/)

  migrate-legacy [--dry-run]   import the pre-existing question lists
  ingest FILE.jsonl            ingest observations (one JSON object per line)
  adjudicate [--limit N] [--dry-run]
                               Claude (subscription) settles ambiguous pairs
  inventory                    rebuild the site content inventory, print what changed
  coverage [--judge] [--limit N]
                               inventory + match every question to existing pages;
                               --judge has Claude (subscription) set the final level
  gsc [--offline]              pull Search Console (or reuse the latest snapshot),
                               ingest searches, roll up demand, print findings
  score [--top N]              score every question (explainable 0-100), print the top N
  daily [--offline] [--no-judge]
                               the full daily routine: inventory, Search Console,
                               dedup + coverage (Claude, subscription), scoring,
                               reports/daily-opportunities.md
  weekly [--offline] [--no-judge]
                               daily routine + weekly-buyer-questions.md and
                               weekly-organic-brief.md
  competitors [--judge]        sitemap + page-change watch of the tracked competitors
  youtube                      import the YouTube outlier agent's outliers, keywords, backlog
  stats                        counts by status, kind and evidence class
  show [--cluster ID]          print clusters with their questions
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import yaml

from . import adjudicate, competitors, gsc, inventory, report, youtube
from .coverage import Coverage
from .positioning import Themes
from .scoring import Scorer
from .resolve import Resolver
from .store import DEFAULT_DATA_DIR, Store

CONFIG = Path(__file__).resolve().parents[1] / "config/dedup.yaml"


def log(msg: str) -> None:
    print(f"[demand {time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}", file=sys.stderr)


def load(data_dir: Path) -> Resolver:
    return Resolver(Store(data_dir), yaml.safe_load(CONFIG.read_text()))


def cmd_ingest(r: Resolver, observations: list[dict], dry_run: bool) -> int:
    rep = r.ingest(observations)
    rep.unmapped_queries = sum(1 for e in r.store.evidence.values() if e["question_id"] is None)
    log(rep.summary() + (" (dry run, nothing written)" if dry_run else ""))
    if not dry_run:
        r.store.save()
    return 0


def cmd_adjudicate(r: Resolver, limit: int | None, dry_run: bool) -> int:
    pairs = r.pending_pairs()
    if dry_run:
        for p in pairs[: limit or None]:
            print(f"{p['score']:.2f}  A: {p['a']}\n      B: {p['b']}\n")
        log(f"{len(pairs)} pending pairs (dry run, Claude not called)")
        return 0
    try:
        res = adjudicate.run(r, limit)
    except adjudicate.AdjudicationError as e:
        r.store.save()  # verdicts from batches that succeeded are kept
        log(f"FAILED, completed batches saved, the rest stay pending: {e}")
        return 1
    r.store.save()
    log(f"asked {res['asked']}, decided {res['decided']}, missing verdicts {res['missing']}")
    return 1 if res["missing"] else 0


def cmd_inventory(r: Resolver) -> tuple[list[dict], dict]:
    if not inventory.SITE.exists():
        raise SystemExit(f"site repo not found at {inventory.SITE} (set DEMAND_SITE_DIR)")
    rows, bodies = inventory.build(Themes())
    d = inventory.diff(r.store.load_inventory(), rows)
    r.store.save_inventory(rows)
    log(f"inventory: {len(rows)} pages; added {len(d['added'])}, removed {len(d['removed'])}, changed {len(d['changed'])}")
    for k in ("added", "removed", "changed"):
        for u in d[k]:
            log(f"  {k}: {u}")
    return rows, bodies


def cmd_coverage(r: Resolver, judge: bool, limit: int | None) -> int:
    rows, bodies = cmd_inventory(r)
    cov = Coverage(r, Themes(), rows, bodies)
    counts = cov.run()
    rc = 0
    if judge:
        try:
            res = cov.judge(limit)
            log(f"judge: asked {res['asked']}, decided {res['decided']}, missing {res['missing']}")
            rc = 1 if res["missing"] else 0
        except adjudicate.AdjudicationError as e:
            log(f"judge FAILED, lexical levels kept for unjudged questions: {e}")
            rc = 1
        counts = Counter(q["coverage"]["level"] for q in cov.live())
    r.store.save()
    pending = len(cov.pending_judgments())
    log(f"not yet judged by Claude: {pending}")
    acts = Counter(q["recommended_action"] for q in r.store.questions.values() if q["status"] != "merged")
    log(f"coverage: {dict(sorted(counts.items()))}; actions: {dict(acts)}")
    return rc


def cmd_gsc(r: Resolver, offline: bool) -> int:
    cfg = gsc.load_cfg()
    if offline:
        snap = gsc.latest(r.store.dir)
        if not snap:
            log("gsc FAILED: no snapshot on disk and --offline set")
            return 1
    else:
        try:
            snap = gsc.collect(r.store.dir, cfg)
        except gsc.GSCError as e:
            log(f"gsc FAILED to collect (not the same as no change): {e}")
            return 1
    w = snap["windows"]
    log(f"gsc: {len(snap['current'])} query-page rows {w['current']}, {len(snap['previous'])} rows {w['previous']}")
    res = gsc.ingest(r, snap, cfg)
    log(f"gsc ingest: {res['new_searches']} new searches, {res['refreshed']} refreshed; {res['report'].summary()}")
    rows, bodies = cmd_inventory(r)
    cov = Coverage(r, Themes(), rows, bodies)
    cov.run()
    gsc.roll_up(r)
    page_types = {p["url"]: p["page_type"] for p in rows}
    findings = gsc.analyze(snap, cfg, page_types)
    n = gsc.apply_cannibalization(r, findings, page_types)
    r.store.save()
    t = findings["totals"]
    log(f"gsc totals: {t['queries']} queries, {t['impressions']} impressions, {t['clicks']} clicks "
        f"(previous window {t['prev_queries']} queries, {t['prev_impressions']} impressions)")
    for k in ("striking_distance", "low_ctr", "growing", "declining", "new", "branded", "no_intentional_target", "cannibalization"):
        log(f"  {k}: {len(findings[k])}")
    log(f"  questions marked CONSOLIDATE from cannibalization: {n}")
    log(f"  coverage not yet judged by Claude: {len(cov.pending_judgments())} (run: coverage --judge)")
    return 0


def cmd_score(r: Resolver, top: int) -> int:
    res = Scorer(r).run()
    r.store.save()
    log(f"scored {res['scored']} questions")
    live = sorted((q for q in r.store.questions.values() if q["status"] != "merged"),
                  key=lambda q: (-q["priority_score"], q["id"]))
    for q in live[:top]:
        print(f"\n[{q['priority_score']}] {q['recommended_action']} {q['recommended_asset_type']}: {q['canonical_question'][:110]}")
        print(f"   {q['score_explanation']}")
    return 0


class _Skip(Exception):
    pass


def cmd_routine(r: Resolver, offline: bool, judge: bool, weekly: bool) -> int:
    """Every step reports ok / no change / FAILED; one failure doesn't stop the rest."""
    today = time.strftime("%Y-%m-%d")
    status: dict[str, str] = {}
    failed = False
    inv_diff, rows, bodies = {}, None, None

    try:
        old = r.store.load_inventory()
        rows, bodies = inventory.build(Themes())
        inv_diff = inventory.diff(old, rows)
        r.store.save_inventory(rows)
        n = sum(len(v) for v in inv_diff.values())
        status["Site inventory"] = f"ok: {len(rows)} pages" + (f", {n} added/changed/removed" if n else ", no change")
    except Exception as e:
        status["Site inventory"] = f"FAILED: {e}"
        failed = True

    cfg, snap = gsc.load_cfg(), None
    if offline:
        snap = gsc.latest(r.store.dir)
        status["Search Console"] = f"skipped (offline), using snapshot to {snap['windows']['current'][1]}" if snap else "FAILED: no snapshot"
    else:
        try:
            snap = gsc.collect(r.store.dir, cfg)
            status["Search Console"] = f"ok: {len(snap['current'])} query-page rows to {snap['windows']['current'][1]}"
        except gsc.GSCError as e:
            snap = gsc.latest(r.store.dir)
            status["Search Console"] = (f"FAILED to collect ({e}); using snapshot to {snap['windows']['current'][1]}"
                                        if snap else f"FAILED to collect ({e}); no snapshot")
            failed = True
    if snap:
        res = gsc.ingest(r, snap, cfg)
        status["Search Console"] += f"; {res['new_searches']} new searches" if res["new_searches"] else "; no new searches"

    if judge:
        try:
            a = adjudicate.run(r)
            status["Dedup (Claude)"] = f"ok: {a['decided']} pairs decided" if a["asked"] else "no change"
        except adjudicate.AdjudicationError as e:
            status["Dedup (Claude)"] = f"FAILED: {e}"
            failed = True
    else:
        status["Dedup (Claude)"] = f"skipped, {len(r.pending_pairs())} pairs pending"

    findings = None
    if rows is not None:
        cov = Coverage(r, Themes(), rows, bodies)
        cov.run()
        if judge and cov.pending_judgments():
            try:
                j = cov.judge()
                status["Coverage (Claude)"] = f"ok: {j['decided']} judged"
            except adjudicate.AdjudicationError as e:
                status["Coverage (Claude)"] = f"FAILED: {e}; word-matching levels kept"
                failed = True
        else:
            status["Coverage (Claude)"] = (f"skipped, {len(cov.pending_judgments())} pending"
                                           if cov.pending_judgments() else "no change")
        page_types = {p["url"]: p["page_type"] for p in rows}
        gsc.roll_up(r)
        if snap:
            findings = gsc.analyze(snap, cfg, page_types)
            gsc.apply_cannibalization(r, findings, page_types)
    status["AI visibility"] = "not connected yet"
    try:
        if not youtube.configured():
            raise _Skip
        y = youtube.run(r)
        status["YouTube"] = (f"ok: {y['outliers']} outliers, {y['keywords']} keywords; "
                                             f"{y['new_evidence']} new, {y['attached']} attached, {y['planned']} planned as videos")
    except _Skip:
        status["YouTube"] = "not configured"
    except Exception as e:
        status["YouTube"] = f"FAILED: {type(e).__name__}: {e}"
        failed = True
    try:
        if offline:
            raise _Skip
        cres = competitors.run(r, r.store.dir)
        bad = [n for n, v in cres["status"].items() if v.startswith("FAILED")]
        mat = [e for e in cres["events"] if e["material"]]
        status["Competitors"] = (f"ok: {len(cres['status']) - len(bad)}/{len(cres['status'])} sites, "
                                 f"{len(cres['events'])} changes, {len(mat)} material")
        if bad:
            status["Competitors"] += "; FAILED to collect: " + ", ".join(bad)
            failed = True
        if judge and mat:
            try:
                competitors.judge(r.store.dir, cres["events"])
            except adjudicate.AdjudicationError as e:
                status["Competitors"] += f"; judge FAILED: {e}"
                failed = True
    except _Skip:
        status["Competitors"] = "skipped (offline)"
    except Exception as e:
        status["Competitors"] = f"FAILED: {type(e).__name__}: {e}"
        failed = True

    Scorer(r).run()
    r.store.save()
    runs = r.store.dir / "runs"
    runs.mkdir(exist_ok=True)
    prev = report.previous_run(runs, today)
    (runs / f"{today}.json").write_text(json.dumps(
        report.run_record(r.store, status, inv_diff, (findings or {}).get("totals")), indent=1, sort_keys=True) + "\n")
    paths = [report.write("daily-opportunities.md", report.daily(r.store, today, status, inv_diff, findings, prev), today)]
    if weekly:
        paths.append(report.write("weekly-buyer-questions.md", report.weekly_questions(r.store, today, findings), today))
        paths.append(report.write("weekly-organic-brief.md", report.weekly_brief(r.store, today, findings, inv_diff), today))
    for k, v in status.items():
        log(f"  {k}: {v}")
    for p in paths:
        log(f"wrote {p}")
    return 1 if failed else 0


def cmd_youtube(r: Resolver) -> int:
    try:
        res = youtube.run(r)
    except youtube.YouTubeSourceError as e:
        log(f"youtube FAILED: {e}")
        return 1
    Scorer(r).run()
    r.store.save()
    log(f"youtube: {res['outliers']} outliers + {res['keywords']} keywords read, {res['new_evidence']} new evidence, "
        f"{res['attached']} attached to questions, {res['planned']} questions already planned as videos, "
        f"{res.get('pruned', 0)} retired-channel outliers removed")
    return 0


def cmd_competitors(r: Resolver, judge: bool) -> int:
    res = competitors.run(r, r.store.dir)
    for name, line in res["status"].items():
        log(f"  {name}: {line}")
    material = [e for e in res["events"] if e["material"]]
    for e in material[:20]:
        log(f"  {e['competitor']} {e['kind']} [{e['page_type']}] {e['url']} {e['detail']}")
    rc = 1 if any(v.startswith("FAILED") for v in res["status"].values()) else 0
    if judge and material:
        try:
            log(f"judged {competitors.judge(r.store.dir, res['events'])} material events")
        except adjudicate.AdjudicationError as e:
            log(f"judge FAILED: {e}")
            rc = 1
    Scorer(r).run()
    r.store.save()
    n = sum(1 for q in r.store.questions.values() if q.get("competitor_pages"))
    log(f"{len(res['events'])} events ({len(material)} material); {n} questions have competitor pages")
    return rc


def cmd_stats(r: Resolver) -> int:
    qs, ev = r.store.questions.values(), r.store.evidence.values()
    print("questions:", dict(Counter(q["status"] for q in qs)))
    print("clusters:", len({q["question_cluster"] for q in qs if q["status"] != "merged"}))
    print("evidence by kind:", dict(Counter(e["kind"] for e in ev)))
    print("evidence by class:", dict(Counter(e["evidence_class"] for e in ev)))
    print("unmapped queries:", sum(1 for e in ev if e["question_id"] is None))
    print("pending adjudication pairs:", len(r.pending_pairs()))
    return 0


def cmd_show(r: Resolver, cluster: str | None) -> int:
    clusters: dict[str, list[dict]] = {}
    for q in r.store.questions.values():
        if q["status"] != "merged" and (not cluster or q["question_cluster"] == cluster):
            clusters.setdefault(q["question_cluster"], []).append(q)
    for cid, qs in sorted(clusters.items(), key=lambda kv: (-sum(q["frequency"] for q in kv[1]), kv[0])):
        print(f"\n{cid}  ({len(qs)} questions, {sum(q['frequency'] for q in qs)} evidence)")
        for q in sorted(qs, key=lambda q: -q["frequency"]):
            flag = " [needs adjudication]" if q["status"] == "needs_adjudication" else ""
            print(f"  {q['id']} x{q['frequency']}  {q['canonical_question']}{flag}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="demand")
    ap.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("migrate-legacy"); m.add_argument("--dry-run", action="store_true")
    i = sub.add_parser("ingest"); i.add_argument("file", type=Path); i.add_argument("--dry-run", action="store_true")
    a = sub.add_parser("adjudicate"); a.add_argument("--limit", type=int); a.add_argument("--dry-run", action="store_true")
    sub.add_parser("inventory")
    c = sub.add_parser("coverage"); c.add_argument("--judge", action="store_true"); c.add_argument("--limit", type=int)
    g = sub.add_parser("gsc"); g.add_argument("--offline", action="store_true")
    sc = sub.add_parser("score"); sc.add_argument("--top", type=int, default=15)
    for name in ("daily", "weekly"):
        d = sub.add_parser(name); d.add_argument("--offline", action="store_true"); d.add_argument("--no-judge", action="store_true")
    cp = sub.add_parser("competitors"); cp.add_argument("--judge", action="store_true")
    sub.add_parser("youtube")
    sub.add_parser("stats")
    s = sub.add_parser("show"); s.add_argument("--cluster")
    args = ap.parse_args(argv)

    log(f"start {args.cmd}")
    r = load(args.data_dir)
    if args.cmd == "migrate-legacy":
        raise SystemExit("migrate-legacy is SuperMarketers-specific and not in this module; "
                         "use `ingest observations.jsonl` instead")
    elif args.cmd == "ingest":
        obs = [json.loads(l) for l in args.file.read_text().splitlines() if l.strip()]
        rc = cmd_ingest(r, obs, args.dry_run)
    elif args.cmd == "adjudicate":
        rc = cmd_adjudicate(r, args.limit, args.dry_run)
    elif args.cmd == "inventory":
        cmd_inventory(r)
        rc = 0
    elif args.cmd == "coverage":
        rc = cmd_coverage(r, args.judge, args.limit)
    elif args.cmd == "gsc":
        rc = cmd_gsc(r, args.offline)
    elif args.cmd == "score":
        rc = cmd_score(r, args.top)
    elif args.cmd in ("daily", "weekly"):
        rc = cmd_routine(r, args.offline, not args.no_judge, args.cmd == "weekly")
    elif args.cmd == "youtube":
        rc = cmd_youtube(r)
    elif args.cmd == "competitors":
        rc = cmd_competitors(r, args.judge)
    elif args.cmd == "stats":
        rc = cmd_stats(r)
    else:
        rc = cmd_show(r, args.cluster)
    log(f"done {args.cmd} rc={rc}")
    return rc
