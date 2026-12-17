"""Competitor watcher (PRD section 14): the knitknot + watch tiers in competitors.yaml.

Per run, per competitor:
  1. Sitemap diff: new and removed URLs. A sitemap that fails to load is
     "failed to collect", never "pages removed".
  2. Fetch a bounded set of pages: homepage, pricing, new URLs, URLs whose
     sitemap lastmod changed (max_pages per competitor). robots.txt respected.
  3. Material change only: title / meta description / H1 / H2 set changed, or
     visible text length moved by more than text_change. Minor HTML churn is ignored.
  4. First run is a silent baseline (no alerts).
Every sitemap URL slug is mapped to buyer questions ("GrowthX has a page on
this"), which feeds the competitor_gap scoring signal. Claude (subscription)
is asked only about material events: is this actionable for SuperMarketers?
"""
from __future__ import annotations

import hashlib
import html as htmllib
import json
import re
import time
import urllib.error
import urllib.request
import urllib.robotparser
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from .adjudicate import AdjudicationError, claude_json
from .normalize import normalize
from .site import cfg as _site_cfg

GROWTH = Path(__file__).resolve().parents[1]
CONFIG = GROWTH / "config/competitors.yaml"
WATCH_TIERS = ("knitknot", "watch")
UA = _site_cfg()["watcher_user_agent"]

PAGE_TYPES = [  # first match wins, on the URL path; deliberately narrow
    ("pricing", r"^/(pricing|plans|packages)/?$"),
    ("comparison", r"(-vs-|/vs/|-versus-)"),
    ("alternatives", r"alternatives?(-to)?(/|$|-)"),
    ("tool", r"^/(tools?|free-tools?|calculators?|graders?)(/|$)|(calculator|grader|generator|checker)/?$|^/free-"),
    ("case-study", r"(case-stud|^/customers?/|^/clients?/|^/results/|^/work/)"),
    ("research", r"(^/(research|reports?)/|state-of-|-report/?$|-benchmark|-survey/?$)"),
    ("service", r"^/(services?|solutions?|offer|how-it-works|what-we-do)(/|$)"),
    ("post", r"(/blog/|/articles?/|/guides?/|/insights?/|/resources?/|/learn/|/posts?/)"),
]
SKIP_PATH = re.compile(r"/(tag|tags|category|categories|author|page)/|/feed/?$|\.(xml|pdf|jpg|png|webp)$", re.I)
ACTIONABLE_TYPES = {"comparison", "alternatives", "tool", "research", "pricing", "service", "case-study"}

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {"events": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "string"}, "actionable": {"type": "boolean"},
                       "why": {"type": "string"}, "suggested_action": {"type": "string"}},
        "required": ["id", "actionable", "why", "suggested_action"]}}},
    "required": ["events"],
}
JUDGE_PROMPT = """What our company sells: {offer}
Below are changes on competitors' websites. For each, decide if it creates an actionable opportunity or threat for us (e.g. a new comparison page naming us or our category, a new free tool, a pricing or positioning shift, research we should answer). Routine blog posts on unrelated topics are not actionable.
Return one entry per id: actionable (true/false), why (one sentence), suggested_action (one short imperative, or "none").

Events (JSON):
"""


class FetchError(RuntimeError):
    pass


def load_cfg() -> list[dict]:
    return [c for c in yaml.safe_load(CONFIG.read_text())["competitors"] if c.get("tier") in WATCH_TIERS]


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


# ---- fetching ---------------------------------------------------------------------
class Fetcher:
    def __init__(self, delay: float = 0.5, timeout: int = 20):
        self.delay, self.timeout = delay, timeout
        self.robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    def allowed(self, url: str) -> bool:
        host = "{0.scheme}://{0.netloc}".format(urlsplit(url))
        if host not in self.robots:
            # Fetched with OUR user agent: RobotFileParser.read() uses Python's default UA,
            # which firewalls often 403, and the stdlib then treats the whole site as
            # disallowed. Google's rule: a 4xx on robots.txt means no restrictions.
            rp = urllib.robotparser.RobotFileParser(host + "/robots.txt")
            try:
                req = urllib.request.Request(host + "/robots.txt", headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    rp.parse(r.read().decode("utf-8", "replace").splitlines())
            except urllib.error.HTTPError as e:
                rp = None if 400 <= e.code < 500 else rp
                if rp is not None:
                    rp.disallow_all = True  # 5xx: the site is unhealthy, stay off this run
            except Exception:
                rp = None
            self.robots[host] = rp
        rp = self.robots[host]
        return True if rp is None else rp.can_fetch(UA, url)

    def __call__(self, url: str) -> str:
        if not self.allowed(url):
            raise FetchError(f"robots.txt disallows {url}")
        time.sleep(self.delay)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            raise FetchError(f"{type(e).__name__}: {str(e)[:120]}") from e


def sitemap_urls(fetch, root: str, max_subs: int = 40) -> dict[str, str | None]:
    """url -> lastmod (or None). Follows one level of sitemap index."""
    def parse(xml):
        out = {}
        for block in re.findall(r"<(?:url|sitemap)>(.*?)</(?:url|sitemap)>", xml, re.S):
            loc = re.search(r"<loc>\s*([^<\s]+)", block)
            lm = re.search(r"<lastmod>\s*([^<\s]+)", block)
            if loc:
                out[htmllib.unescape(loc.group(1))] = lm.group(1)[:10] if lm else None
        return out
    top = parse(fetch(root))
    urls = {u: m for u, m in top.items() if not u.endswith(".xml")}
    for sub in [u for u in top if u.endswith(".xml")][:max_subs]:
        urls.update({u: m for u, m in parse(fetch(sub)).items() if not u.endswith(".xml")})
    return urls


def page_type(url: str) -> str:
    path = urlsplit(url).path.lower() or "/"
    if path in ("/", ""):
        return "home"
    for name, pat in PAGE_TYPES:
        if re.search(pat, path):
            return name
    return "page"


def snapshot(raw: str) -> dict:
    """The parts of a page whose change is material. No body text stored."""
    def first(pat):
        m = re.search(pat, raw, re.I | re.S)
        return htmllib.unescape(re.sub(r"<[^>]+>|\s+", " ", m.group(1))).strip() if m else ""
    body = re.sub(r"(?is)<(script|style|svg|noscript|nav|footer)[^>]*>.*?</\1>", " ", raw)
    text = re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", body))).strip()
    h2 = sorted({htmllib.unescape(re.sub(r"<[^>]+>|\s+", " ", h)).strip()
                 for h in re.findall(r"(?is)<h2[^>]*>(.*?)</h2>", body)} - {""})
    return {"title": first(r"<title[^>]*>(.*?)</title>"),
            "description": first(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)'),
            "h1": first(r"<h1[^>]*>(.*?)</h1>"), "h2": h2[:40],
            "words": len(text.split()), "hash": hashlib.sha1(text.encode()).hexdigest()[:12]}


def material_diff(old: dict, new: dict, text_change: float = 0.15) -> list[str]:
    changed = [k for k in ("title", "description", "h1") if (old.get(k) or "") != (new.get(k) or "")]
    if set(old.get("h2") or []) != set(new.get("h2") or []):
        changed.append("sections")
    ow = old.get("words") or 0
    if ow and abs(new["words"] - ow) / ow > text_change:
        changed.append(f"text length {ow} to {new['words']} words")
    return changed


# ---- the run ------------------------------------------------------------------------
def event_id(*parts: str) -> str:
    return "X-" + hashlib.sha1("\x1f".join(parts).encode()).hexdigest()[:12]


def watch_one(comp: dict, state: dict | None, fetch, today: str, max_pages: int = 25) -> tuple[dict, list[dict], str]:
    """Returns (new state, events, status line). Never raises on fetch problems."""
    base = "https://" + comp["domain"]
    # Baseline = never successfully collected (a failed first run leaves an empty state).
    baseline = not (state and state.get("urls"))
    state = state if state and state.get("urls") else {"urls": {}, "pages": {}}
    events: list[dict] = []
    try:
        current = sitemap_urls(fetch, base + comp["sitemap"])
    except FetchError as e:
        return state, [], f"FAILED to collect sitemap ({e})"
    current = {u: m for u, m in current.items() if not SKIP_PATH.search(urlsplit(u).path)}
    old = state["urls"]
    added = sorted(set(current) - set(old))
    removed = sorted(set(old) - set(current))
    lastmod_changed = sorted(u for u in set(current) & set(old) if current[u] and current[u] != old[u].get("lastmod"))
    urls = {}
    for u, lm in current.items():
        prev = old.get(u) or {}
        urls[u] = {"lastmod": lm, "type": page_type(u), "first_seen": prev.get("first_seen", today),
                   **({"questions": prev["questions"]} if "questions" in prev else {})}
    state["urls"] = urls

    pricing = [u for u in current if page_type(u) == "pricing"][:1]
    to_fetch = list(dict.fromkeys([base + "/"] + pricing + ([] if baseline else added + lastmod_changed)))[:max_pages]
    fetched = failed = 0
    for u in to_fetch:
        try:
            snap = snapshot(fetch(u))
            fetched += 1
        except FetchError:
            failed += 1
            continue
        prev = state["pages"].get(u)
        state["pages"][u] = {**snap, "fetched": today}
        if baseline or prev is None:
            if not baseline and u in added:
                events.append(_event(comp, today, "new_page", u, snap, []))
            continue
        diff = material_diff(prev, snap)
        if diff:
            kind = {"home": "positioning_change", "pricing": "pricing_change"}.get(page_type(u), "changed_page")
            events.append(_event(comp, today, kind, u, snap, diff, prev))
    if not baseline:
        for u in added:
            if u not in state["pages"]:  # beyond the fetch budget: still record that it appeared
                events.append(_event(comp, today, "new_page", u, {"title": _slug_title(u)}, []))
        for u in removed[:50]:
            events.append(_event(comp, today, "removed_page", u, {"title": _slug_title(u)}, []))
        state["pages"] = {u: p for u, p in state["pages"].items() if u in current or u == base + "/"}
    note = "baseline recorded" if baseline else (
        f"{len(added)} new, {len(removed)} removed, {len([e for e in events if e['material']])} material")
    status = f"ok: {len(current)} URLs, {note}" + (f"; {failed} page fetches failed" if failed else "")
    state["last_run"] = today
    return state, events, status


def _slug_title(url: str) -> str:
    seg = [s for s in urlsplit(url).path.split("/") if s]
    return re.sub(r"[-_]+", " ", seg[-1]).strip() if seg else "home"


_THEMES = None


def relevant(text: str, min_weight: float = 0.4) -> bool:
    """On a topic SuperMarketers sells (positioning themes); generic listicles are not."""
    global _THEMES
    if _THEMES is None:
        from .positioning import Themes
        _THEMES = Themes()
    t = _THEMES.classify(text)
    return bool(t) and t["weight"] >= min_weight


def _event(comp, today, kind, url, snap, diff, prev=None) -> dict:
    ptype = page_type(url)
    topic = " ".join([snap.get("title") or "", _slug_title(url)])
    material = kind in ("positioning_change", "pricing_change") or (
        kind in ("new_page", "changed_page") and ptype in ACTIONABLE_TYPES and relevant(topic))
    detail = "; ".join(diff)
    if prev and "title" in diff:
        detail += f' (title was "{prev.get("title", "")[:80]}")'
    return {"id": event_id(comp["name"], kind, url, snap.get("hash", ""), today), "date": today,
            "competitor": comp["name"], "kind": kind, "url": url, "page_type": ptype,
            "title": (snap.get("title") or _slug_title(url))[:200], "detail": detail, "material": material}


# ---- questions competitors address ----------------------------------------------------
def map_to_questions(resolver, states: dict[str, dict], min_score: float = 0.6) -> int:
    """Slug of every editorial URL -> best matching buyer question. Cached per URL."""
    live = resolver.live_questions()
    q_tokens = {q["id"]: resolver.norm.tokens(q["canonical_question"]) for q in live}
    mapped = 0
    for comp, st in states.items():
        for u, meta in st["urls"].items():
            if "questions" in meta or meta["type"] in ("home", "pricing", "page"):
                continue
            words = _slug_title(u)
            toks = resolver.norm.tokens(words)
            hits = []
            if len(toks) >= 2:
                for qid, qt in q_tokens.items():
                    s = resolver.sim.compare_tokens(toks, qt).score
                    if s >= min_score:
                        hits.append((s, qid))
            meta["questions"] = [qid for _, qid in sorted(hits, reverse=True)[:3]]
            mapped += 1
    by_q: dict[str, list[dict]] = {}
    for comp, st in states.items():
        for u, meta in st["urls"].items():
            for qid in meta.get("questions") or []:
                by_q.setdefault(qid, []).append({"competitor": comp, "url": u, "type": meta["type"]})
    for q in resolver.store.questions.values():
        q["competitor_pages"] = by_q.get(q["id"], [])[:6]
    return mapped


# ---- storage ---------------------------------------------------------------------------
def state_dir(data_dir: Path) -> Path:
    return Path(data_dir) / "competitors"


def load_states(data_dir: Path) -> dict[str, dict]:
    d = state_dir(data_dir) / "state"
    return {p.stem: json.loads(p.read_text()) for p in sorted(d.glob("*.json"))} if d.exists() else {}


def save(data_dir: Path, states: dict[str, dict], events: list[dict]) -> None:
    d = state_dir(data_dir)
    (d / "state").mkdir(parents=True, exist_ok=True)
    for name, st in states.items():
        (d / "state" / f"{slug(name)}.json").write_text(json.dumps(st, indent=0, sort_keys=True) + "\n")
    log = d / "events.jsonl"
    seen = {json.loads(l)["id"] for l in log.read_text().splitlines() if l.strip()} if log.exists() else set()
    with log.open("a") as f:
        for e in events:
            if e["id"] not in seen:
                seen.add(e["id"])
                f.write(json.dumps(e, sort_keys=True) + "\n")


def load_events(data_dir: Path, since: str | None = None) -> list[dict]:
    log = state_dir(data_dir) / "events.jsonl"
    rows = [json.loads(l) for l in log.read_text().splitlines() if l.strip()] if log.exists() else []
    return [e for e in rows if not since or e["date"] >= since]


def run(resolver, data_dir: Path, fetch=None, today: str | None = None, comps: list[dict] | None = None) -> dict:
    today = today or date.today().isoformat()
    fetch = fetch or Fetcher()
    comps = comps or load_cfg()
    prior = load_states(data_dir)
    states, events, status = {}, [], {}
    for c in comps:
        st, ev, line = watch_one(c, prior.get(slug(c["name"])), fetch, today)
        states[c["name"]] = st
        events += ev
        status[c["name"]] = line
    map_to_questions(resolver, states)
    save(data_dir, {n: s for n, s in states.items()}, events)
    return {"status": status, "events": events}


def judge(data_dir: Path, events: list[dict], call=None) -> int:
    """Ask Claude whether material events are actionable; results written back to events.jsonl."""
    todo = [e for e in events if e["material"] and "actionable" not in e]
    if not todo:
        return 0
    call = call or (lambda p: claude_json(p, JUDGE_SCHEMA))
    payload = [{k: e[k] for k in ("id", "competitor", "kind", "url", "page_type", "title", "detail")} for e in todo]
    from .coverage import _offer
    out = {v["id"]: v for v in call(JUDGE_PROMPT.format(offer=_offer()) + json.dumps(payload, indent=1)).get("events", [])}
    log = state_dir(data_dir) / "events.jsonl"
    rows = [json.loads(l) for l in log.read_text().splitlines() if l.strip()]
    n = 0
    for r in rows:
        v = out.get(r["id"])
        if v:
            r.update(actionable=v["actionable"], why=v["why"], suggested_action=v["suggested_action"])
            n += 1
    log.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    return n
