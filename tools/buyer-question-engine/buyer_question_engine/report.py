"""Daily and weekly markdown reports. Deterministic: no LLM in the report path.

daily-opportunities.md     what to do today, plus what changed since the last run
weekly-buyer-questions.md  what buyers are asking now
weekly-organic-brief.md    what changed, what to create / update / distribute /
                           ignore, at most 5 primary actions

Each report is written to reports/ and archived with its date.
Run history (scores, actions, collector status) lives in demand/data/runs/.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from . import competitors as comp_watch
from .coverage import COMPETITOR_RE
from .normalize import normalize

GROWTH = Path(__file__).resolve().parents[1]
OUT = GROWTH / "reports"
ACTIONABLE = ("CREATE", "EXPAND", "UPDATE", "CONSOLIDATE")
from .site import cfg as _site_cfg, short as _site_short


def short(url: str | None) -> str:
    return _site_short(url)


def clip(text: str, n: int) -> str:
    """Cut at a word boundary with an ellipsis, never mid-word."""
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + "…"


def live(store) -> list[dict]:
    return sorted((q for q in store.questions.values() if q["status"] != "merged"),
                  key=lambda q: (-(q.get("priority_score") or 0), q["id"]))


def evidence_for(store, qid: str) -> list[dict]:
    ev = [e for e in store.evidence.values() if e["question_id"] == qid]
    order = {"observed": 0, "inferred": 1, "hypothesis": 2}
    return sorted(ev, key=lambda e: (order.get(e["evidence_class"], 3),
                                     -((e.get("engagement") or {}).get("impressions") or 0)))


def one_per_cluster(qs: list[dict], n: int) -> list[dict]:
    seen, out = set(), []
    for q in qs:
        if q["question_cluster"] in seen:
            continue
        seen.add(q["question_cluster"])
        out.append(q)
        if len(out) == n:
            break
    return out


def confidence(q: dict, ev: list[dict]) -> str:
    observed = any(e["evidence_class"] == "observed" for e in ev)
    judged = (q.get("coverage") or {}).get("method") == "claude"
    if observed and judged:
        return "High (real buyer wording, coverage checked by Claude)"
    if observed:
        return "Medium (real buyer wording; coverage from word matching only)"
    return "Low (wording we wrote, not yet seen from a buyer)"


def opportunity_block(store, q: dict) -> str:
    ev = evidence_for(store, q["id"])
    cov = q.get("coverage") or {}
    sd = q.get("search_demand")
    examples = []
    for e in ev[:3]:
        src = {"google_search_console": "Google search"}.get(e["source"], e["source"])
        examples.append(f'  - "{clip(e["raw_wording"], 160)}" ({src}, {e["evidence_class"]})')
    trend = q.get("trend")
    why_now = {1.0: "Search impressions growing", 0.8: "New this period in Search Console",
               0.5: "Steady search demand", 0.2: "Search demand declining"}.get(trend, "No search trend yet")
    if q.get("competitive_gap"):
        why_now += "; buyers compare us with a named competitor"
    lines = [
        f"### {q['canonical_question'].strip()}",
        "",
        f"**Recommended action:** {q['recommended_action']} a {q['recommended_asset_type']}"
        + (f" (start from {short(cov.get('best_url'))})" if cov.get("best_url") and q["recommended_action"] != "CREATE" else ""),
        f"**Priority score:** {q['priority_score']}  ",
        f"**Why it scores this way:** {q.get('score_explanation', '').split(' because: ', 1)[-1]}",
        "",
        f"- **Evidence:** {len(ev)} observation(s)",
        *examples,
        f"- **Why now:** {why_now}",
        f"- **Existing coverage:** {cov.get('level', 'unknown').replace('_', ' ').lower()}"
        + (f", best page {short(cov.get('best_url'))}" if cov.get("best_url") else "")
        + (f". {cov['reason']}" if cov.get("reason") else ""),
        f"- **Search evidence:** " + (f"{sd['impressions']} impressions, {sd['clicks']} clicks, best position "
                                       f"{sd['best_position']:.0f} over 28 days ({sd['searches']} searches)" if sd else "none in Search Console yet"),
        "- **AI evidence:** AI-answer tracking not connected yet",
        "- **Competitive evidence:** " + competitive_line(q),
        f"- **Confidence:** {confidence(q, ev)}",
    ]
    if q.get("planned_video"):
        pv = q["planned_video"]
        lines.append(f"- **Already planned as a video:** \"{pv['title']}\" ({pv['status']}) in the YouTube outlier agent backlog")
    yd = q.get("youtube_demand")
    if yd and yd.get("top_outlier"):
        o = yd["top_outlier"]
        lines.append(f"- **YouTube signal:** \"{clip(o['title'], 90)}\" by {o['channel']} ran {o['multiplier']:.0f}x its channel median")
    return "\n".join(lines)


def competitive_line(q: dict) -> str:
    pages = q.get("competitor_pages")
    named = COMPETITOR_RE.search(normalize(q["canonical_question"]))
    bits = []
    if named:
        bits.append(f"buyers name {named.group(1)} in the question")
    if pages:
        bits.append("; ".join(f"{p['competitor']} has {short_any(p['url'])} ({p['type']})" for p in pages[:3]))
    if bits:
        return ". ".join(bits)
    return "no competitor page found on this question" if pages is not None else "not measured yet"


def short_any(url: str) -> str:
    from urllib.parse import urlsplit
    u = urlsplit(url)
    return (u.netloc.replace("www.", "") + u.path)[:80]


def competitor_events(store, since: str, material_only: bool = True) -> list[dict]:
    ev = comp_watch.load_events(store.dir, since)
    ev = [e for e in ev if e["material"] or not material_only]
    ev = [e for e in ev if e.get("actionable", True)]  # Claude-judged non-actionable drop out
    return sorted(ev, key=lambda e: (e["date"], e["competitor"]), reverse=True)


def event_line(e: dict) -> str:
    kind = {"new_page": "new page", "changed_page": "changed page", "positioning_change": "homepage changed",
            "pricing_change": "pricing changed", "removed_page": "removed page"}.get(e["kind"], e["kind"])
    line = f"- **{e['competitor']}** {kind} ({e['page_type']}): {clip(e['title'], 90)} {short_any(e['url'])}"
    if e.get("detail"):
        line += f". Changed: {clip(e['detail'], 120)}"
    if e.get("suggested_action") and e["suggested_action"].lower() != "none":
        line += f". Suggested: {clip(e['suggested_action'], 120)}"
    return line


def status_table(status: dict) -> str:
    rows = ["| Step | Result |", "|---|---|"]
    for step, s in status.items():
        rows.append(f"| {step} | {s} |")
    return "\n".join(rows)


def previous_run(runs_dir: Path, today: str) -> dict | None:
    files = sorted(p for p in runs_dir.glob("*.json") if p.stem < today)
    return json.loads(files[-1].read_text()) if files else None


def run_record(store, status: dict, inv_diff: dict, gsc_totals: dict | None) -> dict:
    return {"status": status, "inventory_diff": inv_diff, "gsc_totals": gsc_totals,
            "questions": {q["id"]: {"score": q.get("priority_score"), "action": q.get("recommended_action"),
                                    "level": (q.get("coverage") or {}).get("level")} for q in live(store)}}


# ---- daily -------------------------------------------------------------------------
def daily(store, today: str, status: dict, inv_diff: dict, findings: dict | None, prev: dict | None) -> str:
    qs = live(store)
    acts = [q for q in qs if q["recommended_action"] in ACTIONABLE]
    top = one_per_cluster(acts, 5)
    parts = [f"# Daily Organic Opportunities, {today}", "",
             "Generated by `demand daily` from the buyer-question store. Scores are explained; "
             "anything not measured yet is named, never guessed.", "",
             status_table(status), "", "## Highest Priority", ""]
    parts += [opportunity_block(store, q) + "\n" for q in top] or ["Nothing actionable today.\n"]

    parts += ["## Changes Since Yesterday", ""]
    changes = []
    if prev:
        pq = prev.get("questions", {})
        new_q = [q for q in qs if q["id"] not in pq]
        moved = [(q, pq[q["id"]]["score"]) for q in qs if q["id"] in pq and pq[q["id"]]["score"] is not None
                 and q.get("priority_score") is not None and abs(q["priority_score"] - pq[q["id"]]["score"]) >= 10]
        if new_q:
            changes.append(f"- {len(new_q)} new question(s); highest: \"{clip(new_q[0]['canonical_question'], 100)}\" "
                           f"(score {new_q[0]['priority_score']})")
        for q, old in moved[:5]:
            changes.append(f"- Score {old} to {q['priority_score']}: \"{clip(q['canonical_question'], 90)}\"")
    else:
        changes.append("- First run: no earlier run to compare against.")
    for k, label in (("added", "New page"), ("changed", "Edited page"), ("removed", "Removed page")):
        for u in (inv_diff or {}).get(k, [])[:6]:
            changes.append(f"- {label} on the site: {short(u)}")
    if findings:
        for r in findings["new"][:3]:
            changes.append(f"- New search: \"{clip(r['query'], 90)}\" ({r['impressions']} impressions, position {r['position']:.0f})")
    since_c = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    changes += [event_line(e) for e in competitor_events(store, since_c)[:6]]
    parts += (changes or ["- No material changes."]) + [""]

    improve = one_per_cluster([q for q in acts if q["recommended_action"] in ("UPDATE", "EXPAND", "CONSOLIDATE")
                               and q not in top], 5)
    parts += ["## Existing Content To Improve", ""]
    parts += [f"- **{short((q.get('coverage') or {}).get('best_url'))}**: {q['recommended_action'].lower()} to answer "
              f"\"{clip(q['canonical_question'], 100)}\" (score {q['priority_score']})" for q in improve] or ["- Nothing pressing."]
    parts.append("")

    since = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    fresh = [q for q in qs if (q.get("date_first_seen") or "") >= since]
    parts += ["## New Questions Discovered", ""]
    parts += [f"- \"{clip(q['canonical_question'], 120)}\" (score {q['priority_score']}, {q['topic'] or 'unclassified'})"
              for q in fresh[:8]] or ["- None since the last run."]
    parts.append("")

    quiet = sum(1 for q in qs if q["recommended_action"] in ("MONITOR", "IGNORE"))
    parts += ["## No Action Needed", "",
              f"- {quiet} questions are already covered or off-positioning (MONITOR / IGNORE).",
              f"- {len(acts) - len(top)} other actionable questions sit below today's top {len(top)}; "
              "see the weekly brief for the full picture.", ""]
    return "\n".join(parts)


# ---- weekly ------------------------------------------------------------------------
def _positioning() -> dict:
    import yaml
    p = GROWTH / "config/positioning.yaml"
    return yaml.safe_load(p.read_text()) if p.exists() else {"themes": []}


def _core_themes() -> set[str]:
    return {t["id"] for t in _positioning().get("themes", []) if float(t.get("weight", 0)) >= 0.9}


def _theme_label(theme_id: str) -> str:
    return next((t["label"] for t in _positioning().get("themes", []) if t["id"] == theme_id), theme_id)


def topic_share(store, findings: dict | None) -> list[tuple[str, int, float]]:
    imp: dict[str, int] = {}
    for q in live(store):
        sd = q.get("search_demand")
        if sd:
            imp[q["topic"] or "unclassified"] = imp.get(q["topic"] or "unclassified", 0) + sd["impressions"]
    total = sum(imp.values()) or 1
    return sorted(((t, i, i / total) for t, i in imp.items()), key=lambda x: -x[1])


def weekly_questions(store, today: str, findings: dict | None) -> str:
    qs = live(store)
    week = (date.fromisoformat(today) - timedelta(days=7)).isoformat()
    new = [q for q in qs if (q.get("date_first_seen") or "") >= week]
    observed_new = [q for q in new if any(e["evidence_class"] == "observed" for e in evidence_for(store, q["id"]))]
    growing = [q for q in qs if q.get("trend") == 1.0]
    recurring = [q for q in qs if q["frequency"] >= 3]
    commercial = [q for q in new if (q.get("commercial_intent") or 0) >= 1.0]
    create = one_per_cluster([q for q in qs if q["recommended_action"] == "CREATE"], 8)
    update = one_per_cluster([q for q in qs if q["recommended_action"] in ("UPDATE", "EXPAND", "CONSOLIDATE")], 8)

    def bullet(q, extra=""):
        return f"- \"{clip(q['canonical_question'], 140)}\" (score {q['priority_score']}{extra})"

    parts = [f"# Weekly Buyer Questions, week ending {today}", "",
             f"{len(qs)} canonical questions in the store, {len(new)} first seen this week "
             f"({len(observed_new)} from real buyer wording).", ""]
    sections = [
        ("Genuinely new questions", one_per_cluster(observed_new, 10), lambda q: ""),
        ("Growing questions", one_per_cluster(growing, 8),
         lambda q: f", {q['search_demand']['impressions']} impressions" if q.get("search_demand") else ""),
        ("Recurring questions", one_per_cluster(recurring, 8), lambda q: f", seen {q['frequency']}x"),
        ("Newly commercial questions", one_per_cluster(commercial, 8), lambda q: ""),
        ("Should become content", create, lambda q: f", {q['recommended_asset_type']}"),
        ("Should update existing content", update,
         lambda q: f", {short((q.get('coverage') or {}).get('best_url'))}"),
    ]
    for title, items, extra in sections:
        parts += [f"## {title}", ""] + ([bullet(q, extra(q)) for q in items] or ["- None this week."]) + [""]
    wording = [e for e in store.evidence.values() if e["evidence_class"] == "observed"
               and (e.get("observed_date") or "") >= week and (e.get("match") or {}).get("method") in ("similarity", "adjudicated", "exact")]
    parts += ["## New wording for existing questions", ""]
    parts += [f"- \"{clip(e['raw_wording'], 140)}\"  →  {clip(store.questions[e['question_id']]['canonical_question'], 80)}"
              for e in wording[:10]] or ["- None this week."]
    new_pages = [e for e in comp_watch.load_events(store.dir, week) if e["kind"] == "new_page"]
    urls = {e["url"]: e for e in new_pages}
    addressed = []
    for q in qs:
        hits = [p for p in (q.get("competitor_pages") or []) if p["url"] in urls]
        if hits:
            addressed.append(f"- \"{clip(q['canonical_question'], 110)}\": " +
                             "; ".join(f"{p['competitor']} {short_any(p['url'])}" for p in hits[:2]))
    parts += ["", "## Questions competitors are starting to address", ""]
    parts += addressed[:10] or ["- No new competitor pages on our buyer questions this week."]
    parts += ["",
              "## Questions gaining AI or search visibility", ""]
    if findings:
        parts += [f"- \"{clip(r['query'], 120)}\" ({r.get('prev_impressions', 0)} to {r['impressions']} impressions)"
                  for r in findings["growing"][:8]] or ["- None growing this period."]
    parts += ["- AI visibility: AI-answer tracking not connected yet.", ""]
    return "\n".join(parts)


def primary_actions(acts: list[dict], n: int = 5) -> list[dict]:
    """Max n actions. All competitor comparison pages count as ONE action (one decision)."""
    # A comparison question needs its own page unless a post or guide already answers it;
    # "expand the homepage into a GrowthX comparison" is never the right call.
    def is_cmp(q):
        cov = q.get("coverage") or {}
        answered = (cov.get("best_page_type") in ("post", "guide")
                    and cov.get("level") in ("PARTIAL_COVERAGE", "STRONG_COVERAGE"))
        return q["recommended_asset_type"] == "comparison page" and not answered
    comparisons = [q for q in acts if is_cmp(q)]
    out, placed = [], False
    for q in acts:
        if is_cmp(q):
            if not placed:
                out.append({"comparison_group": comparisons, "priority_score": q["priority_score"]})
                placed = True
            continue
        if q["question_cluster"] in {x.get("question_cluster") for x in out}:
            continue
        out.append(q)
        if len(out) == n:
            break
    return out[:n]


def weekly_brief(store, today: str, findings: dict | None, inv_diff: dict) -> str:
    qs = live(store)
    acts = [q for q in qs if q["recommended_action"] in ACTIONABLE]
    primary = primary_actions(acts)
    week = (date.fromisoformat(today) - timedelta(days=7)).isoformat()
    t = (findings or {}).get("totals")
    parts = [f"# Weekly Organic Brief, week ending {today}", "", "## What changed?", ""]
    if t:
        parts.append(f"- Google Search: {t['impressions']} impressions and {t['clicks']} clicks over 28 days "
                     f"across {t['queries']} searches (previous 28 days: {t['prev_impressions']} impressions, "
                     f"{t['prev_queries']} searches).")
    for k, label in (("added", "New pages"), ("changed", "Edited pages")):
        urls = (inv_diff or {}).get(k, [])
        if urls:
            parts.append(f"- {label}: " + ", ".join(short(u) for u in urls[:8]))
    share = topic_share(store, findings)
    if share:
        top_t, top_i, top_s = share[0]
        parts.append(f"- Where search attention lands: " + ", ".join(f"{t_} {s:.0%}" for t_, _, s in share[:4]) + ".")
        core_ids = _core_themes()
        core = sum(s_ for t_, _, s_ in share if t_ in core_ids)
        if core < 0.3:
            top_label = _theme_label(share[0][0])
            parts.append(f"- **Positioning gap:** only {core:.0%} of search impressions reach questions about the core offer. "
                         f"The largest share goes to: {top_label} ({share[0][2]:.0%}).")
    if findings and findings.get("page_share"):
        p = findings["page_share"][0]
        parts.append(f"- {short(p['page'])} takes {p['share']:.0%} of all search impressions.")
    parts += ["", "## What did buyers start asking?", ""]
    new = one_per_cluster([q for q in qs if (q.get("date_first_seen") or "") >= week
                           and any(e["evidence_class"] == "observed" for e in evidence_for(store, q["id"]))], 6)
    parts += [f"- \"{clip(q['canonical_question'], 130)}\"" for q in new] or ["- No new observed questions this week."]
    non_en = [q for q in qs if any(ord(ch) > 127 for ch in q["canonical_question"]) or
              any(w in normalize(q["canonical_question"]).split() for w in ("ich", "suche", "jakie", "quelle", "für", "pour"))]
    if non_en:
        parts.append(f"- {len(non_en)} question(s) arrive in other languages (German, Polish, French): international "
                     "buyers are asking too. Noted, not acted on.")
    parts += ["", "## What questions are becoming more important?", ""]
    grow = one_per_cluster([q for q in qs if q.get("trend") in (1.0, 0.8) and q["recommended_action"] in ACTIONABLE], 5)
    parts += [f"- \"{clip(q['canonical_question'], 130)}\" (score {q['priority_score']})" for q in grow] or ["- Nothing rising yet."]
    parts += ["", "## What gained or lost search visibility?", ""]
    if findings:
        parts += [f"- Up: \"{clip(r['query'], 100)}\" ({r.get('prev_impressions', 0)} to {r['impressions']})" for r in findings["growing"][:4]]
        parts += [f"- Down: \"{clip(r['query'], 100)}\" ({r['prev_impressions']} to {r['impressions']})" for r in findings["declining"][:4]]
        parts += [f"- Striking distance (position 8-20): \"{clip(r['query'], 100)}\" (position {r['position']:.0f})"
                  for r in findings["striking_distance"][:3]]
    parts += ["", "## What's outperforming on YouTube?", ""]
    try:
        from . import youtube as yt_src
        cfg = yt_src.load_cfg()
        allouts = sorted(yt_src.read_outliers(cfg["repo"], cfg["min_multiplier"]),
                         key=lambda o: (o.get("run") or "", o.get("multiplier") or 0), reverse=True)
        by_url = {e["source_url"]: e for e in store.evidence.values() if e["source"] == "youtube_outlier"}
        icp = [o for o in allouts if o["lens"] == "icp"][:5]
        craft = [o for o in allouts if o["lens"] == "craft"][:4]
        parts.append("**Channels your buyers watch (ICP lens):**")
        for o in icp:
            e = by_url.get(o["url"])
            q = store.questions.get(e["question_id"]) if e and e.get("question_id") else None
            parts.append(f"- {o['multiplier']:.0f}x {o['channel']}: \"{clip(o['title'], 90)}\""
                         + (f" (matches \"{clip(q['canonical_question'], 70)}\")" if q else " (no matching buyer question yet)"))
        if not icp:
            parts.append("- No ICP-channel outliers above the threshold yet.")
        parts += ["", "**Packaging ideas from builder channels (craft lens, not buyer evidence):**"]
        parts += [f"- {o['multiplier']:.0f}x {o['channel']}: \"{clip(o['title'], 90)}\"" for o in craft] or ["- None this week."]
    except Exception as ex:
        parts.append(f"- YouTube outlier agent unavailable: {ex}")
    parts += ["", "## What gained or lost AI visibility?", "", "- AI-answer tracking not connected yet.",
              "", "## What did competitors do?", ""]
    cev = competitor_events(store, week)
    parts += [event_line(e) for e in cev[:10]] or ["- No material changes on the 10 tracked competitor sites this week."]
    covered_by_them = [q for q in acts if q.get("competitor_pages")]
    if covered_by_them:
        parts.append(f"- {len(covered_by_them)} of our open questions already have a competitor page on them "
                     "(see each opportunity's competitive evidence).")
    parts += ["", "## Primary actions (max 5)", ""]
    for i, q in enumerate(primary, 1):
        if "comparison_group" in q:
            names = sorted({m.group(1) for x in q["comparison_group"]
                            for m in [COMPETITOR_RE.search(normalize(x["canonical_question"]))] if m})
            parts.append(f"{i}. **CREATE** competitor comparison pages ({len(q['comparison_group'])} questions, "
                         f"no dedicated page today): {', '.join(names)}. Start with the top-scoring one: "
                         f"\"{clip(q['comparison_group'][0]['canonical_question'], 110)}\" (score {q['priority_score']})")
            continue
        cov = q.get("coverage") or {}
        parts.append(f"{i}. **{q['recommended_action']}** {q['recommended_asset_type']}: \"{clip(q['canonical_question'], 140)}\" "
                     f"(score {q['priority_score']}" + (f", start from {short(cov.get('best_url'))}" if cov.get("best_url") else "") + ")")
    parts += ["", "## What should we create?", ""]
    shown = {id(q) for q in primary} | {id(x) for g in primary for x in g.get("comparison_group", [])}
    parts += [f"- {q['recommended_asset_type']}: \"{clip(q['canonical_question'], 120)}\" ({q['priority_score']})"
              for q in one_per_cluster([q for q in acts if q["recommended_action"] == "CREATE" and id(q) not in shown], 5)] or ["- See primary actions."]
    parts += ["", "## What should we update?", ""]
    parts += [f"- {short((q.get('coverage') or {}).get('best_url'))}: \"{clip(q['canonical_question'], 110)}\" ({q['priority_score']})"
              for q in one_per_cluster([q for q in acts if q["recommended_action"] != "CREATE" and id(q) not in shown], 5)] or ["- See primary actions."]
    parts += ["", "## What should we distribute?", ""]
    dist = [q for q in qs if q["recommended_action"] == "MONITOR" and q.get("search_demand")
            and (q.get("product_relevance") or 0) >= 0.7]
    parts += [f"- {short((q.get('coverage') or {}).get('best_url'))} already answers \"{clip(q['canonical_question'], 100)}\"; "
              f"share it on LinkedIn and the newsletter" for q in one_per_cluster(dist, 4)] or [
        "- No well-covered core-offer page has search demand yet; distribution candidates appear once they do."]
    parts += ["", "## What should we ignore?", ""]
    ign = [q for q in qs if (q.get("product_relevance") or 1) < 0.5 and q.get("search_demand")]
    imp = sum(q["search_demand"]["impressions"] for q in ign)
    parts.append(f"- {len(ign)} off-positioning questions with search demand ({imp} impressions). Keep the pages "
                 "that rank, but don't write more for this audience.")
    parts += ["", "## What experiments should we run?", ""]
    exp = []
    if findings and findings.get("low_ctr"):
        r = findings["low_ctr"][0]
        exp.append(f"- Rewrite the title and description of {short(r['top_page'])}: \"{clip(r['query'], 80)}\" gets "
                   f"{r['impressions']} impressions at position {r['position']:.0f} with {r['clicks']} clicks.")
    comp = [q for q in acts if q.get("competitive_gap")]
    if comp:
        exp.append(f"- Publish one competitor comparison page and track whether it starts getting impressions within 28 days "
                   f"({len(comp)} comparison questions have no page today).")
    parts += exp or ["- None proposed this week."]
    parts.append("")
    return "\n".join(parts)


def write(name: str, body: str, today: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "archive").mkdir(exist_ok=True)
    path = OUT / name
    path.write_text(body)
    (OUT / "archive" / name.replace(".md", f"-{today}.md")).write_text(body)
    return path
