#!/usr/bin/env python3
"""Recording -> podcast episode: a trimmed, loudness-normalized mp3 plus an episode-time transcript.

  podcast.py render CAMPAIGN [--from-longform] [--lufs -16] [--bitrate 128k] [--mono] [--denoise]
                             [--max-pause 1.0 --keep-pause 0.5 | --no-tighten]
                             [--title T --artist A --album A --year Y]
  podcast.py tag    CAMPAIGN [--md audio/podcast.md] [--title T]   # ID3 title + chapters from podcast.md

render writes:
  audio/episode.mp3                    the episode
  audio/build/keep.json                which source seconds made it in
  audio/build/episode-transcript.txt   transcript segments re-timed to the episode ("[MM:SS] Speaker: text"),
                                       which is what podcast.md's timestamps are written from

The cut: the talk range from range.json minus "exclude", with long pauses shrunk (VAD), or with
--from-longform, exactly the segments of video/build/keep.json so audio and video match.
Loudness defaults to -16 LUFS integrated, -1.5 dBTP (the common podcast target); pass --lufs -14
to match the video. Standard library only; needs ffmpeg built with libmp3lame.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "repurpose-longform" / "scripts"))
import media as M  # noqa: E402


def episode_keep(camp, args, src):
    if args.from_longform:
        kj = camp.root / "video" / "build" / "keep.json"
        if not kj.exists():
            sys.exit(f"--from-longform: {kj} not found; run repurpose-longform's plan first")
        data = json.loads(kj.read_text())
        rng = data.get("range")
        if rng:
            M.log(f"using the long-form cut of {M.fmt(rng[0])} to {M.fmt(rng[1])}")
        return M.with_out([(k["start"], k["end"]) for k in data["segments"]])
    dur = M.probe(src)["duration"]
    segs = camp.talk_windows(dur)
    if args.slice:
        a, b = (M.parse_time(x) for x in args.slice)
        segs = M.intersect(segs, [[a, b]])
    if not segs:
        sys.exit("nothing in the talk range")
    if not args.no_tighten:
        lo, hi = segs[0][0], segs[-1][1]
        _, silence, _ = M.speech_map(src, lo, hi)
        half = args.keep_pause / 2
        pauses = [[s + half, e - half] for s, e in silence if e - s > args.max_pause]
        segs = [s for s in M.subtract(segs, pauses) if s[1] - s[0] >= 0.1]
    return M.with_out(segs)


def episode_transcript(camp, keep):
    lines = []
    for seg in camp.segments:
        s, e = float(seg["start"]), float(seg["end"])
        if not any(k["start"] < e and k["end"] > s for k in keep):
            continue
        t = M.raw_to_out(s, keep)
        who = f"{seg['speaker']}: " if seg.get("speaker") else ""
        lines.append(f"[{M.fmt(t)}] {who}{seg['text']}")
    return "\n".join(lines) + "\n"


def cmd_render(args):
    camp = M.Campaign(args.campaign)
    src = camp.audio_source()
    keep = episode_keep(camp, args, src)
    bd = camp.dir("audio", "build")
    (bd / "keep.json").write_text(json.dumps({"source": str(src), "segments": keep}, indent=1))
    work = bd / "segs"
    for f in work.glob("*.mkv"):
        f.unlink()
    joined = M.cut_segments(src, keep, work, fps=25, video=False, jobs=8)
    af = M.loudnorm_filter(joined, args.lufs, -1.5, M.audio_chain(args.denoise))
    out = Path(args.out) if args.out else camp.dir("audio") / "episode.mp3"
    meta = []
    for k in ("title", "artist", "album"):
        if getattr(args, k):
            meta += ["-metadata", f"{k}={getattr(args, k)}"]
    if args.year:
        meta += ["-metadata", f"date={args.year}"]
    ch = ["-ac", "1"] if args.mono else ["-ac", "2"]
    M.run([M.ffmpeg(), "-v", "error", "-y", "-i", joined, "-vn", "-af", af, *ch, "-ar", "44100",
           "-c:a", "libmp3lame", "-b:a", args.bitrate, "-id3v2_version", "3", *meta, out])
    for f in work.glob("*"):
        f.unlink()
    work.rmdir()
    (bd / "episode-transcript.txt").write_text(episode_transcript(camp, keep))
    lufs, peak = M.integrated_loudness(out)
    dur = M.probe(out)["duration"]
    src_len = sum(k["end"] - k["start"] for k in keep)
    print(f"wrote {out}: {M.fmt(dur)} ({len(keep)} segments, {src_len:.0f} s of source), "
          f"{lufs} LUFS, peak {peak} dBFS; transcript at {bd / 'episode-transcript.txt'}")


def parse_md(text):
    """Pull the first title option and the timestamps out of podcast.md."""
    title, stamps, sec = None, [], ""
    for line in text.splitlines():
        h = re.match(r"^#{2,3}\s+(.*)$", line)
        if h:
            sec = h.group(1).lower()
            continue
        if title is None and "title" in sec:
            m = re.match(r"^\s*(?:\d+[.)]|[-*])\s+\**(.+?)\**\s*$", line)
            if m:
                title = m.group(1).strip()
        if "timestamp" in sec or "chapter" in sec:
            m = re.match(r"^\s*[-*]?\s*\(?((?:\d+:)?\d{1,2}:\d{2})\)?\s*[-:]?\s+(.+?)\s*$", line)
            if m:
                stamps.append((M.parse_time(m.group(1)), m.group(2).strip("* ")))
    return title, stamps


def cmd_tag(args):
    camp = M.Campaign(args.campaign)
    mp3 = camp.root / "audio" / "episode.mp3"
    md = Path(args.md) if args.md else camp.root / "audio" / "podcast.md"
    if not mp3.exists() or not md.exists():
        sys.exit(f"need {mp3} and {md}")
    title, stamps = parse_md(md.read_text())
    title = args.title or title
    dur = M.probe(mp3)["duration"]
    stamps = [s for s in sorted(stamps) if s[0] < dur]
    if not stamps:
        sys.exit(f"no timestamps found under a 'Timestamps' heading in {md}")
    esc = lambda s: re.sub(r"([=;#\\\n])", r"\\\1", s)  # noqa: E731
    lines = [";FFMETADATA1"]
    if title:
        lines.append(f"title={esc(title)}")
    for i, (t, name) in enumerate(stamps):
        end = stamps[i + 1][0] if i + 1 < len(stamps) else dur
        lines += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(t * 1000)}", f"END={int(end * 1000)}", f"title={esc(name)}"]
    meta = camp.dir("audio", "build") / "chapters.ffmeta"
    meta.write_text("\n".join(lines) + "\n")
    tmp = mp3.with_suffix(".tagged.mp3")
    M.run([M.ffmpeg(), "-v", "error", "-y", "-i", mp3, "-i", meta, "-map", "0:a", "-map_metadata", "0",
           "-map_metadata", "1", "-map_chapters", "1", "-c", "copy", "-id3v2_version", "3", tmp])
    tmp.replace(mp3)
    print(f"tagged {mp3}: title '{title}', {len(stamps)} chapters")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render")
    r.add_argument("campaign")
    r.add_argument("--out")
    r.add_argument("--from-longform", action="store_true", help="reuse video/build/keep.json")
    r.add_argument("--slice", nargs=2, metavar=("A", "B"), help="only this source range (testing)")
    r.add_argument("--lufs", type=float, default=-16.0)
    r.add_argument("--bitrate", default="128k")
    r.add_argument("--mono", action="store_true")
    r.add_argument("--denoise", action="store_true")
    r.add_argument("--max-pause", type=float, default=1.0)
    r.add_argument("--keep-pause", type=float, default=0.5)
    r.add_argument("--no-tighten", action="store_true")
    for k in ("title", "artist", "album", "year"):
        r.add_argument("--" + k)
    t = sub.add_parser("tag")
    t.add_argument("campaign")
    t.add_argument("--md")
    t.add_argument("--title")
    args = p.parse_args()
    {"render": cmd_render, "tag": cmd_tag}[args.cmd](args)


if __name__ == "__main__":
    main()
