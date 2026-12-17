"""Opportunity scoring: one explainable 0-100 score per live question.

Signals come from data already in the store (positioning theme, evidence,
Search Console, coverage). Weights live in config/scoring.yaml.
Unmeasured signals are skipped and listed, never guessed. Every score carries
plain-language reasons, and a task-ranking roll-up (leverage / effort /
evidence / freshness, 0-2) so Friday strategy-reflect can read it.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import yaml

from .coverage import COMPETITOR_RE
from .normalize import normalize

CONFIG = Path(__file__).resolve().parents[1] / "config/scoring.yaml"
SIGNAL_LABELS = {
    "relevance": "positioning fit", "commercial_intent": "buying intent",
    "evidence_quality": "evidence quality", "frequency": "how often it comes up",
    "search_demand": "search demand", "trend": "search trend",
    "coverage_gap": "gap on our site", "competitor_gap": "competitor gap",
    "ai_visibility_gap": "AI visibility gap", "youtube_demand": "YouTube demand",
}


def _kw_pattern(words: list[str]) -> re.Pattern:
    return re.compile(r"\b(" + "|".join(re.escape(normalize(w)) for w in words) + r")\w*")


class Scorer:
    def __init__(self, resolver, cfg: dict | None = None):
        self.r = resolver
        self.cfg = cfg or yaml.safe_load(CONFIG.read_text())
        self.intent = [(c["value"], c["label"], re.compile(c["pattern"])) for c in self.cfg["commercial_intent"]]
        self.proof = [(a, _kw_pattern(a["keywords"])) for a in self.cfg["proof_assets"]]
        self.evidence: dict[str, list[dict]] = {}
        for e in resolver.store.evidence.values():
            if e["question_id"]:
                self.evidence.setdefault(e["question_id"], []).append(e)

    # ---- signals --------------------------------------------------------------
    def signals(self, q: dict) -> tuple[dict, list[str]]:
        c, ev = self.cfg, self.evidence.get(q["id"], [])
        text = normalize(q["canonical_question"])
        s: dict[str, float | None] = {}
        why: list[str] = []

        s["relevance"] = q["product_relevance"] if q["product_relevance"] is not None else 0.5
        why.append(f"{q['topic'] or 'unclassified'} theme (fit {s['relevance']:.1f})")

        val, label = c["default_commercial_intent"], "general question"
        for v, lab, pat in self.intent:
            if pat.search(text):
                val, label = v, lab
                break
        s["commercial_intent"] = val
        why.append(label)

        classes = [e["evidence_class"] for e in ev if e["evidence_class"]]
        s["evidence_quality"] = max((c["evidence_class_value"].get(k, 0) for k in classes), default=0.0)
        n_obs = sum(1 for k in classes if k == "observed")
        why.append(f"{n_obs} observed / {len(ev)} total evidence" if ev else "no evidence rows")
        s["frequency"] = min(1.0, len(ev) / c["frequency_saturation"])

        sd = q.get("search_demand")
        if sd:
            cap = c["search_demand_saturation"]
            s["search_demand"] = round(min(1.0, math.log1p(sd["impressions"]) / math.log1p(cap)), 3)
            why.append(f"{sd['impressions']} search impressions/28d across {sd['searches']} searches"
                       + (f", best position {sd['best_position']:.0f}" if sd.get("best_position") else ""))
            trend = self.trend(ev)
            if trend:
                s["trend"] = c["trend_value"][trend]
                why.append(f"searches {trend}")
        else:
            s["search_demand"] = None
            s["trend"] = None

        cov = q.get("coverage") or {}
        if cov.get("level"):
            s["coverage_gap"] = c["coverage_gap_value"][cov["level"]]
            where = f" ({cov['best_url'].replace('https://supermarketers.ai', '')})" if cov.get("best_url") else ""
            why.append(cov["level"].replace("_", " ").lower() + where)
        else:
            s["coverage_gap"] = None

        comp = COMPETITOR_RE.search(text)
        pages = q.get("competitor_pages")
        level = (q.get("coverage") or {}).get("level")
        if comp:
            s["competitor_gap"] = 1.0
            why.append(f"names a competitor ({comp.group(1)})")
        elif pages:
            # Competitors have a page on it; how much that hurts depends on our own coverage.
            s["competitor_gap"] = {"STRONG_COVERAGE": 0.0, "PARTIAL_COVERAGE": 0.5}.get(level, 1.0)
            names = sorted({p["competitor"] for p in pages})
            why.append(f"{', '.join(names[:3])} {'has' if len(names) == 1 else 'have'} a page on it")
        elif pages is not None:
            s["competitor_gap"] = 0.0  # watcher ran, no competitor page found
        else:
            s["competitor_gap"] = None
        s["ai_visibility_gap"] = None
        yd = q.get("youtube_demand")
        if yd:
            # Positive-only: absence of YouTube evidence says nothing, so it stays unmeasured.
            s["youtube_demand"] = round(max(yd.get("best_tier") or 0, min(1.0, (yd.get("best_multiplier") or 0) / 10)), 3)
            bits = []
            if yd.get("keywords"):
                bits.append(f"{yd['keywords']} YouTube keyword(s)")
            if yd.get("top_outlier"):
                o = yd["top_outlier"]
                bits.append(f"a {o['multiplier']:.0f}x YouTube outlier from {o['channel']}")
            why.append("YouTube: " + ", ".join(bits))
        else:
            s["youtube_demand"] = None
        if q.get("planned_video"):
            why.append(f"already in the video backlog ({q['planned_video']['status']})")
        return s, why

    @staticmethod
    def trend(ev: list[dict]) -> str | None:
        cur = prev = 0
        found = False
        for e in ev:
            m = e.get("engagement") or {}
            if "impressions" in m:
                found = True
                cur += m["impressions"]
                prev += m.get("prev_impressions", 0)
        if not found:
            return None
        if prev == 0:
            return "new"
        ratio = cur / prev
        return "growing" if ratio >= 1.5 else "declining" if ratio <= 0.5 else "flat"

    def firsthand(self, q: dict) -> list[dict]:
        text = normalize(" ".join([q["canonical_question"]] + [e["raw_wording"] for e in self.evidence.get(q["id"], [])][:5]))
        return [a for a, pat in self.proof if pat.search(text)]

    # ---- score -----------------------------------------------------------------
    def score(self, q: dict) -> dict:
        s, why = self.signals(q)
        w = self.cfg["weights"]
        measured = {k: v for k, v in s.items() if v is not None and k != "relevance"}
        base = s["relevance"] * sum(w[k] * v for k, v in measured.items()) / sum(w[k] for k in measured)
        proof = self.firsthand(q)
        mult = 1 + self.cfg["firsthand_multiplier"] if proof else 1.0
        action = q.get("recommended_action") or "CREATE"
        factor = self.cfg["action_factor"].get(action, 1.0)
        classes = [e["evidence_class"] for e in self.evidence.get(q["id"], []) if e["evidence_class"]]
        best = max(classes, key=lambda k: self.cfg["evidence_class_value"].get(k, 0), default="hypothesis")
        cap = self.cfg["evidence_cap"].get(best, 100)
        raw = 100 * base * mult * factor
        total = round(min(cap, raw))
        if raw > cap:
            why.append(f"capped at {cap}: best evidence is {best}")
        top = sorted(measured, key=lambda k: -w[k] * measured[k])[:3]
        unmeasured = [SIGNAL_LABELS[k] for k, v in s.items() if v is None]
        if proof:
            why.append("firsthand proof: " + proof[0]["name"])
        if factor < 1:
            why.append(f"{action.lower()} only (x{factor})")
        explanation = (f"Score {total} because: " + "; ".join(why) + ". Strongest signals after positioning fit: "
                       + ", ".join(SIGNAL_LABELS[k] for k in top) + "."
                       + (f" Not yet measured: {', '.join(unmeasured)}." if unmeasured else ""))
        to2 = lambda x: 2 if x >= 0.67 else 1 if x >= 0.34 else 0
        return {
            "priority_score": total, "explanation": explanation,
            "signals": {k: (round(v, 3) if v is not None else None) for k, v in s.items()},
            "firsthand": [a["url"] for a in proof],
            "worklist": {"leverage": to2(s["relevance"] * s["commercial_intent"]),
                         "effort": self.cfg["effort_by_action"].get(action, 1),
                         "evidence": to2(s["evidence_quality"]),
                         "freshness": to2(s["trend"]) if s.get("trend") is not None else 1},
        }

    def run(self) -> dict:
        n = 0
        for q in self.r.store.questions.values():
            if q["status"] == "merged":
                continue
            res = self.score(q)
            sig = res["signals"]
            q["priority_score"] = res["priority_score"]
            q["score_explanation"] = res["explanation"]
            q["score_signals"] = sig
            q["score_worklist"] = res["worklist"]
            q["firsthand_assets"] = res["firsthand"]
            q["commercial_intent"] = sig["commercial_intent"]
            q["evidence_strength"] = sig["evidence_quality"]
            q["competitive_gap"] = sig["competitor_gap"]
            q["trend"] = sig["trend"]
            q["existing_authority"] = (q.get("coverage") or {}).get("level")
            n += 1
        return {"scored": n}
