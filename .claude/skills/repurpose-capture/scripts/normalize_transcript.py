#!/usr/bin/env python3
"""Normalize a call transcript into the repurpose campaign format.

Reads any of:
  - WebVTT (.vtt) from Zoom, Google Meet, Teams ("Speaker: text" cues)
  - SubRip (.srt)
  - whisper.cpp JSON (-oj output, with or without word timestamps)
  - Plain text with timestamps: "[12:34] Speaker: text", "12:34 Speaker: text",
    or Fathom/Circleback style "Speaker (12:34): text" / "00:12:34 - Speaker"

Writes <campaign>/transcript.json:
  {"source": "...", "segments": [{"start", "end", "speaker", "text"}], "words": [...]}
and <campaign>/transcript.txt (one line per segment, "[MM:SS] Speaker: text"),
which is what the model reads when it builds the moment map. When
<campaign>/range.json exists, also writes transcript-talk.txt: the talk range
only, minus excluded spans and excluded speakers (safe to show or share).

Usage:
  normalize_transcript.py <transcript-file> <campaign-dir> [--merge-gap 1.5]

Standard library only.
"""
import argparse
import json
import os
import re
import sys

TS = r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?"


def to_sec(h, m, s, ms):
    total = int(h or 0) * 3600 + int(m) * 60 + int(s)
    if ms:
        total += int(ms.ljust(3, "0")) / 1000.0
    return round(float(total), 3)


def split_speaker(text):
    m = re.match(r"^([A-Z][^:]{0,60}?):\s+(.*)$", text.strip(), re.S)
    if m and len(m.group(1).split()) <= 6:
        return m.group(1).strip(), m.group(2).strip()
    return "", text.strip()


def parse_cues(raw):
    """VTT and SRT share the 'start --> end' cue shape."""
    segs = []
    blocks = re.split(r"\n\s*\n", raw.replace("\r\n", "\n"))
    cue_re = re.compile(TS + r"\s*-->\s*" + TS)
    for block in blocks:
        lines = [l for l in block.strip().split("\n") if l.strip()]
        for i, line in enumerate(lines):
            m = cue_re.search(line)
            if not m:
                continue
            g = m.groups()
            start, end = to_sec(*g[0:4]), to_sec(*g[4:8])
            text = " ".join(lines[i + 1:])
            text = re.sub(r"<[^>]+>", "", text).strip()
            if not text:
                break
            speaker, body = split_speaker(text)
            segs.append({"start": start, "end": end, "speaker": speaker, "text": body})
            break
    return segs


def parse_whisper_json(data):
    segs, words = [], []
    for item in data.get("transcription", []):
        off = item.get("offsets", {})
        start, end = off.get("from", 0) / 1000.0, off.get("to", 0) / 1000.0
        text = item.get("text", "").strip()
        if text:
            segs.append({"start": start, "end": end, "speaker": "", "text": text})
        for tok in item.get("tokens", []) or []:
            t = tok.get("text", "")
            if not t.strip() or t.startswith("[_"):
                continue
            o = tok.get("offsets", {})
            words.append({"start": o.get("from", 0) / 1000.0, "end": o.get("to", 0) / 1000.0, "text": t.strip()})
    # OpenAI-style {"segments": [...]} also accepted
    for item in data.get("segments", []):
        segs.append({"start": float(item["start"]), "end": float(item["end"]),
                     "speaker": item.get("speaker", ""), "text": item.get("text", "").strip()})
        for w in item.get("words", []) or []:
            words.append({"start": float(w["start"]), "end": float(w["end"]), "text": w.get("word", w.get("text", "")).strip()})
    return segs, words


def parse_plain(raw):
    segs = []
    patterns = [
        re.compile(r"^\[?" + TS + r"\]?\s*[-–]?\s*([^:]{1,60}):\s*(.+)$"),          # [12:34] Name: text
        re.compile(r"^([^:(]{1,60})\s*\(" + TS + r"\)\s*:?\s*(.+)$"),                # Name (12:34): text
    ]
    header = re.compile(r"^\[?" + TS + r"\]?\s*[-–]\s*(.{1,60})$")                   # 00:12:34 - Name (text on next lines)
    pending = None
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        m = patterns[0].match(line)
        if m:
            g = m.groups()
            segs.append({"start": to_sec(*g[0:4]), "end": None, "speaker": g[4].strip(), "text": g[5].strip()})
            pending = None
            continue
        m = patterns[1].match(line)
        if m:
            g = m.groups()
            segs.append({"start": to_sec(*g[1:5]), "end": None, "speaker": g[0].strip(), "text": g[5].strip()})
            pending = None
            continue
        m = header.match(line)
        if m:
            g = m.groups()
            pending = {"start": to_sec(*g[0:4]), "end": None, "speaker": g[4].strip(), "text": ""}
            segs.append(pending)
            continue
        if pending is not None:
            pending["text"] = (pending["text"] + " " + line).strip()
        elif segs:
            segs[-1]["text"] += " " + line
    for i, s in enumerate(segs):
        if s["end"] is None:
            s["end"] = segs[i + 1]["start"] if i + 1 < len(segs) else s["start"] + 5.0
    return [s for s in segs if s["text"]]


def merge(segs, gap):
    """Join consecutive cues from the same speaker so segments read as thoughts."""
    out = []
    for s in sorted(segs, key=lambda x: x["start"]):
        if out and out[-1]["speaker"] == s["speaker"] and s["start"] - out[-1]["end"] <= gap \
                and len(out[-1]["text"]) < 600:
            out[-1]["end"] = s["end"]
            out[-1]["text"] += " " + s["text"]
        else:
            out.append(dict(s))
    return out


def mmss(t):
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("transcript")
    ap.add_argument("campaign")
    ap.add_argument("--merge-gap", type=float, default=1.5)
    a = ap.parse_args()

    raw = open(a.transcript, encoding="utf-8", errors="replace").read()
    words = []
    ext = os.path.splitext(a.transcript)[1].lower()
    if ext == ".json":
        segs, words = parse_whisper_json(json.loads(raw))
    elif ext in (".vtt", ".srt") or "-->" in raw[:2000]:
        segs = parse_cues(raw)
    else:
        segs = parse_plain(raw)
    if not segs:
        sys.exit("No timed segments found. Check the transcript format (see the docstring).")

    segs = merge(segs, a.merge_gap)
    os.makedirs(a.campaign, exist_ok=True)
    out = {"source": os.path.abspath(a.transcript), "segments": segs, "words": words}
    with open(os.path.join(a.campaign, "transcript.json"), "w") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    with open(os.path.join(a.campaign, "transcript.txt"), "w") as f:
        for s in segs:
            who = f"{s['speaker']}: " if s["speaker"] else ""
            f.write(f"[{mmss(s['start'])}] {who}{s['text']}\n")

    # With range.json present, also write the talk-only file: inside the talk
    # range, outside excluded spans, without excluded speakers. Show this one.
    rp = os.path.join(a.campaign, "range.json")
    if os.path.exists(rp):
        rng = json.load(open(rp))
        lo, hi = rng.get("talk_start", 0), rng.get("talk_end", 1e12)
        spans = rng.get("exclude", [])
        drop = set(rng.get("exclude_speakers", []))
        kept = 0
        with open(os.path.join(a.campaign, "transcript-talk.txt"), "w") as f:
            for s in segs:
                if s["end"] <= lo or s["start"] >= hi or s["speaker"] in drop:
                    continue
                if any(s["start"] >= e0 and s["end"] <= e1 for e0, e1 in spans):
                    continue
                who = f"{s['speaker']}: " if s["speaker"] else ""
                f.write(f"[{mmss(s['start'])}] {who}{s['text']}\n")
                kept += 1
        print(f"transcript-talk.txt: {kept} segments inside the talk range")

    speakers = {}
    for s in segs:
        speakers[s["speaker"] or "(unlabeled)"] = speakers.get(s["speaker"] or "(unlabeled)", 0) + 1
    print(json.dumps({"segments": len(segs), "words": len(words),
                      "first": mmss(segs[0]["start"]), "last": mmss(segs[-1]["end"]),
                      "speakers": speakers}, indent=1))


if __name__ == "__main__":
    main()
