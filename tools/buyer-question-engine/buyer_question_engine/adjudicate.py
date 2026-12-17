"""Level 4 dedup: Claude adjudicates the ambiguous pairs, on the subscription.

Only pairs in the ambiguous similarity band ever reach here. All pending
pairs go in one batched `claude -p` call (structured JSON output), run in
subscription posture (ANTHROPIC_API_KEY removed; optionally a shared auth script
via DEMAND_CLAUDE_AUTH). There is deliberately no metered fallback: if the
subscription call fails, the pairs stay pending and the command exits non-zero.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from .resolve import DISTINCT, RELATED, SAME

AUTH_SH = os.environ.get("DEMAND_CLAUDE_AUTH")  # optional: a shell file defining claude_auth_subscription
CLAUDE_BIN = os.environ.get("DEMAND_CLAUDE_BIN", "claude")
MODEL = os.environ.get("DEMAND_ADJUDICATE_MODEL", "sonnet")

SCHEMA = {
    "type": "object",
    "properties": {"verdicts": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "pair_key": {"type": "string"},
            "verdict": {"type": "string", "enum": [SAME, RELATED, DISTINCT]},
            "reasoning": {"type": "string"},
        },
        "required": ["pair_key", "verdict", "reasoning"]}}},
    "required": ["verdicts"],
}

PROMPT = """You are deduplicating buyer questions for a B2B marketing firm's research database.
For each pair, answer one question: would answering Question A thoroughly also answer Question B for the same buyer?

- SAME_QUESTION: yes. One page answers both; B is just different wording.
- RELATED_VARIATION: same topic, but B needs a meaningfully different answer (different angle, stage, audience or scope).
- DISTINCT_QUESTION: different questions that only share words.

Be conservative: when unsure between SAME and RELATED, choose RELATED.
Give one short sentence of reasoning per pair. Return every pair_key exactly once.

Pairs (JSON):
"""


class AdjudicationError(RuntimeError):
    pass


def claude_json(prompt: str, schema: dict, timeout: int = 900) -> dict:
    """One `claude -p` call on the subscription with structured output. Raises AdjudicationError."""
    # Subscription posture: never a metered API key. If DEMAND_CLAUDE_AUTH names a shell
    # file with claude_auth_subscription (SuperMarketers' shared claude_auth.sh), source it;
    # otherwise just drop ANTHROPIC_API_KEY so `claude` uses the logged-in subscription.
    if AUTH_SH and not Path(AUTH_SH).exists():
        raise AdjudicationError(f"DEMAND_CLAUDE_AUTH points at a missing file: {AUTH_SH}")
    posture = (f"source {shlex.quote(AUTH_SH)} && claude_auth_subscription && " if AUTH_SH
               else "unset ANTHROPIC_API_KEY && ")
    cmd = (posture + f"[ -z \"${{ANTHROPIC_API_KEY:-}}\" ] && exec {shlex.quote(CLAUDE_BIN)} -p "
           f"--model {shlex.quote(MODEL)} --output-format json --no-session-persistence "
           f"--json-schema {shlex.quote(json.dumps(schema))}")
    try:
        proc = subprocess.run(["bash", "-c", cmd], input=prompt, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise AdjudicationError(f"claude timed out after {timeout}s") from e
    if proc.returncode != 0:
        raise AdjudicationError(f"claude exited {proc.returncode}: {proc.stderr.strip()[-500:]}")
    return parse_envelope(proc.stdout)


def parse_envelope(stdout: str) -> dict:
    try:
        envelope = json.loads(stdout)
    except json.JSONDecodeError as e:
        raise AdjudicationError(f"claude output is not JSON: {stdout[:300]}") from e
    if envelope.get("is_error"):
        raise AdjudicationError(f"claude reported an error: {str(envelope.get('result'))[:300]}")
    data = envelope.get("structured_output")
    if data is None:
        try:
            data = json.loads(envelope.get("result") or "")
        except json.JSONDecodeError as e:
            raise AdjudicationError("no structured output in claude response") from e
    return data


def claude_adjudicate(pairs: list[dict]) -> list[dict]:
    payload = [{"pair_key": p["pair_key"], "question_a": p["a"], "question_b": p["b"]} for p in pairs]
    data = claude_json(PROMPT + json.dumps(payload, indent=1), SCHEMA, timeout=600)
    return filter_verdicts(data, {p["pair_key"] for p in pairs})


def parse_output(stdout: str, expected: set[str]) -> list[dict]:
    return filter_verdicts(parse_envelope(stdout), expected)


def filter_verdicts(data: dict, expected: set[str]) -> list[dict]:
    return [v for v in data.get("verdicts", []) if v.get("pair_key") in expected
            and v.get("verdict") in (SAME, RELATED, DISTINCT)]


def run(resolver, limit: int | None = None, adjudicator=claude_adjudicate, batch: int = 40) -> dict:
    """Asks in batches and applies each batch as it returns, so a failure keeps earlier verdicts."""
    pairs = resolver.pending_pairs()
    unique = list({p["pair_key"]: p for p in pairs}.values())[: limit or None]
    res = {"asked": 0, "decided": 0, "missing": 0}
    for i in range(0, len(unique), batch):
        chunk = [p for p in unique[i:i + batch]
                 if resolver.store.questions[p["new_id"]]["status"] != "merged"]
        if not chunk:
            continue
        verdicts = {v["pair_key"]: v for v in adjudicator(chunk)}
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        keys = {p["pair_key"] for p in chunk}
        for p in pairs:  # a pair_key can appear for more than one new question
            v = verdicts.get(p["pair_key"])
            if p["pair_key"] in keys and v and resolver.store.questions[p["new_id"]]["status"] != "merged":
                resolver.apply_verdict(p, v["verdict"], v["reasoning"].strip(), f"claude-cli:{MODEL}", now)
                res["decided"] += 1
        res["asked"] += len(chunk)
        res["missing"] += len(chunk) - len(verdicts)
    return res
