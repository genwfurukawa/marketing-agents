#!/usr/bin/env python3
"""Raw recording -> publishable long-form cut, from a repurpose campaign folder.

  longform.py words    CAMPAIGN [--slice A B] [--model M] [--vocab "Names, Terms"] [--no-whisper]
  longform.py plan     CAMPAIGN [--slice A B] [--removals FILE] [--max-pause 0.45 --keep-pause 0.25]
  longform.py endcard  CAMPAIGN [--title T --text T --url U --name-line N --background #hex ...]
  longform.py render   CAMPAIGN [--end-card] [--denoise] [--height 1080] [--out FILE]
  longform.py chapters CAMPAIGN [--src FILE]
  longform.py levels   CAMPAIGN --at SECONDS [--span 0.4]

Outputs (under CAMPAIGN/video/):
  build/words.json, build/words.txt     word-level transcript of the talk range (ids w0, w1, ...)
  build/keep.json, build/cuts.md        what stays, what goes, and the coverage check
  build/transcript.cut.json             kept words on the cut timeline (for captions)
  end-card.png, longform.mp4, chapters.txt

Times in removals.json, chapters.src.json and --slice are source seconds (or M:SS).
Standard library only; needs ffmpeg, whisper-cli and, for the end card, Chrome or Chromium.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
import media as M  # noqa: E402


def build_dir(camp):
    return camp.dir("video", "build")


def window(camp, args):
    dur = M.probe(camp.need_video())["duration"]
    s, e, exc = camp.talk(dur)
    if getattr(args, "slice", None):
        a, b = (M.parse_time(x) for x in args.slice)
        s, e = max(s, a), min(e, b)
    if e <= s:
        sys.exit(f"empty range: {s} to {e}")
    return s, e, [x for x in exc if x[1] > s and x[0] < e], dur


# ---------------------------------------------------------------- words

def cmd_words(args):
    camp = M.Campaign(args.campaign)
    s, e, _, _ = window(camp, args)
    words, mode = M.get_words(camp, s, e, args.model, args.vocab, args.no_whisper, media=camp.need_video())
    bd = build_dir(camp)
    (bd / "words.json").write_text(json.dumps({"mode": mode, "range": [s, e], "words": words}, indent=1))
    lines, cur = [], None
    for w in words:
        if w.get("chunk") != cur:
            cur = w.get("chunk")
            lines.append(f"\n[{M.fmt_ms(w['start'])}] ({w['id']}) ")
        lines[-1] += w["text"] + " "
    (bd / "words.txt").write_text("".join(lines).strip() + "\n")
    print(f"{len(words)} words from {mode}, {M.fmt(s)} to {M.fmt(e)}; wrote {bd}/words.json and words.txt")


# ---------------------------------------------------------------- plan

def load_removals(path, words):
    """[{"from": "w12", "to": "w40", "reason": "retake"}] or [{"start": 61.2, "end": 75.0, "reason": ...}]."""
    if not path or not Path(path).exists():
        return []
    by_id = {w["id"]: w for w in words}
    out = []
    for r in json.loads(Path(path).read_text()):
        if "from" in r:
            a, b = by_id[r["from"]], by_id[r.get("to", r["from"])]
            out.append((a["start"], b["end"], r.get("reason", "manual")))
        else:
            out.append((M.parse_time(r["start"]), M.parse_time(r["end"]), r.get("reason", "manual")))
    return out


def snap(lo, hi, silence, vad, side, pad, strict=False):
    """Place a cut edge inside [lo, hi] where it can't slice a syllable: inside an overlapping
    silence (pad away from kept speech), else on the quietest 20 ms frame. strict: None unless quiet."""
    for s, e in silence:
        if e < lo or s > hi:
            continue
        edge = min(s + pad, e) if side == "start" else max(e - pad, s)
        return min(max(edge, lo), hi)
    db, win, off = vad["frames"], vad["win"], vad["offset"]
    js = range(max(0, int((lo - off) / win)), min(len(db), int((hi - off) / win) + 1))
    if not js:
        return None if strict else (lo + hi) / 2
    i = min(js, key=lambda j: db[j])
    if strict and db[i] > vad["quiet"]:
        return None
    return off + (i + 0.5) * win


def cmd_plan(args):
    camp = M.Campaign(args.campaign)
    video = camp.need_video()
    lo, hi, excludes, _ = window(camp, args)
    bd = build_dir(camp)
    wj = bd / "words.json"
    if not wj.exists():
        sys.exit(f"run `longform.py words {args.campaign}` first")
    wdata = json.loads(wj.read_text())
    mode = wdata.get("mode", "")
    words = [w for w in wdata["words"] if M.norm(w["text"]) and w["end"] > lo and w["start"] < hi]
    speech, silence, levels = M.speech_map(video, lo, hi)
    removals = load_removals(args.removals or (bd / "removals.json"), words)
    removals += [(a, b, "excluded") for a, b in excludes]

    def removed_reason(w):
        mid = (w["start"] + w["end"]) / 2
        for s, e, why in removals:
            if s <= mid <= e:
                return why
        if not args.keep_fillers and M.FILLERS.match(M.norm(w["text"])):
            return "filler"
        return None

    for w in words:
        w["_cut"] = removed_reason(w)
    spans, cur = [], None
    for i, w in enumerate(words):
        if w["_cut"]:
            if cur and cur["reason"] == w["_cut"] and cur["last"] == i - 1:
                cur["last"] = i
            else:
                cur = {"reason": w["_cut"], "first": i, "last": i}
                spans.append(cur)
        else:
            cur = None
    pad, tol = args.pad, args.tolerance
    vad = {"frames": levels["frames"], "win": levels["win"], "offset": levels["offset"],
           "quiet": levels["floor_db"] + 0.25 * (levels["loud_db"] - levels["floor_db"])}
    half = args.keep_pause / 2
    pause_cuts = [[s + half, e - half] for s, e in silence if e - s > args.max_pause]
    hard = [[a, b] for a, b in excludes]

    def skip(sp, why):
        sp["skip"] = why
        for w in words[sp["first"]:sp["last"] + 1]:
            w["_cut"] = None

    def coverage(w, keep):
        span = max(w["end"] - w["start"], 1e-3)
        return sum(max(0.0, min(w["end"], k["end"]) - max(w["start"], k["start"])) for k in keep) / span

    keep, clipped, leaked = [], [], []
    for _ in range(4):  # revert filler cuts that clip a neighbour, then rebuild
        cut_ranges = list(hard)
        for sp in spans:
            if sp.get("skip"):
                continue
            a, b = words[sp["first"]], words[sp["last"]]
            prev_end = words[sp["first"] - 1]["end"] if sp["first"] > 0 else a["start"]
            next_start = words[sp["last"] + 1]["start"] if sp["last"] + 1 < len(words) else b["end"]
            strict = sp["reason"] == "filler"
            s = snap(min(prev_end, a["start"]) - tol, a["start"] + tol, silence, vad, "start", pad, strict)
            e = snap(b["end"] - tol, max(next_start, b["end"]) + tol, silence, vad, "end", pad, strict)
            if s is None or e is None or e - s < 0.06:
                skip(sp, "no clean edge to cut on")
                continue
            sp["range"] = (s, e)
            cut_ranges.append([s, e])
        kept_speech = M.subtract(speech, cut_ranges)
        if not kept_speech:
            sys.exit("nothing left to keep")
        a0 = max(lo, kept_speech[0][0] - args.head)
        b0 = min(hi, kept_speech[-1][1] + args.tail)
        segs = [x for x in sorted(M.subtract([[a0, b0]], cut_ranges + pause_cuts)) if x[1] - x[0] >= 0.1]
        keep = M.with_out(segs)
        clipped = [w for w in words if not w["_cut"] and coverage(w, keep) < 0.85]
        leaked = [w for w in words if w["_cut"] and coverage(w, keep) > 0.15]
        bad_ids = {w["id"] for w in clipped + leaked}
        bad = [sp for sp in spans if not sp.get("skip") and sp["reason"] == "filler"
               and any(words[i]["id"] in bad_ids for i in range(max(0, sp["first"] - 1), min(len(words), sp["last"] + 2)))]
        if not bad:
            break
        for sp in bad:
            skip(sp, "cut would clip a neighbouring word")
    uncuttable = [sp for sp in spans if sp.get("skip")]
    spans = [sp for sp in spans if not sp.get("skip")]
    new_dur = M.keep_duration(keep)
    cut_words = M.remap_words([{k: v for k, v in w.items() if k != "_cut"} for w in words if not w["_cut"]], keep)
    (bd / "keep.json").write_text(json.dumps(
        {"source": str(video), "range": [lo, hi], "words_mode": mode, "cut_duration": round(new_dur, 3),
         "levels": {k: v for k, v in levels.items() if k not in ("frames",)}, "segments": keep}, indent=1))
    (bd / "transcript.cut.json").write_text(json.dumps(cut_words, indent=1))

    tally = {}
    for sp in spans:
        tally[sp["reason"]] = tally.get(sp["reason"], 0) + 1
    paused = sum(e - s for s, e in pause_cuts)
    src_len = hi - lo
    lines = ["# Cut list\n",
             f"Range {M.fmt_ms(lo)} to {M.fmt_ms(hi)} ({M.fmt(src_len)}) -> cut {M.fmt(new_dur)} "
             f"({100 * (1 - new_dur / src_len):.0f}% removed, {len(keep)} segments)\n",
             f"Word timings: {mode}\n",
             "Removed: " + (", ".join(f"{n} {r}" for r, n in sorted(tally.items())) or "no speech")
             + f"; {len(pause_cuts)} pauses over {args.max_pause}s shrunk to {args.keep_pause}s ({paused:.1f}s total)\n",
             f"Audio levels: floor {levels['floor_db']} dB, speech {levels['loud_db']} dB\n",
             "## Removed speech\n"]
    for sp in spans:
        s, e = sp["range"]
        before = " ".join(x["text"] for x in words[max(0, sp["first"] - 6):sp["first"]])
        after = " ".join(x["text"] for x in words[sp["last"] + 1:sp["last"] + 7])
        cut = " ".join(x["text"] for x in words[sp["first"]:sp["last"] + 1])
        lines.append(f"- **{M.fmt_ms(s)} to {M.fmt_ms(e)}** [{sp['reason']}] ...{before} ~~{cut}~~ {after}...")
    lines.append("\n## Coverage check\n")
    if "coarse" in mode:
        lines.append("Word times are split from transcript cues, so this check is approximate. "
                     "Install a whisper model and rerun `words` for a real check.\n")
    lines.append(f"{len(clipped)} kept words clipped, {len(leaked)} removed words leaking through.")
    for w in clipped[:60]:
        lines.append(f"- clipped: {w['id']} \"{w['text']}\" at {M.fmt_ms(w['start'])} ({coverage(w, keep):.0%} kept)")
    for w in leaked[:60]:
        lines.append(f"- leaked: {w['id']} \"{w['text']}\" at {M.fmt_ms(w['start'])} ({coverage(w, keep):.0%} kept)")
    if uncuttable:
        lines.append("\n## Left in (reverted automatically)\n")
        for sp in uncuttable:
            a = words[sp["first"]]
            lines.append(f"- {M.fmt_ms(a['start'])} [{sp['reason']}: {sp['skip']}] "
                         f"{' '.join(x['text'] for x in words[sp['first']:sp['last'] + 1])}")
    (bd / "cuts.md").write_text("\n".join(lines) + "\n")
    print(f"{M.fmt(src_len)} -> {M.fmt(new_dur)}, {len(keep)} segments, {tally or 'no speech removed'}, "
          f"{len(pause_cuts)} pauses shrunk, {len(clipped)} clipped / {len(leaked)} leaked words; "
          f"wrote {bd}/keep.json, cuts.md, transcript.cut.json")


# ---------------------------------------------------------------- end card, render

BRAND_FLAGS = ["background", "ink", "muted", "accent", "highlight", "highlight_ink", "font", "display_font",
               "font_file", "display_font_file", "name_line", "url"]


def add_brand_flags(p):
    g = p.add_argument_group("brand (overrides brain/BRAND.md)")
    for k in BRAND_FLAGS:
        g.add_argument("--" + k.replace("_", "-"), dest="brand_" + k)


def brand_from(args, camp):
    return M.load_brand(camp.root, {k: getattr(args, "brand_" + k, None) for k in BRAND_FLAGS})


def make_end_card(args, camp):
    brand = brand_from(args, camp)
    out = camp.dir("video") / "end-card.png"
    M.end_card_png(out, brand, title=args.title, text=args.text, url=args.brand_url)
    print(f"wrote {out} (brand from {brand['_source']})")
    return out


def cmd_endcard(args):
    make_end_card(args, M.Campaign(args.campaign))


def cmd_render(args):
    camp = M.Campaign(args.campaign)
    video = camp.need_video()
    bd = build_dir(camp)
    kj = json.loads((bd / "keep.json").read_text())
    info = M.probe(video)
    fps = info["fps"]
    keep = M.quantize([(k["start"], k["end"]) for k in kj["segments"]], fps)
    W, H = info["width"], info["height"]
    filters = []
    if args.crop:  # e.g. drop a browser bar or a facecam strip from a screen share
        x, y, cw, ch = (int(float(v)) for v in args.crop.replace(",", ":").split(":"))
        cw, ch = cw // 2 * 2, ch // 2 * 2
        filters.append(f"crop={cw}:{ch}:{x}:{y}")
        W, H = cw, ch
    if args.height and args.height != H:
        W = int(round(W * args.height / H / 2) * 2)
        H = args.height
        filters.append(f"scale={W}:{H}:flags=lanczos")
    vf = ",".join(filters) or None
    work = bd / f"segs-{W}x{H}"
    joined = M.cut_segments(video, keep, work, fps, vf=vf, crf=args.crf)
    parts = [joined]
    if args.end_card:
        png = camp.root / "video" / "end-card.png"
        if not png.exists() or args.title or args.text:
            png = make_end_card(args, camp)
        brand = brand_from(args, camp)
        endseg = work / "end.mkv"
        M.run([M.ffmpeg(), "-v", "error", "-y", "-loop", "1", "-framerate", str(fps), "-i", png,
               "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{args.end_seconds}",
               "-vf", f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
                      f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color={brand['background'].lstrip('#')},format=yuv420p",
               "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", str(args.crf), "-pix_fmt", "yuv420p",
               "-g", str(int(fps * 2)), *M.AUDIO_SEG, endseg])
        parts.append(endseg)
        joined = M.concat_files(parts, work / "with-end.mkv")
    out = Path(args.out) if args.out else camp.dir("video") / "longform.mp4"
    af = M.loudnorm_filter(joined, -14, -1.5, M.audio_chain(args.denoise))
    M.run([M.ffmpeg(), "-v", "error", "-y", "-i", joined, "-map", "0:v", "-map", "0:a", "-c:v", "copy",
           "-af", af, "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out])
    lufs, peak = M.integrated_loudness(out)
    dur = M.probe(out)["duration"]
    print(f"wrote {out}: {M.fmt(dur)}, {W}x{H}, {len(keep)} segments, {lufs} LUFS, peak {peak} dBFS")
    if not args.keep_work:
        for f in work.glob("*.mkv"):
            if f.name.startswith(("joined", "with-end")):
                f.unlink()


# ---------------------------------------------------------------- chapters

def cmd_chapters(args):
    """chapters.src.json: [{"at": "10:42" or 642.6, "title": "..."}] in SOURCE time -> chapters.txt on the cut."""
    camp = M.Campaign(args.campaign)
    bd = build_dir(camp)
    src = Path(args.src) if args.src else bd / "chapters.src.json"
    if not src.exists() and not args.src and (camp.root / "chapters.md").exists():
        src = camp.root / "chapters.md"  # written by repurpose-capture, source times
    if not src.exists():
        sys.exit(f"write {src} first: [{{\"at\": \"M:SS source time\", \"title\": \"...\"}}]")
    if src.suffix == ".md":
        raw = []
        for line in src.read_text().splitlines():
            m = re.match(r"^\s*(?:[-*]\s*)?\[?((?:\d+:)?\d{1,2}:\d{2})\]?\s*[-:]?\s+(.+?)\s*$", line)
            if m:
                raw.append({"at": m.group(1), "title": m.group(2).strip("* ")})
    else:
        raw = json.loads(src.read_text())
    keep = json.loads((bd / "keep.json").read_text())["segments"]
    total = M.keep_duration(keep)
    items = sorted(((M.raw_to_out(M.parse_time(c["at"]), keep), c["title"].strip()) for c in raw))
    out, warn = [], []
    for t, title in items:
        if t >= total - 10:
            warn.append(f"dropped '{title}': lands in the last 10 s")
            continue
        if out and t - out[-1][0] < 10:
            warn.append(f"dropped '{title}': under 10 s after '{out[-1][1]}' (YouTube minimum)")
            continue
        out.append([t, title])
    if not out:
        sys.exit("no chapters left")
    out[0][0] = 0.0  # YouTube needs the first chapter at 0:00
    hours = total >= 3600
    text = "\n".join(f"{M.fmt(t, hours)} {title}" for t, title in out) + "\n"
    if len(out) < 3:
        warn.append("YouTube needs at least 3 chapters for them to show")
    dest = camp.dir("video") / "chapters.txt"
    dest.write_text(text)
    print(text + f"wrote {dest}")
    for w in warn:
        M.log("WARNING:", w)


def cmd_levels(args):
    camp = M.Campaign(args.campaign)
    a = max(0.0, args.at - args.span)
    _, _, lv = M.speech_map(camp.need_video(), a, args.at + args.span)
    print(f"floor {lv['floor_db']} dB, speech {lv['loud_db']} dB (window only)")
    for i, d in enumerate(lv["frames"]):
        t = a + i * lv["win"]
        bar = "#" * max(0, int((d - lv["floor_db"] + 6) / 2))
        print(f"{t:9.2f} {d:6.1f} {bar}{'  <-- t' if abs(t - args.at) < lv['win'] / 2 else ''}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    w = sub.add_parser("words", help="word-level transcript of the talk range")
    w.add_argument("campaign")
    w.add_argument("--slice", nargs=2, metavar=("A", "B"), help="only this source range (testing)")
    w.add_argument("--model", help="ggml whisper model; default: best one found in the usual cache dirs")
    w.add_argument("--vocab", default="", help="names and terms whisper should spell right")
    w.add_argument("--no-whisper", action="store_true", help="use transcript cue timings (coarse)")

    pl = sub.add_parser("plan", help="keep list from range.json, removals.json and pauses")
    pl.add_argument("campaign")
    pl.add_argument("--slice", nargs=2, metavar=("A", "B"))
    pl.add_argument("--removals", help="default: video/build/removals.json")
    pl.add_argument("--pad", type=float, default=0.08)
    pl.add_argument("--max-pause", type=float, default=0.45)
    pl.add_argument("--keep-pause", type=float, default=0.25)
    pl.add_argument("--tolerance", type=float, default=0.08)
    pl.add_argument("--head", type=float, default=0.3)
    pl.add_argument("--tail", type=float, default=0.6)
    pl.add_argument("--keep-fillers", action="store_true")

    ec = sub.add_parser("endcard", help="render video/end-card.png")
    ec.add_argument("campaign")
    ec.add_argument("--title")
    ec.add_argument("--text")
    add_brand_flags(ec)

    rn = sub.add_parser("render", help="render video/longform.mp4 from keep.json")
    rn.add_argument("campaign")
    rn.add_argument("--out")
    rn.add_argument("--end-card", action="store_true", help="append the end card")
    rn.add_argument("--end-seconds", type=float, default=5)
    rn.add_argument("--title", help="end-card headline; *stars* mark the highlight")
    rn.add_argument("--text", help="end-card line under the headline")
    rn.add_argument("--denoise", action="store_true", help="afftdn noise reduction")
    rn.add_argument("--height", type=int, help="output height, e.g. 1080")
    rn.add_argument("--crop", help="source region to keep, X:Y:W:H (applied before --height)")
    rn.add_argument("--crf", type=int, default=18)
    rn.add_argument("--keep-work", action="store_true")
    add_brand_flags(rn)

    ch = sub.add_parser("chapters", help="map chapters.src.json onto the cut -> video/chapters.txt")
    ch.add_argument("campaign")
    ch.add_argument("--src")

    lv = sub.add_parser("levels", help="20 ms energy frames around a source time")
    lv.add_argument("campaign")
    lv.add_argument("--at", type=float, required=True)
    lv.add_argument("--span", type=float, default=0.4)

    args = p.parse_args()
    {"words": cmd_words, "plan": cmd_plan, "endcard": cmd_endcard, "render": cmd_render,
     "chapters": cmd_chapters, "levels": cmd_levels}[args.cmd](args)


if __name__ == "__main__":
    main()
