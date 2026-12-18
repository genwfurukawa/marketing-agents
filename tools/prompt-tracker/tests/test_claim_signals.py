import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from claim_signals import context_for, extract
from test_head_to_head import openai_response


class ClaimSignalsTest(unittest.TestCase):
    def test_distinct_claims_in_one_sentence_with_independent_sources(self):
        for subject, praise, criticism in [
            ("Atlas", "ships overnight", "charges for returns"),
            ("Harbor Dental", "offers Saturday visits", "has no emergency line"),
        ]:
            ctx = context_for(
                {"name": subject},
                {"text": f"{subject} {praise} but {criticism}."},
                ["https://example.org/pricing", "https://[invalid"],
            )
            rows = [
                dict(passage=1, quote=praise, polarity="positive", source=None),
                dict(passage=1, quote=criticism, polarity="negative", source=1),
            ]

            def score(selection):
                return extract(
                    ctx,
                    "fixture",
                    lambda *_: openai_response({"claims": selection}),
                    "fixture",
                )

            self.assertEqual(
                score(rows),
                [
                    dict(quote=praise, polarity="positive", source=None),
                    dict(
                        quote=criticism,
                        polarity="negative",
                        source="https://example.org/pricing",
                    ),
                ],
            )
            for invalid in [
                dict(quote="invented"),
                dict(source=2),
                dict(polarity="unknown"),
                dict(passage=0),
            ]:
                with self.assertRaises(ValueError):
                    score([{**rows[0], **invalid}])
            self.assertEqual(score([]), [])
