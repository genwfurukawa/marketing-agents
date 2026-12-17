"""Phase 6 tests: explainable scores, positioning gate, evidence caps, firsthand multiplier."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import yaml

from buyer_question_engine.resolve import Resolver
from buyer_question_engine.scoring import Scorer
from buyer_question_engine.store import Store

ROOT = Path(__file__).resolve().parents[1]
DEDUP = yaml.safe_load((ROOT / "config/dedup.yaml").read_text())


def obs(text, cls="observed", source="t", engagement=None):
    return {"kind": "question", "raw_wording": text, "source": source, "evidence_class": cls,
            "engagement": engagement}


class TestScoring(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.r = Resolver(Store(self.tmp.name), DEDUP)

    def tearDown(self):
        self.tmp.cleanup()

    def setq(self, text, topic, relevance, level="NO_COVERAGE", action="CREATE", **kw):
        q = next(q for q in self.r.store.questions.values() if q["canonical_question"] == text)
        q.update(topic=topic, product_relevance=relevance, recommended_action=action,
                 coverage={"level": level, "best_url": None}, **kw)
        return q

    def test_explained_and_measured_only(self):
        self.r.ingest([obs("GrowthX vs SuperMarketers for a 10-person B2B marketing team?")])
        q = self.setq("GrowthX vs SuperMarketers for a 10-person B2B marketing team?", "embedded_partner", 1.0)
        res = Scorer(self.r).score(q)
        self.assertTrue(res["explanation"].startswith(f"Score {res['priority_score']} because:"))
        self.assertIn("names a competitor (growthx)", res["explanation"])
        self.assertIn("Not yet measured: search demand", res["explanation"])
        self.assertIsNone(res["signals"]["ai_visibility_gap"])

    def test_positioning_gates_volume(self):
        big = {"impressions": 300, "clicks": 0, "position": 4, "prev_impressions": 100}
        self.r.ingest([obs("best ai visibility tools for b2b saas startups", engagement=big),
                       obs("who are the best forward deployed marketing partners for b2b saas?")])
        tools = self.setq("best ai visibility tools for b2b saas startups", "tool_shopping", 0.35,
                          search_demand={"impressions": 300, "clicks": 0, "searches": 1, "best_position": 4})
        core = self.setq("who are the best forward deployed marketing partners for b2b saas?", "embedded_partner", 1.0)
        s = Scorer(self.r)
        self.assertGreater(s.score(core)["priority_score"], s.score(tools)["priority_score"])

    def test_hypothesis_is_capped(self):
        self.r.ingest([obs("Compare GrowthX and NoGood vs SuperMarketers: who should a B2B team hire?", cls="hypothesis")])
        q = self.setq("Compare GrowthX and NoGood vs SuperMarketers: who should a B2B team hire?", "embedded_partner", 1.0)
        res = Scorer(self.r).score(q)
        self.assertLessEqual(res["priority_score"], 70)
        self.assertIn("capped at 70", res["explanation"])

    def test_firsthand_multiplier(self):
        self.r.ingest([obs("how do we keep ownership of the AI workflows a partner builds for our team?"),
                       obs("how do we plan a quarterly offsite for the marketing team?")])
        a = self.setq("how do we keep ownership of the AI workflows a partner builds for our team?", "embedded_partner", 1.0)
        b = self.setq("how do we plan a quarterly offsite for the marketing team?", "embedded_partner", 1.0)
        s = Scorer(self.r)
        ra, rb = s.score(a), s.score(b)
        self.assertIn("/open-source-ai-marketing-agents", ra["firsthand"])
        self.assertEqual(rb["firsthand"], [])
        self.assertGreater(ra["priority_score"], rb["priority_score"])

    def test_covered_questions_rank_below_gaps(self):
        self.r.ingest([obs("who helps b2b marketing teams become ai-native?"),
                       obs("which partners help b2b marketing teams become ai-native fast?")])
        gap = self.setq("who helps b2b marketing teams become ai-native?", "embedded_partner", 1.0)
        done = self.setq("which partners help b2b marketing teams become ai-native fast?", "embedded_partner", 1.0,
                         level="STRONG_COVERAGE", action="MONITOR")
        s = Scorer(self.r)
        self.assertGreater(s.score(gap)["priority_score"], s.score(done)["priority_score"])
        self.assertEqual(s.score(done)["worklist"]["effort"], 0)

    def test_run_fills_prd_fields(self):
        self.r.ingest([obs("What does an embedded marketing partner cost per month?")])
        self.setq("What does an embedded marketing partner cost per month?", "embedded_partner", 1.0)
        Scorer(self.r).run()
        q = next(iter(self.r.store.questions.values()))
        for k in ("priority_score", "score_explanation", "commercial_intent", "evidence_strength", "existing_authority"):
            self.assertIsNotNone(q[k], k)
        self.assertEqual(q["commercial_intent"], 1.0)


if __name__ == "__main__":
    unittest.main()
