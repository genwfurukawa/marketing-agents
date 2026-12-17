"""Phase 1 tests. Run: /opt/homebrew/bin/python3 -m unittest discover -s demand/tests -t .
No network, no Claude: the adjudicator is always a fake here.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import yaml

from buyer_question_engine import adjudicate
from buyer_question_engine.normalize import Normalizer, clean_url, last_question_sentence, normalize
from buyer_question_engine.resolve import DISTINCT, RELATED, SAME, Resolver
from buyer_question_engine.similarity import Similarity
from buyer_question_engine.store import Store

CFG = yaml.safe_load((Path(__file__).resolve().parents[1] / "config/dedup.yaml").read_text())

RANK = "How do I rank in ChatGPT?"
RANK_SAAS = "How can my SaaS rank on ChatGPT?"
RECOMMEND = "How do I get ChatGPT to recommend my company?"


def obs(text, kind="question", source="test", url=None, date="2026-10-01", **kw):
    return {"kind": kind, "raw_wording": text, "source": source, "source_type": "manual",
            "source_url": url, "observed_date": date, "evidence_class": "observed", **kw}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.r = Resolver(Store(self.dir), CFG)

    def tearDown(self):
        self.tmp.cleanup()

    def reload(self):
        self.r = Resolver(Store(self.dir), CFG)


class TestNormalize(unittest.TestCase):
    def test_case_punctuation_whitespace(self):
        self.assertEqual(normalize("  How do I RANK in ChatGPT??  "), "how do i rank in chatgpt")
        self.assertEqual(normalize("What’s  a good\tcitation rate?"), "whats a good citation rate")

    def test_urls_removed_from_text(self):
        self.assertEqual(normalize("see https://x.com/a?utm_source=y for more"), "see for more")

    def test_clean_url_strips_tracking(self):
        self.assertEqual(clean_url("https://Example.com/post/?utm_source=x&id=3#top"),
                         "https://example.com/post?id=3")

    def test_plural_and_synonym_tokens(self):
        n = Normalizer(CFG)
        self.assertEqual(n.tokens("best AEO tools"), n.tokens("best AEO tool"))
        self.assertEqual(n.tokens("my SaaS"), n.tokens("my startup"))

    def test_prompt_question_extraction(self):
        self.assertEqual(last_question_sentence("We tried things. Nothing worked. How do teams fix pipeline with AI tools today?"),
                         "How do teams fix pipeline with AI tools today?")
        long = "NoGood vs SuperMarketers for a 10-person team. Which one fits?"
        self.assertEqual(last_question_sentence(long), long)


class TestSimilarity(unittest.TestCase):
    def setUp(self):
        self.s = Similarity(CFG, Normalizer(CFG))
        self.t = CFG["thresholds"]

    def test_prd_examples_related_but_not_all_identical(self):
        self.assertGreaterEqual(self.s.compare(RANK, RANK_SAAS).score, self.t["same"])
        for a, b in ((RANK, RECOMMEND), (RANK_SAAS, RECOMMEND)):
            score = self.s.compare(a, b).score
            self.assertGreaterEqual(score, self.t["ambiguous"], (a, b))
            self.assertLess(score, self.t["same"], (a, b))

    def test_unrelated(self):
        self.assertLess(self.s.compare(RANK, "What is a forward deployed marketer?").score, self.t["related"])

    def test_explainable(self):
        self.assertIn("shared: rank, chatgpt", self.s.compare(RANK, RANK_SAAS).explain())


class TestIngest(Base):
    def test_exact_duplicate_attaches(self):
        self.r.ingest([obs(RANK, source="a"), obs("how do i rank in chatgpt", source="b")])
        self.assertEqual(len(self.r.store.questions), 1)
        self.assertEqual(len(self.r.store.evidence), 2)

    def test_near_duplicate_attaches_ambiguous_flags(self):
        rep = self.r.ingest([obs(RANK), obs(RANK_SAAS), obs(RECOMMEND)])
        self.assertEqual(len(rep.new_questions), 2)
        q = self.r.store.questions[rep.new_questions[1]]
        self.assertEqual(q["status"], "needs_adjudication")
        self.assertEqual(q["question_cluster"], self.r.store.questions[rep.new_questions[0]]["question_cluster"])

    def test_raw_wording_kept(self):
        self.r.ingest([obs(RANK), obs("  how CAN my saas rank on ChatGPT ?? ")])
        raws = sorted(e["raw_wording"] for e in self.r.store.evidence.values())
        self.assertIn("  how CAN my saas rank on ChatGPT ?? ", raws)

    def test_query_never_creates_question(self):
        self.r.ingest([obs("chatgpt seo agency pricing", kind="query")])
        self.assertEqual(len(self.r.store.questions), 0)
        self.assertIsNone(next(iter(self.r.store.evidence.values()))["question_id"])

    def test_unmapped_query_retried_when_question_arrives(self):
        self.r.ingest([obs("rank in chatgpt", kind="query")])
        self.r.ingest([obs(RANK)])
        self.assertTrue(all(e["question_id"] for e in self.r.store.evidence.values()))

    def test_idempotent_and_byte_identical(self):
        batch = [obs(RANK), obs(RANK_SAAS), obs(RECOMMEND), obs("rank chatgpt", kind="query")]
        self.r.ingest(batch); self.r.store.save()
        first = {p.name: p.read_bytes() for p in self.dir.glob("*.jsonl")}
        for _ in range(3):
            self.reload()
            rep = self.r.ingest(batch)
            self.assertEqual(rep.new_questions, [])
            self.assertEqual(rep.duplicate_evidence, len(batch))
            self.r.store.save()
        self.assertEqual(first, {p.name: p.read_bytes() for p in self.dir.glob("*.jsonl")})

    def test_frequency_and_dates_derived(self):
        self.r.ingest([obs(RANK, source="a", date="2026-09-01"), obs(RANK, source="b", date="2026-10-02")])
        self.r.store.save()
        q = next(iter(self.r.store.questions.values()))
        self.assertEqual((q["frequency"], q["date_first_seen"], q["date_last_seen"]), (2, "2026-09-01", "2026-10-02"))


class TestAdjudication(Base):
    def fake(self, verdict):
        return lambda pairs: [{"pair_key": p["pair_key"], "verdict": verdict, "reasoning": "test"} for p in pairs]

    def setup_pair(self):
        rep = self.r.ingest([obs(RANK), obs(RECOMMEND)])
        return rep.new_questions

    def test_same_merges_evidence_and_future_wording(self):
        keep, new = self.setup_pair()
        adjudicate.run(self.r, adjudicator=self.fake(SAME))
        self.assertEqual(self.r.store.questions[new]["status"], "merged")
        self.assertTrue(all(e["question_id"] == keep for e in self.r.store.evidence.values()))
        self.r.store.save(); self.reload()
        self.r.ingest([obs(RECOMMEND, source="later")])  # exact wording of the merged question
        self.assertTrue(all(e["question_id"] == keep for e in self.r.store.evidence.values()))

    def test_related_keeps_both_in_cluster(self):
        keep, new = self.setup_pair()
        adjudicate.run(self.r, adjudicator=self.fake(RELATED))
        a, b = self.r.store.questions[keep], self.r.store.questions[new]
        self.assertEqual((b["status"], b["question_cluster"]), ("active", a["question_cluster"]))

    def test_distinct_splits_cluster(self):
        keep, new = self.setup_pair()
        adjudicate.run(self.r, adjudicator=self.fake(DISTINCT))
        self.assertNotEqual(self.r.store.questions[keep]["question_cluster"],
                            self.r.store.questions[new]["question_cluster"])

    def test_verdict_cached_never_asked_twice(self):
        self.setup_pair()
        adjudicate.run(self.r, adjudicator=self.fake(DISTINCT))
        self.r.store.save(); self.reload()
        self.assertEqual(self.r.pending_pairs(), [])
        self.r.ingest([obs(RECOMMEND, source="again")])
        self.assertEqual(self.r.pending_pairs(), [])

    def test_failed_call_changes_nothing(self):
        self.setup_pair()
        self.r.store.save()
        before = {p.name: p.read_bytes() for p in self.dir.glob("*.jsonl")}

        def boom(pairs):
            raise adjudicate.AdjudicationError("subscription auth failed")
        with self.assertRaises(adjudicate.AdjudicationError):
            adjudicate.run(self.r, adjudicator=boom)
        self.assertEqual(len(self.r.pending_pairs()), 1)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.dir.glob("*.jsonl")})

    def test_parse_output_rejects_garbage_and_errors(self):
        with self.assertRaises(adjudicate.AdjudicationError):
            adjudicate.parse_output("not json", {"k"})
        with self.assertRaises(adjudicate.AdjudicationError):
            adjudicate.parse_output(json.dumps({"is_error": True, "result": "Credit balance is too low"}), {"k"})
        out = adjudicate.parse_output(json.dumps({"structured_output": {"verdicts": [
            {"pair_key": "k", "verdict": SAME, "reasoning": "r"},
            {"pair_key": "unknown", "verdict": SAME, "reasoning": "r"},
            {"pair_key": "k2", "verdict": "MAYBE", "reasoning": "r"}]}}), {"k", "k2"})
        self.assertEqual([v["pair_key"] for v in out], ["k"])




if __name__ == "__main__":
    unittest.main()
