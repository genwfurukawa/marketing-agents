"""The discovery pipeline: raw observation -> evidence row -> canonical question.

observation
  -> already ingested? (evidence_id = hash of source, url, normalized wording)
  -> level 1: exact normalized match
  -> levels 2-3: local similarity vs every live question
       >= same       : attach to that question
       >= ambiguous  : new question, flagged needs_adjudication (Claude decides later)
       >= related    : new question in the nearest question's cluster
       else          : new question, new cluster
  -> search queries never create questions; they attach at >= query_attach or
     stay unmapped and are retried on every run.
Idempotent: re-running the same observations changes nothing.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .normalize import Normalizer, clean_url, last_question_sentence, looks_like_question, normalize
from .similarity import Similarity
from .store import EVIDENCE_FIELDS, QUESTION_FIELDS, Store, short_hash

SAME, RELATED, DISTINCT = "SAME_QUESTION", "RELATED_VARIATION", "DISTINCT_QUESTION"


@dataclass
class Report:
    new_questions: list[str] = field(default_factory=list)
    attached: int = 0
    duplicate_evidence: int = 0
    unmapped_queries: int = 0
    needs_adjudication: list[str] = field(default_factory=list)

    def summary(self) -> str:
        return (f"new questions {len(self.new_questions)}, evidence attached {self.attached}, "
                f"already ingested {self.duplicate_evidence}, unmapped queries {self.unmapped_queries}, "
                f"flagged for adjudication {len(self.needs_adjudication)}")


def pair_key(text_a: str, text_b: str) -> str:
    return short_hash(*sorted((normalize(text_a), normalize(text_b))), n=16)


class Resolver:
    def __init__(self, store: Store, cfg: dict):
        self.store = store
        self.cfg = cfg
        self.t = cfg["thresholds"]
        self.norm = Normalizer(cfg)
        self.sim = Similarity(cfg, self.norm)

    # ---- lookup -------------------------------------------------------------
    def live_questions(self) -> list[dict]:
        return [q for q in self.store.questions.values() if q["status"] != "merged"]

    def by_normalized(self, norm: str) -> dict | None:
        for q in self.store.questions.values():
            if q["normalized_question"] == norm:
                return self.store.questions[self.store.resolve_id(q["id"])]
        return None

    def ranked(self, text: str, exclude: str | None = None) -> list[tuple[dict, object]]:
        toks = self.norm.tokens(text)
        scored = [(q, self.sim.compare_tokens(toks, self.norm.tokens(q["canonical_question"])))
                  for q in self.live_questions() if q["id"] != exclude]
        return sorted(scored, key=lambda x: (-x[1].score, x[0]["id"]))

    # ---- ingest -------------------------------------------------------------
    @staticmethod
    def evidence_id(obs: dict) -> str:
        return "E-" + short_hash(obs.get("source", ""), clean_url(obs.get("source_url") or ""),
                                 normalize(obs["raw_wording"]))

    @staticmethod
    def question_text(obs: dict) -> str:
        if obs.get("question_text"):
            return obs["question_text"]
        if obs.get("kind") == "prompt":
            return last_question_sentence(obs["raw_wording"])
        return obs["raw_wording"].strip()

    def ingest(self, observations: list[dict]) -> Report:
        report = Report()
        # Questions before queries, so a query can attach to a question seen in the same batch.
        order = sorted(observations, key=lambda o: o.get("kind") in ("query", "topic"))
        for obs in order:
            eid = self.evidence_id(obs)
            if eid in self.store.evidence:
                report.duplicate_evidence += 1
                continue
            row = {**EVIDENCE_FIELDS, **{k: v for k, v in obs.items() if k in EVIDENCE_FIELDS}}
            row["evidence_id"] = eid
            row["source_url"] = clean_url(obs.get("source_url") or "") or None
            self.store.evidence[eid] = row
            self._place(row, self.question_text(obs), obs, report)
        self.retry_unmapped(report)
        return report

    def _place(self, row: dict, text: str, obs: dict, report: Report) -> None:
        norm = normalize(text)
        exact = self.by_normalized(norm)
        if exact:
            self._attach(row, exact, "exact", 1.0, "normalized text identical", report)
            return
        ranked = self.ranked(text)
        best_q, best = ranked[0] if ranked else (None, None)
        score = best.score if best else 0.0
        # "topic" evidence (creator video titles, YouTube keywords) never creates a
        # question even when it is phrased like one; it only attaches.
        is_query = row["kind"] == "topic" or (row["kind"] == "query" and not looks_like_question(text))
        if is_query:
            threshold = self.t.get("topic_attach", self.t["query_attach"]) if row["kind"] == "topic" else self.t["query_attach"]
            if best_q and score >= threshold:
                self._attach(row, best_q, "similarity", score, best.explain(), report)
            else:
                row["question_id"] = None
                row["match"] = {"method": "unmapped", "score": score,
                                "against": best_q["id"] if best_q else None,
                                "explain": best.explain() if best else "no questions yet"}
                report.unmapped_queries += 1
            return
        if best_q and score >= self.t["same"]:
            self._attach(row, best_q, "similarity", score, best.explain(), report)
            return
        if best_q and score >= self.t["ambiguous"]:
            cached = self._cached_verdict(text, best_q["canonical_question"])
            if cached == SAME:
                self._attach(row, best_q, "adjudicated", score, "cached SAME_QUESTION verdict", report)
                return
        q = self._new_question(text, obs, ranked, report)
        self._attach(row, q, "new", 1.0, "created from this observation", report, count=False)

    def _attach(self, row, q, method, score, explain, report, count=True):
        row["question_id"] = q["id"]
        row["match"] = {"method": method, "score": round(score, 4), "against": q["id"], "explain": explain}
        if count:
            report.attached += 1

    def _new_question(self, text: str, obs: dict, ranked, report: Report) -> dict:
        norm = normalize(text)
        qid = "Q-" + short_hash(norm)
        q = {**QUESTION_FIELDS, "id": qid, "canonical_question": text.strip(),
             "normalized_question": norm, "possible_duplicates": []}
        for k in ("persona", "topic", "category", "buyer_stage", "icp"):
            if obs.get(k):
                q[k] = obs[k]
        cluster = None
        for other, m in ranked:
            if m.score < self.t["related"]:
                break
            verdict = self._cached_verdict(text, other["canonical_question"])
            if verdict == DISTINCT:
                continue
            if m.score >= self.t["ambiguous"] and verdict is None:
                q["possible_duplicates"].append(
                    {"question_id": other["id"], "score": m.score, "explain": m.explain()})
            cluster = cluster or other["question_cluster"]
        if q["possible_duplicates"]:
            q["possible_duplicates"] = q["possible_duplicates"][:3]
            q["status"] = "needs_adjudication"
            report.needs_adjudication.append(qid)
        q["question_cluster"] = cluster or "C-" + qid[2:]
        self.store.questions[qid] = q
        report.new_questions.append(qid)
        return q

    def retry_unmapped(self, report: Report | None = None) -> int:
        """Queries that arrived before a matching question existed get another chance."""
        fixed = 0
        for row in self.store.evidence.values():
            if row["question_id"] or row["kind"] not in ("query", "topic"):
                continue
            ranked = self.ranked(row["raw_wording"])
            need = self.t.get("topic_attach", self.t["query_attach"]) if row["kind"] == "topic" else self.t["query_attach"]
            if ranked and ranked[0][1].score >= need:
                q, m = ranked[0]
                self._attach(row, q, "similarity", m.score, m.explain(), Report())
                fixed += 1
                if report:
                    report.unmapped_queries = max(0, report.unmapped_queries - 1)
        return fixed

    # ---- adjudication ---------------------------------------------------------
    def _cached_verdict(self, a: str, b: str) -> str | None:
        hit = self.store.adjudications.get(pair_key(a, b))
        return hit["verdict"] if hit else None

    def pending_pairs(self) -> list[dict]:
        pairs = []
        for q in sorted(self.store.questions.values(), key=lambda q: q["id"]):
            if q["status"] != "needs_adjudication":
                continue
            for d in q["possible_duplicates"]:
                other = self.store.questions.get(self.store.resolve_id(d["question_id"]))
                if other and other["id"] != q["id"]:
                    pairs.append({"pair_key": pair_key(q["canonical_question"], other["canonical_question"]),
                                  "new_id": q["id"], "existing_id": other["id"],
                                  "a": other["canonical_question"], "b": q["canonical_question"],
                                  "score": d["score"]})
        return pairs

    def apply_verdict(self, pair: dict, verdict: str, reasoning: str, model: str, decided_at: str) -> None:
        if verdict not in (SAME, RELATED, DISTINCT):
            raise ValueError(f"unknown verdict {verdict!r}")
        self.store.adjudications[pair["pair_key"]] = {
            "pair_key": pair["pair_key"], "a": pair["a"], "b": pair["b"], "verdict": verdict,
            "reasoning": reasoning, "model": model, "decided_at": decided_at, "score": pair["score"]}
        new = self.store.questions[pair["new_id"]]
        keep = self.store.questions[self.store.resolve_id(pair["existing_id"])]
        new["possible_duplicates"] = [d for d in new["possible_duplicates"]
                                      if self.store.resolve_id(d["question_id"]) != keep["id"]]
        if verdict == SAME:
            new.update(status="merged", merged_into=keep["id"], possible_duplicates=[])
            for e in self.store.evidence.values():
                if e["question_id"] == new["id"]:
                    e["question_id"] = keep["id"]
                    e["match"] = {**(e["match"] or {}), "method": "adjudicated", "against": keep["id"],
                                  "explain": f"SAME_QUESTION: {reasoning}"}
            return
        if verdict == RELATED:
            new["question_cluster"] = keep["question_cluster"]
        elif verdict == DISTINCT and new["question_cluster"] == keep["question_cluster"]:
            new["question_cluster"] = "C-" + new["id"][2:]
        if not new["possible_duplicates"]:
            new["status"] = "active"
