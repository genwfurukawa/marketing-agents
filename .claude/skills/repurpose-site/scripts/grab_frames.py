#!/usr/bin/env python3
"""Grab still frames from a recording for blog posts, carousels and thumbnails.

Usage:
  grab_frames.py <campaign-dir> [--times 18:14,20:33] [--from-moments demo,stat] [--width 1600]

With --from-moments, grabs one frame from the middle of every moment whose type
is listed (reads moments.json). With --times, grabs exactly those timestamps.
Writes <campaign>/site/media/NN-<slug>.jpg and prints the list.

Needs ffmpeg on PATH. Standard library only.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys


def parse_t(s):
    parts = [float(p) for p in s.strip().split(":")]
    t = 0.0
    for p in parts:
        t = t * 60 + p
    return t


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "frame"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("campaign")
    ap.add_argument("--times", default="")
    ap.add_argument("--from-moments", default="")
    ap.add_argument("--width", type=int, default=1600)
    a = ap.parse_args()

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found. Install it (macOS: brew install ffmpeg).")
    src = json.load(open(os.path.join(a.campaign, "source.json")))
    video = src.get("video")
    if not video or not os.path.exists(video):
        sys.exit("source.json has no readable 'video' path.")

    shots = []
    if a.times:
        for i, t in enumerate(a.times.split(",")):
            shots.append((parse_t(t), f"t{t.replace(':', '')}"))
    if a.from_moments:
        types = set(a.from_moments.split(","))
        for m in json.load(open(os.path.join(a.campaign, "moments.json"))):
            if m.get("type") in types:
                shots.append(((m["start"] + m["end"]) / 2.0, slug(m.get("title", m["id"]))))
    if not shots:
        sys.exit("Nothing to grab. Pass --times or --from-moments.")

    out = os.path.join(a.campaign, "site", "media")
    os.makedirs(out, exist_ok=True)
    for i, (t, name) in enumerate(sorted(shots), 1):
        path = os.path.join(out, f"{i:02d}-{name}.jpg")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", video,
                        "-frames:v", "1", "-vf", f"scale={a.width}:-2", "-q:v", "3", path], check=True)
        print(f"{int(t)//60:02d}:{int(t)%60:02d}  {path}")


if __name__ == "__main__":
    main()
