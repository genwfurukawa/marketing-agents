"""Theme classification against config/positioning.yaml.

A text gets the theme with the most keyword hits, so the dominant topic wins:
an AEO guide that mentions "founder" once stays ai_search. Ties go to the lower
weight ("when uncertain, score lower").
The theme weight becomes product_relevance. Deterministic and explainable:
every classification lists the keywords that matched.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from .normalize import normalize

CONFIG = Path(__file__).resolve().parents[1] / "config/positioning.yaml"


class Themes:
    def __init__(self, cfg: dict | None = None):
        cfg = cfg or yaml.safe_load(CONFIG.read_text())
        self.ignore_below = float(cfg.get("ignore_below", 0.3))
        self.themes = []
        for t in cfg["themes"]:
            kws = sorted({normalize(k) for k in t["keywords"] if normalize(k)})
            pattern = re.compile(r"\b(" + "|".join(re.escape(k) for k in kws) + r")\w*")
            self.themes.append({"id": t["id"], "label": t["label"], "weight": float(t["weight"]),
                                "pattern": pattern})

    def classify(self, text: str) -> dict | None:
        norm = normalize(text)
        best = None
        for t in self.themes:
            hits = sorted({m.group(1) for m in t["pattern"].finditer(norm)})
            if not hits:
                continue
            cand = {"id": t["id"], "label": t["label"], "weight": t["weight"], "hits": hits}
            if best is None or (len(hits), -cand["weight"]) > (len(best["hits"]), -best["weight"]):
                best = cand
        return best
