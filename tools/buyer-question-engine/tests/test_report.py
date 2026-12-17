"""Phase 7 tests: report structure, grouping, failure reporting. No network, no Claude."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from buyer_question_engine import cli, competitors, gsc, report, youtube
from buyer_question_engine.resolve import Resolver
from buyer_question_engine.store import Store

ROOT = Path(__file__).resolve().parents[1]
DEDUP = yaml.safe_load((ROOT / "config/dedup.yaml").read_text())


def q(qid, text, score, action="CREATE", asset="guide / playbook post", cluster=None, **kw):
    return {"id": qid, "canonical_question": text, "priority_score": score, "recommended_action": action,
            "recommended_asset_type": asset, "question_cluster": cluster or "C-" + qid, "status": "active", **kw}


class TestHelpers(unittest.TestCase):
    def test_clip_word_boundary(self):
        self.assertEqual(report.clip("one two three four", 9), "one two…")
        self.assertEqual(report.clip("short", 20), "short")

    def test_short_strips_www(self):
        self.assertEqual(report.short("https://www.supermarketers.ai/aeo/x"), "/aeo/x")
        self.assertEqual(report.short("https://supermarketers.ai/"), "/")

    def test_comparisons_are_one_action(self):
        acts = [q("1", "GrowthX vs SuperMarketers?", 90, asset="comparison page"),
                q("2", "How do we plan AI rollout?", 80),
                q("3", "NoGood vs SuperMarketers?", 70, asset="comparison page"),
                q("4", "a", 60), q("5", "b", 50), q("6", "c", 40), q("7", "d", 30)]
        out = report.primary_actions(acts)
        self.assertEqual(len(out), 5)
        self.assertEqual(len(out[0]["comparison_group"]), 2)
        self.assertEqual(sum(1 for x in out if "comparison_group" in x), 1)

    def test_one_per_cluster(self):
        qs = [q("1", "a", 90, cluster="C1"), q("2", "b", 80, cluster="C1"), q("3", "c", 70, cluster="C2")]
        self.assertEqual([x["id"] for x in report.one_per_cluster(qs, 5)], ["1", "3"])


class TestRoutine(unittest.TestCase):
    """The full daily routine with Search Console failing: report still written, failure named."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.out = self.dir / "out"
        r = Resolver(Store(self.dir), DEDUP)
        r.ingest([{"kind": "question", "raw_wording": "Who are the best forward deployed marketing partners?",
                   "source": "t", "evidence_class": "observed", "observed_date": "2026-10-08"}])
        r.store.save()

    def tearDown(self):
        self.tmp.cleanup()

    def test_failed_collection_is_reported_not_silent(self):
        def boom(*a, **k):
            raise gsc.GSCError("Search Console auth failed: invalid_grant")
        no_comp = lambda *a, **k: {"status": {"Graphed": "ok: 1 URLs, baseline recorded"}, "events": []}
        with mock.patch.object(gsc, "collect", boom), mock.patch.object(report, "OUT", self.out), \
                mock.patch.object(competitors, "run", no_comp), \
                mock.patch.object(youtube, "run", lambda *a, **k: {"outliers": 0, "keywords": 0, "new_evidence": 0,
                                                                  "attached": 0, "planned": 0}):
            rc = cli.main(["--data-dir", str(self.dir), "weekly", "--no-judge"])
        self.assertEqual(rc, 1)
        daily = (self.out / "daily-opportunities.md").read_text()
        self.assertIn("FAILED to collect", daily)
        self.assertIn("## Highest Priority", daily)
        self.assertIn("forward deployed", daily)
        for name in ("weekly-buyer-questions.md", "weekly-organic-brief.md"):
            self.assertTrue((self.out / name).exists(), name)
        self.assertTrue(any((self.dir / "runs").glob("*.json")))

    def test_sections_present(self):
        with mock.patch.object(report, "OUT", self.out), \
                mock.patch.object(youtube, "run", lambda *a, **k: {"outliers": 0, "keywords": 0, "new_evidence": 0,
                                                                  "attached": 0, "planned": 0}):
            cli.main(["--data-dir", str(self.dir), "weekly", "--offline", "--no-judge"])
        daily = (self.out / "daily-opportunities.md").read_text()
        for h in ("## Highest Priority", "## Changes Since Yesterday", "## Existing Content To Improve",
                  "## New Questions Discovered", "## No Action Needed"):
            self.assertIn(h, daily)
        brief = (self.out / "weekly-organic-brief.md").read_text()
        for h in ("## What changed?", "## What did buyers start asking?", "## What gained or lost AI visibility?",
                  "## Primary actions (max 5)", "## What should we ignore?", "## What experiments should we run?"):
            self.assertIn(h, brief)


if __name__ == "__main__":
    unittest.main()
