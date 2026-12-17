"""YouTube outlier-agent import: read-only, topics attach but never create questions. No network."""
from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

import yaml

from buyer_question_engine import youtube
from buyer_question_engine.resolve import Resolver
from buyer_question_engine.scoring import Scorer
from buyer_question_engine.store import Store

ROOT = Path(__file__).resolve().parents[1]
DEDUP = yaml.safe_load((ROOT / "config/dedup.yaml").read_text())


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


class TestYouTube(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.repo = root / "agent"
        (self.repo / "config").mkdir(parents=True)
        (self.repo / "config/watchlist.yaml").write_text(
            "big:\n  - {id: UCgrace, lens: icp}\nsmall:\n  - {id: UCbuilder, lens: craft}\n")
        (self.repo / "reports/scout").mkdir(parents=True)
        (self.repo / "reports/scout/2026-W41.json").write_text(json.dumps({"run": "2026-W41", "outliers": [
            {"video_id": "a", "title": "How to build an AI marketing team with Claude agents", "url": "https://youtu.be/a",
             "channel_name": "Grace Leung", "channel_id": "UCgrace", "views": 90000, "multiplier": 12.0, "published_at": "2026-10-01T00:00:00Z"},
            {"video_id": "b", "title": "How I make money with AI side hustles", "url": "https://youtu.be/b",
             "channel_name": "Someone", "channel_id": "UCbuilder", "views": 5000, "multiplier": 1.5, "published_at": "2026-10-01T00:00:00Z"}]}))
        write_csv(self.repo / "data/outliers.csv", [{"video_id": "a", "url": "https://youtu.be/a", "title": "dup",
                                                     "channel_name": "x", "views_latest": "1", "channel_multiplier": "1",
                                                     "subs_multiplier": "", "published_at": "2026-10-01", "discovered_at": ""}])
        write_csv(self.repo / "data/keyword_universe.csv", [
            {"keyword": "ai marketing team claude agents", "pillar": "ai-marketing", "demand_tier": "High",
             "youtube_autocomplete": "y", "trend_direction": "rising"}])
        write_csv(self.repo / "data/backlog.csv", [{"slug": "ai-team", "working_title": "Build an AI marketing team with Claude agents",
                                                    "status": "proposed"}])
        self.cfg = {"repo": self.repo, "attach": 0.55, "min_multiplier": 3.0, "backlog_match": 0.6,
                    "demand_tier_value": {"High": 1.0, "Medium": 0.6, "Low": 0.3}}
        self.r = Resolver(Store(root / "store"), DEDUP)
        self.r.ingest([{"kind": "question", "raw_wording": "How do we build an AI marketing team with Claude agents?",
                        "source": "t", "evidence_class": "observed"}])

    def tearDown(self):
        self.tmp.cleanup()

    def test_craft_lens_outliers_are_not_buyer_evidence(self):
        import json as _j
        rep = self.repo / "reports/scout/2026-W41.json"
        data = _j.loads(rep.read_text())
        data["outliers"].append({"video_id": "c", "title": "How to build an AI marketing team with Claude agents fast",
                                 "url": "https://youtu.be/c", "channel_name": "Builder", "channel_id": "UCbuilder",
                                 "views": 50000, "multiplier": 20.0, "published_at": "2026-10-02T00:00:00Z"})
        rep.write_text(_j.dumps(data))
        youtube.run(self.r, self.cfg)
        urls = {e["source_url"] for e in self.r.store.evidence.values() if e["source"] == youtube.SOURCE_OUTLIER}
        self.assertEqual(urls, {"https://youtu.be/a"})

    def test_outliers_filter_and_latest_report_wins(self):
        outs = youtube.read_outliers(self.repo, 3.0)
        self.assertEqual([o["video_id"] for o in outs], ["a"])
        self.assertEqual(outs[0]["multiplier"], 12.0)  # scout report, not the stale CSV row

    def test_topics_attach_never_create(self):
        before = len(self.r.store.questions)
        res = youtube.run(self.r, self.cfg)
        self.assertEqual(len(self.r.store.questions), before)
        self.assertEqual(res["attached"], 2)
        q = next(iter(self.r.store.questions.values()))
        self.assertEqual(q["youtube_demand"]["best_tier"], 1.0)
        self.assertEqual(q["youtube_demand"]["top_outlier"]["channel"], "Grace Leung")
        self.assertEqual(q["planned_video"]["slug"], "ai-team")

    def test_idempotent_and_scored(self):
        youtube.run(self.r, self.cfg)
        n = len(self.r.store.evidence)
        self.assertEqual(youtube.run(self.r, self.cfg)["new_evidence"], 0)
        self.assertEqual(len(self.r.store.evidence), n)
        q = next(iter(self.r.store.questions.values()))
        q.update(product_relevance=1.0, topic="ai_forward_team", recommended_action="CREATE",
                 coverage={"level": "NO_COVERAGE"})
        res = Scorer(self.r).score(q)
        self.assertEqual(res["signals"]["youtube_demand"], 1.0)
        self.assertIn("12x YouTube outlier from Grace Leung", res["explanation"])
        self.assertIn("already in the video backlog", res["explanation"])

    def test_missing_repo_is_loud(self):
        with self.assertRaises(youtube.YouTubeSourceError):
            youtube.run(self.r, {**self.cfg, "repo": Path(self.tmp.name) / "nope"})


if __name__ == "__main__":
    unittest.main()
