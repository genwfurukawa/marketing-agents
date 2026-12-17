"""Phase 2 tests: inventory parsing, positioning themes, coverage, actions, judge cache.
No network, no Claude: judge() always gets a fake call here.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import yaml

from buyer_question_engine import adjudicate, inventory
from buyer_question_engine.coverage import Coverage
from buyer_question_engine.positioning import Themes
from buyer_question_engine.resolve import Resolver
from buyer_question_engine.store import Store

ROOT = Path(__file__).resolve().parents[1]
DEDUP = yaml.safe_load((ROOT / "config/dedup.yaml").read_text())

PAGE_HTML = """<!doctype html><html><head><title>What Is a Forward Deployed Marketer? · SuperMarketers</title>
<meta name="description" content="An embedded operator who ships campaigns and builds AI workflows.">
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[
 {"@type":"BlogPosting","datePublished":"2026-10-01","dateModified":"2026-10-02"},
 {"@type":"FAQPage","mainEntity":[{"@type":"Question","name":"Do I need a forward deployed marketer?"}]}]}</script>
</head><body><nav><a>Services</a><h2>Nav heading</h2></nav>
<h1>What is a forward deployed marketer?</h1><p>A forward deployed marketer embeds in your team.</p>
<h2>When to hire one</h2><p>Hire one when campaigns stall.</p><footer>Footer text</footer></body></html>"""


def page(url, title, h1="", headings=(), faq=(), ptype="post", h="h"):
    return {"url": url, "page_type": ptype, "title": title, "h1": h1, "headings": list(headings),
            "faq": list(faq), "description": "", "content_hash": h}


class TestInventory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        site = Path(self.tmp.name)
        (site / "forward-deployed-marketer.html").write_text(PAGE_HTML)
        (site / "privacy.html").write_text("<title>Privacy</title><h1>Privacy</h1>")
        (site / "sitemap.xml").write_text("<urlset><url><loc>https://www.supermarketers.ai/forward-deployed-marketer</loc></url></urlset>")
        self.old = inventory.SITE
        inventory.SITE = site

    def tearDown(self):
        inventory.SITE = self.old
        self.tmp.cleanup()

    def test_parse_page(self):
        rows, bodies = inventory.build()
        row = next(r for r in rows if r["url"].endswith("forward-deployed-marketer"))
        self.assertEqual(row["title"], "What Is a Forward Deployed Marketer?")
        self.assertEqual(row["h1"], "What is a forward deployed marketer?")
        self.assertEqual(row["headings"], ["When to hire one"])  # nav heading skipped
        self.assertEqual(row["faq"], ["Do I need a forward deployed marketer?"])
        self.assertEqual((row["date_published"], row["page_type"], row["in_sitemap"]), ("2026-10-01", "post", True))
        self.assertNotIn("Footer text", bodies[row["url"]])
        self.assertEqual(next(r for r in rows if r["url"].endswith("privacy"))["page_type"], "utility")

    def test_diff(self):
        old = [{"url": "a", "content_hash": "1"}, {"url": "b", "content_hash": "1"}]
        new = [{"url": "b", "content_hash": "2"}, {"url": "c", "content_hash": "1"}]
        self.assertEqual(inventory.diff(old, new), {"added": ["c"], "removed": ["a"], "changed": ["b"]})


class TestThemes(unittest.TestCase):
    def setUp(self):
        self.t = Themes()

    def test_positioning_is_partner_first_not_aeo(self):
        core = self.t.classify("Who are the best forward deployed marketers for a B2B SaaS team?")
        aeo = self.t.classify("What is answer engine optimization?")
        self.assertEqual(core["id"], "embedded_partner")
        self.assertEqual(aeo["id"], "ai_search")
        self.assertGreater(core["weight"], aeo["weight"])

    def test_dominant_theme_wins(self):
        self.assertEqual(self.t.classify("What Is AEO? The B2B SaaS Founder's Guide to answer engine citations")["id"], "ai_search")

    def test_competitor_names_are_core(self):
        self.assertEqual(self.t.classify("NoGood vs GrowthX")["id"], "embedded_partner")


class TestCoverage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.r = Resolver(Store(self.tmp.name), DEDUP)
        self.r.ingest([
            {"kind": "question", "raw_wording": "What is a forward deployed marketer?", "source": "t"},
            {"kind": "question", "raw_wording": "Which agencies build AI workflows for marketing teams?", "source": "t"},
            {"kind": "question", "raw_wording": "What is schema markup for SEO keywords?", "source": "t"},
        ])
        self.pages = [
            page("https://x/fdm", "What Is a Forward Deployed Marketer?", "What is a forward deployed marketer?",
                 ["When to hire one"], h="p1"),
            page("https://x/blog", "Writing", ptype="hub"),
            page("https://x/seo", "Schema markup and SEO keywords explained", "Schema markup and SEO keywords", h="p2"),
        ]
        self.bodies = {"https://x/fdm": "A forward deployed marketer embeds in your team and ships campaigns.",
                       "https://x/seo": "Schema markup helps SEO keywords and search rankings."}
        self.cov = Coverage(self.r, Themes(), self.pages, self.bodies)

    def tearDown(self):
        self.tmp.cleanup()

    def q(self, text):
        return next(q for q in self.r.store.questions.values() if q["canonical_question"].startswith(text))

    def test_hubs_never_cover(self):
        self.assertNotIn("https://x/blog", self.cov.by_url)

    def test_levels_and_actions(self):
        self.cov.run()
        fdm, agencies, seo = self.q("What is a forward"), self.q("Which agencies"), self.q("What is schema")
        self.assertEqual((fdm["coverage"]["level"], fdm["coverage"]["best_url"]), ("STRONG_COVERAGE", "https://x/fdm"))
        self.assertEqual(fdm["recommended_action"], "MONITOR")
        self.assertEqual(agencies["coverage"]["level"], "NO_COVERAGE")
        self.assertEqual((agencies["recommended_action"], agencies["topic"]), ("CREATE", "embedded_partner"))
        self.assertEqual(agencies["recommended_asset_type"], "shortlist / buyer's guide")
        self.assertEqual(seo["product_relevance"], 0.2)
        self.assertEqual(seo["recommended_action"], "MONITOR")  # covered, but off-positioning

    def test_off_positioning_uncovered_is_ignored(self):
        self.pages = [p for p in self.pages if p["url"] != "https://x/seo"]
        Coverage(self.r, Themes(), self.pages, self.bodies).run()
        self.assertEqual(self.q("What is schema")["recommended_action"], "IGNORE")

    def judge_fake(self, level="PARTIAL_COVERAGE"):
        def call(prompt):
            self.calls += 1
            ids = [q["id"] for q in self.cov.pending_judgments()]
            return {"judgments": [{"question_id": i, "level": level, "best_url": "https://x/fdm",
                                   "covering_urls": ["https://x/fdm", "https://not-a-candidate"],
                                   "reason": "test"} for i in ids]}
        self.calls = 0
        return call

    def test_judge_sets_final_level_and_is_cached(self):
        self.cov.run()
        res = self.cov.judge(call=self.judge_fake())
        self.assertEqual((res["decided"], res["missing"]), (3, 0))
        fdm = self.q("What is a forward")
        self.assertEqual((fdm["coverage"]["method"], fdm["coverage"]["level"]), ("claude", "PARTIAL_COVERAGE"))
        self.assertEqual(fdm["coverage"]["covering_urls"], ["https://x/fdm"])  # non-candidate URL dropped
        self.cov.run()  # a rerun keeps the verdict while page hashes are unchanged
        self.assertEqual(self.q("What is a forward")["coverage"]["method"], "claude")
        self.assertEqual(self.cov.pending_judgments(), [])

    def test_changed_page_invalidates_verdict(self):
        self.cov.run()
        self.cov.judge(call=self.judge_fake())
        self.pages[0] = dict(self.pages[0], content_hash="p1-edited")
        cov2 = Coverage(self.r, Themes(), self.pages, self.bodies)
        cov2.run()
        self.assertEqual(self.q("What is a forward")["coverage"]["method"], "lexical")

    def test_edit_to_unrelied_page_keeps_verdict(self):
        self.cov.run()
        self.cov.judge(call=self.judge_fake())  # every verdict rests on https://x/fdm only
        self.pages[2] = dict(self.pages[2], content_hash="p2-edited")
        Coverage(self.r, Themes(), self.pages, self.bodies).run()
        self.assertEqual(self.q("What is a forward")["coverage"]["method"], "claude")

    def test_judge_failure_keeps_lexical(self):
        self.cov.run()

        def boom(prompt):
            raise adjudicate.AdjudicationError("subscription auth failed")
        with self.assertRaises(adjudicate.AdjudicationError):
            self.cov.judge(call=boom)
        self.assertTrue(all(q["coverage"]["method"] == "lexical" for q in self.cov.live()))


if __name__ == "__main__":
    unittest.main()


class TestClientBrand(unittest.TestCase):
    def test_client_brand_searches_are_off_target(self):
        t = Themes().classify("are there case studies showing how companies have scaled globally using clientone?")
        self.assertEqual((t["id"], t["weight"]), ("client_brand", 0.1))
