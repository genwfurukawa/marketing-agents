"""Levels 2-3 dedup: local, deterministic similarity. No API calls.

score = weighted soft-Jaccard over content tokens:
  overlap = sum of matched weights (exact = full token weight,
            related-concept match = related_weight)
  score   = overlap / (weight(A) + weight(B) - overlap)

Generic tokens (company, team...) count at generic_weight so an implied
subject ("I" vs "my SaaS") does not block a match. Every score comes with the
matched pairs so a merge decision is always explainable.

An embedding backend can replace or blend into `score()` later; the
thresholds in config/dedup.yaml stay the contract.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .normalize import stem


@dataclass
class Match:
    score: float
    exact: list[str] = field(default_factory=list)
    related: list[tuple[str, str]] = field(default_factory=list)

    def explain(self) -> str:
        bits = []
        if self.exact:
            bits.append("shared: " + ", ".join(self.exact))
        if self.related:
            bits.append("related: " + ", ".join(f"{a}~{b}" for a, b in self.related))
        return f"{self.score:.2f} ({'; '.join(bits) or 'no overlap'})"


class Similarity:
    def __init__(self, cfg: dict, normalizer):
        self.norm = normalizer
        canon = lambda t: normalizer.synonyms.get(t) or normalizer.synonyms.get(stem(t)) or stem(t)
        self.generic = {canon(t) for t in cfg.get("generic_tokens", [])}
        self.generic_weight = float(cfg.get("generic_weight", 0.3))
        self.related_weight = float(cfg.get("related_weight", 0.5))
        self.related_groups = [
            {canon(t) for t in group} for group in cfg.get("related", [])
        ]

    def weight(self, token: str) -> float:
        return self.generic_weight if token in self.generic else 1.0

    def _related(self, a: str, b: str) -> bool:
        return any(a in g and b in g for g in self.related_groups)

    def compare_tokens(self, a: list[str], b: list[str]) -> Match:
        if not a or not b:
            return Match(0.0)
        set_b = set(b)
        exact = [t for t in a if t in set_b]
        overlap = sum(self.weight(t) for t in exact)
        rest_a = [t for t in a if t not in set_b]
        rest_b = [t for t in b if t not in set(a)]
        related: list[tuple[str, str]] = []
        used: set[str] = set()
        for ta in rest_a:
            for tb in rest_b:
                if tb not in used and self._related(ta, tb):
                    related.append((ta, tb))
                    used.add(tb)
                    overlap += self.related_weight * min(self.weight(ta), self.weight(tb))
                    break
        total = sum(self.weight(t) for t in a) + sum(self.weight(t) for t in b)
        return Match(round(overlap / (total - overlap), 4), exact, related)

    def compare(self, text_a: str, text_b: str) -> Match:
        return self.compare_tokens(self.norm.tokens(text_a), self.norm.tokens(text_b))
