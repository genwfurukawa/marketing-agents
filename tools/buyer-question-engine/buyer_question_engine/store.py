"""The canonical buyer-question store: questions.jsonl + evidence.jsonl.

One JSON object per line, sorted by id, written atomically, so a run that
changes nothing leaves the files byte-identical and git diffs stay reviewable.
adjudications.jsonl caches Claude's SAME/RELATED/DISTINCT decisions by text
pair so no pair is ever asked twice.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = ROOT / "data"

# PRD section 6. Scoring-layer fields stay None until Phase 6 fills them.
QUESTION_FIELDS = {
    "id": None, "canonical_question": None, "question_cluster": None,
    "normalized_question": None, "date_first_seen": None, "date_last_seen": None,
    "frequency": 0, "buyer_stage": None, "icp": None, "persona": None,
    "problem": None, "job_to_be_done": None, "topic": None, "category": None,
    "commercial_intent": None, "product_relevance": None, "business_value": None,
    "search_demand": None, "ai_visibility_opportunity": None,
    "competitive_gap": None, "existing_authority": None,
    "evidence_strength": None, "trend": None, "recommended_asset_type": None,
    "recommended_action": None, "priority_score": None,
    # Phase 2: {level, best_url, method, pages, candidates, page_hashes, reason?}
    "coverage": None, "topic_match": [],
    # Phase 6: explanation + per-signal values + task-ranking roll-up
    "score_explanation": None, "score_signals": None, "score_worklist": None,
    "firsthand_assets": [],
    # Phase 5: competitor pages whose URL slug matches this question
    "competitor_pages": None,
    # YouTube outlier agent (read-only import): demand roll-up and planned videos
    "youtube_demand": None, "planned_video": None,
    # active | needs_adjudication | merged
    "status": "active", "merged_into": None, "possible_duplicates": [],
}

# PRD section 7 + the buyer-question pilot's evidence.csv columns.
EVIDENCE_FIELDS = {
    "evidence_id": None, "question_id": None,
    "kind": None,            # question | query | prompt
    "evidence_class": None,  # observed | inferred | hypothesis
    "source": None, "source_type": None, "source_url": None,
    "observed_date": None, "source_date": None, "raw_wording": None,
    "context": None, "speaker_role": None, "persona": None,
    "confidence": None,      # high | medium | low
    "engagement": None, "author_meta": None, "icp_fit_reason": None,
    "underlying_decision": None, "offer_relevance": None,
    "permission_status": None, "limitations": None,
    "match": None,           # {method, score, explain, against}
    "attrs": {},             # source-specific extras (tier, pillar, intent...)
}


def short_hash(*parts: str, n: int = 10) -> str:
    return hashlib.sha1("\x1f".join(p or "" for p in parts).encode()).hexdigest()[:n]


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open() as f:
        return [json.loads(line) for line in f if line.strip()]


def _write(path: Path, rows: list[dict], key: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(
        json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n"
        for r in sorted(rows, key=lambda r: r[key])
    )
    if path.exists() and path.read_text() == body:
        return
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w") as f:
        f.write(body)
    os.replace(tmp, path)


class Store:
    def __init__(self, data_dir: Path | str = DEFAULT_DATA_DIR):
        self.dir = Path(data_dir)
        self.questions: dict[str, dict] = {
            q["id"]: {**QUESTION_FIELDS, **q} for q in _read(self.dir / "questions.jsonl")
        }
        self.evidence: dict[str, dict] = {
            e["evidence_id"]: {**EVIDENCE_FIELDS, **e} for e in _read(self.dir / "evidence.jsonl")
        }
        self.adjudications: dict[str, dict] = {
            a["pair_key"]: a for a in _read(self.dir / "adjudications.jsonl")
        }

    def resolve_id(self, qid: str | None) -> str | None:
        """Follow merged_into so evidence always lands on the surviving question."""
        seen = set()
        while qid and self.questions.get(qid, {}).get("merged_into") and qid not in seen:
            seen.add(qid)
            qid = self.questions[qid]["merged_into"]
        return qid

    def refresh_derived(self) -> None:
        """frequency and first/last seen are computed from evidence, never hand-set."""
        by_q: dict[str, list[dict]] = {}
        for e in self.evidence.values():
            if e["question_id"]:
                by_q.setdefault(e["question_id"], []).append(e)
        for q in self.questions.values():
            rows = by_q.get(q["id"], [])
            dates = sorted(d for d in (e["observed_date"] for e in rows) if d)
            q["frequency"] = len(rows)
            q["date_first_seen"] = dates[0] if dates else None
            q["date_last_seen"] = dates[-1] if dates else None

    def load_inventory(self) -> list[dict]:
        return _read(self.dir / "inventory.jsonl")

    def save_inventory(self, rows: list[dict]) -> None:
        _write(self.dir / "inventory.jsonl", rows, "url")

    def save(self) -> None:
        self.refresh_derived()
        _write(self.dir / "questions.jsonl", list(self.questions.values()), "id")
        _write(self.dir / "evidence.jsonl", list(self.evidence.values()), "evidence_id")
        _write(self.dir / "adjudications.jsonl", list(self.adjudications.values()), "pair_key")
