"""Phase 5 tests: competitor watcher against a fake site. No network."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import yaml

from buyer_question_engine import competitors as cw
from buyer_question_engine.resolve import Resolver
from buyer_question_engine.store import Store

ROOT = Path(__file__).resolve().parents[1]
DEDUP = yaml.safe_load((ROOT / "config/dedup.yaml").read_text())
COMP = {"name": "Acme Growth", "domain": "acme.test", "sitemap": "/sitemap.xml", "tier": "watch"}


def page(title, h1="Hello", h2=("One", "Two"), words=200):
    body = " ".join(["word"] * words)
    return (f"<html><head><title>{title}</title><meta name='description' content='desc'></head><body>"
            f"<h1>{h1}</h1>" + "".join(f"<h2>{h}</h2>" for h in h2) + f"<p>{body}</p></body></html>")


class FakeSite:
    def __init__(self):
        self.urls = {"https://acme.test/": "2026-10-01", "https://acme.test/blog/ai-marketing-workflows": "2026-10-01"}
        self.pages = {"https://acme.test/": page("Acme: the AI growth agency"),
                      "https://acme.test/blog/ai-marketing-workflows": page("AI workflows")}
        self.down = False

    def __call__(self, url):
        if url.endswith("sitemap.xml"):
            if self.down:
                raise cw.FetchError("HTTPError 503")
            return "<urlset>" + "".join(f"<url><loc>{u}</loc><lastmod>{m}</lastmod></url>"
                                        for u, m in self.urls.items()) + "</urlset>"
        if url in self.pages:
            return self.pages[url]
        raise cw.FetchError("404")


class TestWatcher(unittest.TestCase):
    def setUp(self):
        self.site = FakeSite()

    def run_once(self, state, today):
        return cw.watch_one(COMP, state, self.site, today)

    def test_baseline_is_silent(self):
        st, ev, status = self.run_once(None, "2026-10-08")
        self.assertEqual(ev, [])
        self.assertIn("baseline recorded", status)
        self.assertEqual(len(st["urls"]), 2)

    def test_new_comparison_page_is_material(self):
        st, _, _ = self.run_once(None, "2026-10-08")
        url = "https://acme.test/acme-vs-supermarketers"
        self.site.urls[url] = "2026-10-09"
        self.site.pages[url] = page("Acme vs SuperMarketers")
        st, ev, _ = self.run_once(st, "2026-10-09")
        new = [e for e in ev if e["kind"] == "new_page"]
        self.assertEqual((new[0]["page_type"], new[0]["material"]), ("comparison", True))
        self.assertEqual(new[0]["title"], "Acme vs SuperMarketers")

    def test_homepage_repositioning_caught_minor_churn_ignored(self):
        st, _, _ = self.run_once(None, "2026-10-08")
        self.site.pages["https://acme.test/"] = page("Acme: the AI growth agency", words=205)  # +2.5%: minor
        st, ev, _ = self.run_once(st, "2026-10-09")
        self.assertEqual(ev, [])
        self.site.pages["https://acme.test/"] = page("Acme: your embedded AI marketing partner")
        st, ev, _ = self.run_once(st, "2026-10-10")
        self.assertEqual(ev[0]["kind"], "positioning_change")
        self.assertIn("title", ev[0]["detail"])

    def test_sitemap_outage_is_failure_not_removal(self):
        st, _, _ = self.run_once(None, "2026-10-08")
        self.site.down = True
        st2, ev, status = self.run_once(st, "2026-10-09")
        self.assertTrue(status.startswith("FAILED to collect"))
        self.assertEqual(ev, [])
        self.assertEqual(len(st2["urls"]), 2)

    def test_removed_page(self):
        st, _, _ = self.run_once(None, "2026-10-08")
        del self.site.urls["https://acme.test/blog/ai-marketing-workflows"]
        _, ev, _ = self.run_once(st, "2026-10-09")
        self.assertEqual([e["kind"] for e in ev], ["removed_page"])

    def test_page_types(self):
        self.assertEqual(cw.page_type("https://x.io/graphed-alternatives"), "alternatives")
        self.assertEqual(cw.page_type("https://x.io/free-ai-visibility-grader"), "tool")
        self.assertEqual(cw.page_type("https://x.io/pricing"), "pricing")
        self.assertEqual(cw.page_type("https://x.io/"), "home")


class TestMapping(unittest.TestCase):
    def test_slugs_map_to_questions_and_save_dedupes_events(self):
        with tempfile.TemporaryDirectory() as d:
            r = Resolver(Store(d), DEDUP)
            r.ingest([{"kind": "question", "raw_wording": "How do we build AI marketing workflows?", "source": "t"}])
            site = FakeSite()
            res = cw.run(r, Path(d), fetch=site, today="2026-10-08", comps=[COMP])
            q = next(iter(r.store.questions.values()))
            self.assertEqual(q["competitor_pages"][0]["competitor"], "Acme Growth")
            cw.save(Path(d), {}, res["events"] + [{"id": "X-1", "date": "2026-10-08", "material": False}] * 2)
            self.assertEqual(len(cw.load_events(Path(d))), 1)


if __name__ == "__main__":
    unittest.main()
