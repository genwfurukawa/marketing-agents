"""Match every live buyer question against the content inventory.

Per question: theme + product_relevance (positioning.yaml), coverage level
(NO / WEAK / PARTIAL / STRONG) with the best URL, a recommended action
(CREATE / EXPAND / UPDATE / CONSOLIDATE / MONITOR / IGNORE) and an asset type.

Lexical matching shortlists candidate pages and gives a provisional level.
judge() hands each question and its candidates to Claude on the subscription
for the final level; verdicts are cached per question + page content hashes.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import yaml

from .adjudicate import AdjudicationError, claude_json
from .normalize import normalize
from .site import cfg as _site_cfg
from .store import short_hash

CONFIG = Path(__file__).resolve().parents[1] / "config/coverage.yaml"
LEVELS = ["NO_COVERAGE", "WEAK_COVERAGE", "PARTIAL_COVERAGE", "STRONG_COVERAGE"]
# Only these compete with each other. Home, service and about pages are meant to
# overlap with posts, so they never count toward overlap.
EDITORIAL = {"post", "guide", "case-study"}
COMPETITORS = Path(__file__).resolve().parents[1] / "config/competitors.yaml"


def _competitor_re() -> re.Pattern:
    """Every competitor name and alias in competitors.yaml (all tiers), normalized."""
    names = set()
    for c in yaml.safe_load(COMPETITORS.read_text())["competitors"]:
        for n in [c["name"], *(c.get("aliases") or [])]:
            n = normalize(n)
            if n:
                names.add(n)
    return re.compile(r"\b(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + r")\b")


COMPETITOR_RE = _competitor_re()

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {"judgments": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "question_id": {"type": "string"},
            "level": {"type": "string", "enum": LEVELS},
            "best_url": {"type": ["string", "null"]},
            "covering_urls": {"type": "array", "items": {"type": "string"}},
            "reason": {"type": "string"},
        },
        "required": ["question_id", "level", "best_url", "covering_urls", "reason"]}}},
    "required": ["judgments"],
}

JUDGE_PROMPT = """You are auditing whether {site} already answers buyer questions.
What the company sells: {offer}

For each question, look only at its candidate pages (title, description, headings, FAQ) and decide:
- STRONG_COVERAGE: a page is substantially about this question and a buyer would get a direct answer.
- PARTIAL_COVERAGE: a page answers part of it, or answers it as one section of a page about something else.
- WEAK_COVERAGE: a page touches the topic but a buyer would not get an answer.
- NO_COVERAGE: none of the candidates answers it.
best_url: the single best candidate URL, or null for NO_COVERAGE.
covering_urls: every candidate URL at PARTIAL or better (used to spot overlap).
reason: one sentence a marketer would understand. Judge from the evidence given; do not assume content you cannot see.

Pages (JSON):
{pages}

Questions (JSON):
{questions}
"""


def _offer() -> str:
    pos = Path(__file__).resolve().parents[1] / "config/positioning.yaml"
    return " ".join(str((yaml.safe_load(pos.read_text()) or {}).get("offer", "")).split()) if pos.exists() else ""


class Coverage:
    def __init__(self, resolver, themes, pages: list[dict], bodies: dict[str, str], cfg: dict | None = None):
        self.r, self.themes = resolver, themes
        self.cfg = cfg or yaml.safe_load(CONFIG.read_text())
        self.pages = [p for p in pages if p["page_type"] not in ("hub", "utility")]
        self.by_url = {p["url"]: p for p in self.pages}
        tok = resolver.norm.tokens
        self.page_tokens = {
            p["url"]: {"title": [tok(p["title"]), tok(p["h1"])],
                       "sections": [tok(h) for h in p["headings"] + p["faq"]],
                       "body": set(tok(bodies.get(p["url"], "")))} for p in self.pages}
        n = len(self.pages) or 1
        df: dict[str, int] = {}
        for pt in self.page_tokens.values():
            for t in pt["body"]:
                df[t] = df.get(t, 0) + 1
        self.idf = {t: math.log((n + 1) / (c + 0.5)) for t, c in df.items()}
        self.idf_unseen = math.log(n + 1) + 1

    # ---- lexical signals ----------------------------------------------------
    def _best(self, q_tokens, candidates) -> float:
        return max((self.r.sim.compare_tokens(q_tokens, c).score for c in candidates if c), default=0.0)

    def _body(self, q_tokens, body: set) -> float:
        w = {t: self.idf.get(t, self.idf_unseen) * self.r.sim.weight(t) for t in q_tokens}
        total = sum(w.values())
        return round(sum(v for t, v in w.items() if t in body) / total, 3) if total else 0.0

    def page_signals(self, q_tokens, url) -> dict:
        pt = self.page_tokens[url]
        return {"title": round(self._best(q_tokens, pt["title"]), 3),
                "section": round(self._best(q_tokens, pt["sections"]), 3),
                "body": self._body(q_tokens, pt["body"])}

    def level(self, s: dict) -> str:
        L = self.cfg["levels"]
        if s["title"] >= L["STRONG"]["title"] and s["body"] >= L["STRONG"]["body"]:
            return "STRONG_COVERAGE"
        t, sec = L["PARTIAL"]["title_or_section"]
        if (s["title"] >= t or s["section"] >= sec) and s["body"] >= L["PARTIAL"]["body"]:
            return "PARTIAL_COVERAGE"
        b, sec = L["WEAK"]["body_or_section"]
        if s["body"] >= b or s["section"] >= sec:
            return "WEAK_COVERAGE"
        return "NO_COVERAGE"

    # ---- per question --------------------------------------------------------
    def evidence_text(self, q: dict) -> str:
        raws = [e["raw_wording"] for e in self.r.store.evidence.values() if e["question_id"] == q["id"]]
        return " ".join([q["canonical_question"]] + raws)

    def lexical(self, q: dict) -> dict:
        # Canonical wording only: a question that absorbed many search variants
        # would otherwise match pages on a diluted soup of every variant's words.
        q_tokens = self.r.norm.tokens(q["canonical_question"])
        scored = []
        for p in self.pages:
            s = self.page_signals(q_tokens, p["url"])
            scored.append({"url": p["url"], "level": self.level(s),
                           "rank": 2 * s["title"] + s["section"] + s["body"], **s})
        scored.sort(key=lambda x: (-x["rank"], x["url"]))
        cands = scored[: self.cfg["candidates"]]
        best = max(cands, key=lambda x: (LEVELS.index(x["level"]), x["rank"])) if cands else None
        level = best["level"] if best else "NO_COVERAGE"
        return {"level": level, "best_url": best["url"] if best and level != "NO_COVERAGE" else None,
                "covering_urls": [c["url"] for c in cands if c["level"] in LEVELS[2:]],
                "method": "lexical", "reason": None,
                "candidates": [{k: c[k] for k in ("url", "level", "title", "section", "body")} for c in cands]}

    def judge_key(self, q: dict, cov: dict) -> str:
        """Question + candidate set. Page edits are checked separately (cover_hashes)."""
        return short_hash(q["normalized_question"], *sorted(c["url"] for c in cov["candidates"]), n=16)

    def cover_hashes(self, cov: dict) -> dict[str, str]:
        """Hashes of the pages the verdict rests on: best_url and covering_urls."""
        urls = set(cov.get("covering_urls") or []) | ({cov["best_url"]} if cov.get("best_url") else set())
        return {u: self.by_url[u]["content_hash"] for u in sorted(urls) if u in self.by_url}

    def action(self, cov: dict, relevance: float | None) -> str:
        if relevance is not None and relevance < self.themes.ignore_below:
            return "MONITOR" if cov["level"] in LEVELS[2:] else "IGNORE"
        # Overlap alone is not a problem (posts on one topic should link to each
        # other). CONSOLIDATE waits for Phase 3: two of these pages splitting
        # Search Console impressions for the same queries.
        return self.cfg["actions"][cov["level"]]

    @staticmethod
    def asset_type(text: str) -> str:
        t = normalize(text)
        if COMPETITOR_RE.search(t) or re.search(r"\b(vs|versus|alternatives? to)\b", t):
            return "comparison page"
        if any(normalize(b) in t for b in _site_cfg()["brand_terms"]):
            return "about / service page"
        if re.search(r"\b(cost|price|pricing|budget|pay)\b", t):
            return "pricing / ROI page"
        if re.search(r"\b(best|top)\b.*\b(agenc|partner|firm|consultant|tool|provider)", t) \
                or re.match(r"^(which|who)\b", t):
            return "shortlist / buyer's guide"
        if re.match(r"^what (is|are)\b", t):
            return "explainer"
        return "guide / playbook post"

    def live(self) -> list[dict]:
        return sorted((q for q in self.r.store.questions.values() if q["status"] != "merged"), key=lambda q: q["id"])

    def run(self) -> dict:
        """Lexical pass for every question; keeps a cached Claude verdict while its inputs are unchanged."""
        counts: dict[str, int] = {}
        for q in self.live():
            cov = self.lexical(q)
            cov["judge_key"] = self.judge_key(q, cov)
            prev = q.get("coverage") or {}
            # Reuse Claude's verdict unless the candidate set changed or a page it
            # relied on was edited. Edits to pages it ruled out don't force a re-judge.
            if prev.get("method") == "claude" and prev.get("judge_key") == cov["judge_key"] \
                    and prev.get("cover_hashes") == self.cover_hashes(prev):
                cov.update({k: prev[k] for k in ("level", "best_url", "covering_urls", "method", "reason", "cover_hashes")})
            self.apply(q, cov)
            counts[cov["level"]] = counts.get(cov["level"], 0) + 1
        return counts

    def apply(self, q: dict, cov: dict) -> None:
        cov["best_page_type"] = self.by_url.get(cov.get("best_url") or "", {}).get("page_type")
        cov["overlap_urls"] = [u for u in cov["covering_urls"]
                               if self.by_url.get(u, {}).get("page_type") in EDITORIAL]
        if len(cov["overlap_urls"]) < 2:
            cov["overlap_urls"] = []
        theme = self.themes.classify(self.evidence_text(q))
        q["coverage"] = cov
        q["topic"] = theme["id"] if theme else None
        q["product_relevance"] = theme["weight"] if theme else None
        q["topic_match"] = theme["hits"] if theme else []
        q["recommended_action"] = self.action(cov, q["product_relevance"])
        q["recommended_asset_type"] = self.asset_type(q["canonical_question"])

    # ---- Claude verdicts ------------------------------------------------------
    def pending_judgments(self) -> list[dict]:
        return [q for q in self.live() if (q.get("coverage") or {}).get("method") != "claude"]

    def page_card(self, url: str) -> dict:
        p = self.by_url[url]
        return {"url": url, "type": p["page_type"], "title": p["title"], "h1": p["h1"],
                "description": p["description"], "headings": p["headings"][:25], "faq": p["faq"][:10]}

    def judge(self, limit: int | None = None, call=None) -> dict:
        call = call or (lambda prompt: claude_json(prompt, JUDGE_SCHEMA))
        todo = self.pending_judgments()[: limit or None]
        size = self.cfg["judge_batch"]
        decided = failed = 0
        for i in range(0, len(todo), size):
            batch = todo[i:i + size]
            urls = sorted({c["url"] for q in batch for c in q["coverage"]["candidates"]})
            prompt = JUDGE_PROMPT.format(site=_site_cfg()["base_url"], offer=_offer(),
                pages=json.dumps([self.page_card(u) for u in urls], indent=1),
                questions=json.dumps([{"question_id": q["id"], "question": self.evidence_text(q)[:600],
                                       "candidate_urls": [c["url"] for c in q["coverage"]["candidates"]]}
                                      for q in batch], indent=1))
            try:
                out = call(prompt)
            except AdjudicationError:
                failed += len(batch)
                raise
            got = {j["question_id"]: j for j in out.get("judgments", []) if j.get("level") in LEVELS}
            for q in batch:
                j = got.get(q["id"])
                if not j:
                    failed += 1
                    continue
                cands = {c["url"] for c in q["coverage"]["candidates"]}
                cov = dict(q["coverage"], level=j["level"], method="claude", reason=j["reason"].strip(),
                           best_url=j["best_url"] if j["best_url"] in cands else None,
                           covering_urls=[u for u in j["covering_urls"] if u in cands])
                cov["cover_hashes"] = self.cover_hashes(cov)
                self.apply(q, cov)
                decided += 1
        return {"asked": len(todo), "decided": decided, "missing": failed}
