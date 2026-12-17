"""Phase 3 tests: Search Console windows, aggregation, ingest, findings. No network."""
from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

import yaml

from buyer_question_engine import gsc
from buyer_question_engine.resolve import Resolver
from buyer_question_engine.store import Store

ROOT = Path(__file__).resolve().parents[1]
DEDUP = yaml.safe_load((ROOT / "config/dedup.yaml").read_text())
CFG = gsc.load_cfg()
A, B = "https://www.supermarketers.ai/a", "https://www.supermarketers.ai/b"


def row(q, page, imp, clicks=0, pos=5.0):
    return {"query": q, "page": page, "impressions": imp, "clicks": clicks,
            "ctr": round(clicks / imp, 4) if imp else 0, "position": pos}


SNAP = {
    "site": "sc-domain:supermarketers.ai",
    "windows": {"current": ["2026-09-08", "2026-10-05"], "previous": ["2026-08-11", "2026-09-07"]},
    "current": [
        row("which ai visibility tools work best for b2b saas startups on a budget", A, 60, pos=4),
        row("ai visibility tools", A, 40, pos=12),              # striking distance, keyword
        row("ai visibility tools", B, 20, pos=14),              # second page: cannibalization
        row("supermarketers", "https://www.supermarketers.ai/", 8, clicks=2, pos=1),
        row("embedded marketing partner", A, 25, pos=6),        # growing
    ],
    "previous": [
        row("embedded marketing partner", A, 10, pos=9),
        row("old query that vanished", A, 30, pos=7),           # declining
    ],
}


class FakeSvc:
    def __init__(self, fail=False):
        self.fail = fail

    def searchanalytics(self):
        return self

    def query(self, siteUrl, body):
        self.body = body
        return self

    def execute(self):
        if self.fail:
            raise RuntimeError("invalid_grant: Token has been expired or revoked")
        return {"rows": [{"keys": ["q", A], "clicks": 1, "impressions": 10, "ctr": 0.1, "position": 3.0}]}


class TestCollect(unittest.TestCase):
    def test_windows_respect_lag_and_length(self):
        w = gsc.windows(CFG, today=date(2026, 10, 8))
        self.assertEqual(w["current"], ["2026-09-08", "2026-10-05"])
        self.assertEqual(w["previous"], ["2026-08-11", "2026-09-07"])

    def test_collect_writes_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            snap = gsc.collect(Path(d), CFG, svc=FakeSvc(), today=date(2026, 10, 8))
            self.assertEqual(len(snap["current"]), 1)
            self.assertTrue((Path(d) / "gsc/2026-10-05.json").exists())
            self.assertEqual(gsc.latest(Path(d))["windows"]["current"][1], "2026-10-05")

    def test_failed_collect_is_loud_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(gsc.GSCError):
                gsc.collect(Path(d), CFG, svc=FakeSvc(fail=True), today=date(2026, 10, 8))
            self.assertIsNone(gsc.latest(Path(d)))


class TestAggregateAndAnalyze(unittest.TestCase):
    def test_by_query_weights_position(self):
        agg = gsc.by_query(SNAP["current"])["ai visibility tools"]
        self.assertEqual((agg["impressions"], agg["position"]), (60, round((40 * 12 + 20 * 14) / 60, 2)))

    def test_question_vs_keyword(self):
        self.assertTrue(gsc.is_question("which ai visibility tools work best for b2b saas", CFG))
        self.assertFalse(gsc.is_question("ai visibility tools", CFG))

    def test_findings(self):
        types = {"https://supermarketers.ai/a": "post", "https://supermarketers.ai/b": "guide",
                 "https://supermarketers.ai/": "home"}
        f = gsc.analyze(SNAP, CFG, types)
        names = lambda k: [r["query"] for r in f[k]]
        self.assertIn("ai visibility tools", names("striking_distance"))
        self.assertIn("embedded marketing partner", names("growing"))
        self.assertIn("old query that vanished", names("declining"))
        self.assertIn("supermarketers", names("branded"))
        self.assertIn("supermarketers", names("no_intentional_target"))
        self.assertEqual(names("cannibalization"), ["ai visibility tools"])
        self.assertEqual(f["totals"]["impressions"], 153)


class TestIngest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.r = Resolver(Store(self.tmp.name), DEDUP)

    def tearDown(self):
        self.tmp.cleanup()

    def test_observed_questions_and_no_frequency_inflation(self):
        gsc.ingest(self.r, SNAP, CFG)
        ev = [e for e in self.r.store.evidence.values() if e["source"] == gsc.SOURCE]
        self.assertEqual(len(ev), 4)
        long_q = next(e for e in ev if e["raw_wording"].startswith("which ai visibility"))
        self.assertEqual((long_q["kind"], long_q["evidence_class"]), ("question", "observed"))
        self.assertIsNotNone(long_q["question_id"])
        res = gsc.ingest(self.r, SNAP, CFG)  # a second daily run
        self.assertEqual((res["new_searches"], res["refreshed"]), (0, 4))
        self.assertEqual(len([e for e in self.r.store.evidence.values() if e["source"] == gsc.SOURCE]), 4)

    def test_roll_up_and_cannibalization(self):
        gsc.ingest(self.r, SNAP, CFG)
        self.r.ingest([{"kind": "question", "raw_wording": "What are the best AI visibility tools?", "source": "t"}])
        self.r.retry_unmapped()
        gsc.roll_up(self.r)
        q = next(q for q in self.r.store.questions.values() if q["canonical_question"].startswith("What are the best AI"))
        self.assertEqual(q["search_demand"]["impressions"], 60)
        types = {"https://supermarketers.ai/a": "post", "https://supermarketers.ai/b": "guide"}
        n = gsc.apply_cannibalization(self.r, gsc.analyze(SNAP, CFG, types), types)
        self.assertEqual(n, 1)
        self.assertEqual(q["recommended_action"], "CONSOLIDATE")


if __name__ == "__main__":
    unittest.main()


class TestSynthetic(unittest.TestCase):
    def test_tracker_persona_prompts_are_not_observed(self):
        self.assertTrue(gsc.is_synthetic("i am a 25-34 year old in the consumer goods industry. my main motivations: x"))
        self.assertTrue(gsc.is_synthetic("which is better, a or b? provide a definitive answer, along with a list of pros and cons"))
        self.assertFalse(gsc.is_synthetic("which ai visibility tools work best for b2b saas startups on a budget"))
        snap = {**SNAP, "current": [row("i am a 25-34 year old in saas. my main motivations: growth. which tool is best?", A, 40)]}
        with tempfile.TemporaryDirectory() as d:
            r = Resolver(Store(d), DEDUP)
            gsc.ingest(r, snap, CFG)
            e = next(iter(r.store.evidence.values()))
            self.assertEqual(e["evidence_class"], "inferred")
            self.assertIn("tracking tool", e["limitations"])
