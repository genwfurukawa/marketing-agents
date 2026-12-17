"""Level 1 dedup: deterministic text normalization.

Two forms per text:
- normalized: lowercased, URLs/punctuation/whitespace cleaned. Exact-match key.
- tokens: content tokens after stopwords, light stemming and synonym rewrite.
  Input to similarity.py.
Raw wording is never modified; callers keep it separately.
"""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAMS = re.compile(r"^(utm_|fbclid$|gclid$|mc_|ref$|ref_src$|igshid$|si$)")
URL_RE = re.compile(r"https?://\S+")
QUESTION_START = re.compile(
    r"^(how|what|why|when|where|which|who|is|are|can|could|should|do|does|did|"
    r"will|would|has|have|any|best|top)\b"
)


def clean_url(url: str) -> str:
    """Drop tracking params, fragments and trailing slashes so one page has one URL."""
    if not url:
        return ""
    parts = urlsplit(url.strip())
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if not TRACKING_PARAMS.match(k)])
    path = parts.path.rstrip("/") or ""
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, query, ""))


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("’", "'").replace("‘", "'")
    text = URL_RE.sub(" ", text).lower()
    text = re.sub(r"'(s|re|ve|ll|d|m|t)\b", r"\1", text)  # don't -> dont, i'm -> im
    text = re.sub(r"[^a-z0-9+#]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def stem(word: str) -> str:
    """Plural/verb-ending folding only. Deliberately weak: wrong merges cost more than misses."""
    if len(word) <= 3 or not word.isalpha():
        return word
    for suffix, repl in (("ies", "y"), ("sses", "ss"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            if suffix == "es" and not word[:-2].endswith(("ss", "x", "ch", "sh")):
                continue
            if suffix == "s" and word.endswith(("ss", "us", "is")):
                continue
            return word[: -len(suffix)] + repl
    return word


class Normalizer:
    def __init__(self, cfg: dict):
        self.stopwords = set(cfg.get("stopwords", []))
        self.synonyms: dict[str, str] = {}
        for group in cfg.get("synonyms", []):
            head = group[0]
            for w in group:
                self.synonyms[w] = head
                self.synonyms[stem(w)] = head

    def tokens(self, text: str) -> list[str]:
        out: list[str] = []
        for w in normalize(text).split():
            if w in self.stopwords:
                continue
            w = self.synonyms.get(w) or self.synonyms.get(stem(w)) or stem(w)
            if w not in self.stopwords and w not in out:
                out.append(w)
        return out


def looks_like_question(text: str) -> bool:
    t = normalize(text)
    return (text or "").strip().endswith("?") or bool(QUESTION_START.match(t))


ANAPHORA = re.compile(r"\b(which one|either|this|that|these|those|it|they|them|each)\b", re.I)


def last_question_sentence(text: str) -> str:
    """For long persona prompts, the final question sentence is the buyer question.

    'We bought seats and nothing changed. How are teams getting AI into their work?'
    -> 'How are teams getting AI into their work?'
    Falls back to the whole prompt when that sentence leans on earlier context
    ('X vs Y for a 10-person team. Which one fits?') or is too short to stand alone.
    """
    text = (text or "").strip()
    parts = [p.strip() for p in re.split(r"(?<=[?.!])\s+", text) if p.strip()]
    questions = [p for p in parts if p.endswith("?")]
    if not questions:
        return text
    last = questions[-1]
    if len(parts) > 1 and (len(last.split()) < 8 or ANAPHORA.search(last)):
        return text
    return last
