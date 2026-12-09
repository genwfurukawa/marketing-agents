#!/usr/bin/env python3
"""Moment map -> vertical 1080x1920 Shorts with burned-in, word-synced captions.

  shorts.py render CAMPAIGN [--ids m01,m03] [--layout split|full] [--crop X:Y:W:H] [--cam X:Y:W:H]
                            [--mask X:Y:W:H] [--model M] [--vocab "Names"] [--no-whisper] [--fix Wrong=Right]
                            [--max-pause 0.5] [--no-tighten] [--denoise] [--rewrite-md] [brand flags]
  shorts.py preview CAMPAIGN --id m01 [--at 5]       # one still frame per Short, to check layout

Reads moments.json (every moment whose "use" includes "short", or --ids), transcript.json,
range.json, facts.md, replace.json. Writes CAMPAIGN/video/shorts/NN-slug.mp4 and
CAMPAIGN/video/shorts.md (only when missing, unless --rewrite-md).

Layouts:
  split  hook on top, the source (or its --crop region) in a frame, captions under it, optional
         facecam (--cam) under the captions. For screen shares and slides.
  full   the source cropped to fill 9:16, hook band on top, captions over the lower third.
         For talking heads.

Text (hook, captions, name line) is rendered with headless Chrome, because common ffmpeg builds
(Homebrew's included) ship without libass and drawtext. Standard library only.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "repurpose-longform" / "scripts"))
import media as M  # noqa: E402

W, H = 1080, 1920
BRAND_FLAGS = ["background", "ink", "muted", "accent", "highlight", "highlight_ink", "font", "display_font",
               "font_file", "display_font_file", "name_line", "url"]


def rect(s):
    if not s:
        return None
    x, y, w, h = (int(float(v)) for v in re.split(r"[:,x ]", s.strip()))
    return x, y, w, h


def slug(text, n=6):
    words = re.sub(r"[^a-z0-9 ]+", " ", text.lower()).split()
    return "-".join(words[:n]) or "short"


def pick_moments(camp, ids):
    if ids:
        want = [i.strip() for i in ids.split(",") if i.strip()]
        by = {m["id"]: m for m in camp.moments}
        missing = [i for i in want if i not in by]
        if missing:
            sys.exit(f"not in moments.json: {', '.join(missing)}")
        return [by[i] for i in want]
    ms = [m for m in camp.moments if "short" in (m.get("use") or [])]
    if not ms:
        sys.exit("no moment has \"short\" in its \"use\" list; pass --ids")
    return ms


def clip_keep(camp, m, video, args, fps):
    """Source segments for one Short: the moment range, minus excluded spans, minus the moment's own
    "skip" spans, with long pauses shrunk (VAD), leading and trailing silence trimmed."""
    a, b = M.parse_time(m["start"]), M.parse_time(m["end"])
    segs = camp.talk_windows(within=(a, b))
    if not segs:
        sys.exit(f"{m['id']}: {M.fmt(a)} to {M.fmt(b)} is outside the talk range or excluded")
    skips = [[M.parse_time(x), M.parse_time(y)] for x, y in m.get("skip", [])]
    segs = M.subtract(segs, skips)
    speech, silence, _ = M.speech_map(video, a, b)
    if speech:
        lead = max(a, speech[0][0] - 0.15)
        tail = min(b, speech[-1][1] + 0.35)
        segs = M.intersect(segs, [[lead, tail]])
    if not args.no_tighten:
        half = args.keep_pause / 2
        pauses = [[s + half, e - half] for s, e in silence if e - s > args.max_pause]
        segs = [s for s in M.subtract(segs, pauses) if s[1] - s[0] >= 0.1]
    return M.quantize(segs, fps)


def phrases(words, fixes, max_words=4, max_chars=24):
    groups, cur = [], []
    for w in words:
        txt = M.apply_fixes(w["text"], fixes).strip()
        if not txt or M.FILLERS.match(M.norm(txt)):
            continue
        cur.append(dict(w, text=txt))
        n = sum(len(x["text"]) + 1 for x in cur)
        if len(cur) >= max_words or n >= max_chars or txt[-1] in ".?!,":
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


class Layout:
    def __init__(self, kind, src_w, src_h, crop, cam):
        self.kind = kind
        cw, ch = (crop[2], crop[3]) if crop else (src_w, src_h)
        if kind == "split":
            self.main = (40, 470, 1000, int(round(1000 * ch / cw / 2)) * 2)
            mh = self.main[3]
            if 470 + mh > 1500:
                sys.exit("the --crop region is too tall for the split layout; use --layout full or a wider crop")
            self.cap = (40, 470 + mh + 40, 1000, 250)
            y = self.cap[1] + self.cap[3] + 30
            if cam:
                cam_w = 560
                cam_h = int(round(cam_w * cam[3] / cam[2] / 2)) * 2
                room = 1740 - y
                if cam_h > room:
                    cam_h = max(120, room // 2 * 2)
                    cam_w = int(round(cam_h * cam[2] / cam[3] / 2)) * 2
                self.cam = ((W - cam_w) // 2, y, cam_w, cam_h)
                y += cam_h + 24
            else:
                self.cam = None
            self.name_y = y
        else:
            self.main = (0, 0, W, H)
            self.cap = (40, 1200, 1000, 300)
            self.cam = None
            self.name_y = 1560


def background_html(layout, hook, brand):
    """split: opaque canvas with hook, frame shadows, name line and url. full: transparent overlay."""
    full = layout.kind == "full"
    css = (".hl{background:var(--hl);color:var(--hl-ink);padding:0 8px;"
           "box-decoration-break:clone;-webkit-box-decoration-break:clone}")
    hook_html = M.hl_markup(hook)
    parts = [f"<style>{css}</style>"]
    if full:
        parts.append(f"<div class='abs' style='left:0;top:0;width:{W}px;height:430px;background:var(--bg)'></div>")
    parts.append(f"<div class='abs' style='left:60px;top:130px;width:960px;height:300px;display:flex;align-items:center'>"
                 f"<div style='font:800 68px/1.12 var(--display);color:var(--ink)'>{hook_html}</div></div>")
    if not full:
        for r, shadow in ((layout.main, "var(--accent)"), (layout.cam, "var(--accent)")):
            if r:
                x, y, w, h = r
                parts.append(f"<div class='abs' style='left:{x + 10}px;top:{y + 10}px;width:{w}px;height:{h}px;background:{shadow}'></div>"
                             f"<div class='abs' style='left:{x - 3}px;top:{y - 3}px;width:{w + 6}px;height:{h + 6}px;background:var(--ink)'></div>")
    if brand.get("name_line"):
        parts.append(f"<div class='abs' style='left:0;width:{W}px;top:{layout.name_y}px;text-align:center;"
                     f"font:600 34px var(--font);color:{'#fff' if full else 'var(--ink)'};"
                     f"{'text-shadow:0 2px 8px rgba(0,0,0,.7);' if full else ''}'>{M.E(brand['name_line'])}</div>")
    if brand.get("url"):
        parts.append(f"<div class='abs' style='left:0;width:{W}px;bottom:70px;text-align:center;"
                     f"font:600 30px var(--font);color:{'#fff' if full else 'var(--muted)'}'>{M.E(brand['url'])}</div>")
    return "".join(parts)


def caption_html(words, active, layout):
    _, _, w, h = layout.cap
    full = layout.kind == "full"
    spans = []
    for i, wd in enumerate(words):
        st = "background:var(--hl);color:var(--hl-ink);box-shadow:0 0 0 6px var(--hl);text-shadow:none" if i == active else ""
        spans.append(f"<span style='{st}'>{M.E(wd)}</span>")
    color = "#fff;text-shadow:0 3px 0 #000,0 0 12px rgba(0,0,0,.8)" if full else "var(--ink)"
    return (f"<div style='width:{w}px;height:{h}px;display:flex;align-items:center;justify-content:center;"
            f"text-align:center;font:800 66px/1.2 var(--font);color:{color};padding:0 20px'>"
            f"<div>{' '.join(spans)}</div></div>")


def build_captions(words, layout, brand, fixes, dur, d):
    items, spans = [], []
    groups = phrases(words, fixes)
    for gi, g in enumerate(groups):
        for j, w in enumerate(g):
            st = w["start"]
            if j + 1 < len(g):
                en = g[j + 1]["start"]
            else:  # hold the phrase through a short pause so captions don't flicker off
                nxt = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else dur
                en = nxt if nxt - w["end"] < 1.0 else w["end"] + 0.4
            items.append(([x["text"] for x in g], j))
            spans.append((st, en))
    cdir = d / "cap"
    cdir.mkdir(parents=True, exist_ok=True)
    for old in cdir.glob("*.png"):
        old.unlink()
    pngs = [cdir / f"{i:05d}.png" for i in range(len(items))]
    blank = cdir / "blank.png"
    M.html_png_batch([caption_html(ws, j, layout) for ws, j in items] + [""], layout.cap[2], layout.cap[3],
                     pngs + [blank], brand)
    lines, t = ["ffconcat version 1.0"], 0.0
    for p, (st, en) in zip(pngs, spans):
        st = max(st, t)
        if st >= dur:
            break
        if st - t > 0.02:
            lines += [f"file '{blank}'", f"duration {st - t:.3f}"]
        en = min(max(en, st + 0.04), dur)
        lines += [f"file '{p}'", f"duration {en - st:.3f}"]
        t = en
    if dur - t > 0.02:
        lines += [f"file '{blank}'", f"duration {dur - t:.3f}"]
    lines.append(f"file '{blank}'")
    f = d / "cap.ffconcat"
    f.write_text("\n".join(lines) + "\n")
    return f, len(items)


def render_one(camp, m, n, args, brand, fixes, info):
    video = camp.need_video()
    fps = info["fps"]
    crop, cam, mask = rect(args.crop), rect(args.cam), rect(args.mask)
    layout = Layout(args.layout, info["width"], info["height"], crop, cam)
    keep = clip_keep(camp, m, video, args, fps)
    dur = M.keep_duration(keep)
    a0, b0 = keep[0]["start"], keep[-1]["end"]
    name = f"{n:02d}-{slug(m.get('slug') or m['title'])}"
    d = camp.dir("video", "build", "shorts", name)
    words, mode = M.get_words(camp, a0, b0, args.model, args.vocab, args.no_whisper, media=video)
    words = M.remap_words(words, keep)
    (d / "words.json").write_text(json.dumps({"mode": mode, "words": words}, indent=1))
    (d / "keep.json").write_text(json.dumps({"segments": keep}, indent=1))
    hook = m.get("hook") or m["title"]
    bg = d / "bg.png"
    M.html_png(background_html(layout, hook, brand), W, H, bg, brand, transparent=args.layout == "full")
    capf, ncap = build_captions(words, layout, brand, fixes, dur, d)

    # trim/concat the kept segments relative to the input seek point
    parts, labels = [], []
    for i, k in enumerate(keep):
        s, e = k["start"] - a0, k["end"] - a0
        sd = e - s
        parts.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v{i}]")
        parts.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d=0.012,afade=t=out:st={max(0, sd - 0.012):.3f}:d=0.012[a{i}]")
        labels.append(f"[v{i}][a{i}]")
    parts.append("".join(labels) + f"concat=n={len(keep)}:v=1:a=1[vc][ac]")
    pre = (f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}," if crop else "")
    if mask:
        pre += f"drawbox=x={mask[0] - (crop[0] if crop else 0)}:y={mask[1] - (crop[1] if crop else 0)}:" \
               f"w={mask[2]}:h={mask[3]}:color={brand['background'].lstrip('#')}:t=fill,"
    x, y, w, h = layout.main
    kx, ky = layout.cap[:2]
    if args.layout == "split":
        parts.append(f"[vc]split=2[m][c]" if cam else "[vc]null[m]")
        parts.append(f"[m]{pre}scale={w}:{h}:flags=lanczos,setsar=1[pm]")
        parts.append(f"[1:v]format=yuv420p,fps={fps}[bg]")
        parts.append(f"[bg][pm]overlay={x}:{y}:shortest=1[b1]")
        last = "b1"
        if cam:
            cx, cy, cw, chh = layout.cam
            parts.append(f"[c]crop={cam[2]}:{cam[3]}:{cam[0]}:{cam[1]},scale={cw}:{chh}:flags=lanczos,setsar=1[cam]")
            parts.append(f"[b1][cam]overlay={cx}:{cy}[b2]")
            last = "b2"
    else:
        parts.append(f"[vc]{pre}scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
                     f"crop={W}:{H},setsar=1,fps={fps}[pm]")
        parts.append("[1:v]format=rgba[ov]")
        parts.append("[pm][ov]overlay=0:0[b1]")
        last = "b1"
    parts.append(f"[2:v]format=rgba[cap]")
    parts.append(f"[{last}][cap]overlay={kx}:{ky}:eof_action=pass,trim=duration={dur:.3f},"
                 f"setpts=PTS-STARTPTS,format=yuv420p[v]")
    parts.append(f"[ac]{','.join(M.audio_chain(args.denoise) or ['anull'])},aresample=48000[aout]")
    graph = d / "graph.txt"
    graph.write_text(";\n".join(parts))
    tmp = d / "pre.mp4"
    M.run([M.ffmpeg(), "-v", "error", "-y", "-ss", f"{a0:.3f}", "-t", f"{b0 - a0 + 0.1:.3f}", "-i", video,
           "-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", bg,
           "-f", "concat", "-safe", "0", "-i", capf, "-/filter_complex", graph,
           "-map", "[v]", "-map", "[aout]", "-map_chapters", "-1", "-r", str(fps), "-c:v", "libx264", "-preset", "medium", "-crf", "20",
           "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", "-ar", "48000", str(tmp) + ".mkv"])
    out = camp.dir("video", "shorts") / f"{name}.mp4"
    af = M.loudnorm_filter(str(tmp) + ".mkv", -14, -1.5)
    M.run([M.ffmpeg(), "-v", "error", "-y", "-i", str(tmp) + ".mkv", "-map", "0:v", "-map", "0:a", "-map_chapters", "-1", "-c:v", "copy",
           "-af", af, "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", out])
    Path(str(tmp) + ".mkv").unlink(missing_ok=True)
    lufs, peak = M.integrated_loudness(out)
    text = " ".join(M.apply_fixes(w["text"], fixes) for w in words if not M.FILLERS.match(M.norm(w["text"])))
    print(f"{name}: {dur:.1f}s from {M.fmt(a0)} to {M.fmt(b0)}, {len(keep)} segments, {ncap} caption frames, "
          f"words: {mode}, {lufs} LUFS")
    return {"name": name, "file": f"shorts/{name}.mp4", "moment": m, "dur": dur, "a": a0, "b": b0,
            "mode": mode, "text": text, "lufs": lufs}


def write_md(camp, results, force):
    path = camp.root / "video" / "shorts.md"
    if path.exists() and not force:
        draft = camp.root / "video" / "build" / "shorts.draft.md"
        M.log(f"{path} exists; wrote the regenerated draft to {draft} instead (use --rewrite-md to replace)")
        path = draft
    lines = ["# Shorts\n",
             "Draft written by shorts.py. Rewrite each title and description before posting: every number "
             "must trace to a fact below, and the source lines stay in this file, not in the post.\n"]
    for r in results:
        m = r["moment"]
        lines.append(f"## {r['name']}\n")
        lines.append(f"- File: `{r['file']}` ({r['dur']:.0f} s, 1080x1920, {r['lufs']} LUFS)")
        lines.append(f"- From: {M.fmt(r['a'])} to {M.fmt(r['b'])} of the recording "
                     f"(moment `{m['id']}`, {m.get('type', '')})")
        lines.append(f"- Caption timing: {r['mode']}\n")
        lines.append(f"**Title:** {m['title']}\n")
        facts = [(f, camp.facts.get(f)) for f in m.get("facts") or []]
        desc = " ".join(x["text"] for _, x in facts if x) or (m.get("quote") or "")
        lines.append(f"**Description:** {desc}\n")
        if facts:
            lines.append("**Facts used:**")
            for f, x in facts:
                lines.append(f"- {f}: {x['text']} (source: {x['source'] or 'MISSING'})" if x else f"- {f}: NOT IN facts.md")
            lines.append("")
        lines.append(f"**What is said:** {r['text']}\n")
    path.write_text("\n".join(lines))
    print(f"wrote {path}")


def cmd_render(args):
    camp = M.Campaign(args.campaign)
    info = M.probe(camp.need_video())
    brand = M.load_brand(camp.root, {k: getattr(args, "brand_" + k) for k in BRAND_FLAGS})
    fixes = M.load_fixes(camp, args.fix)
    moments = pick_moments(camp, args.ids)
    order = {m["id"]: i + 1 for i, m in enumerate(camp.moments)} if args.number_by == "map" else None
    results = []
    for i, m in enumerate(moments, 1):
        n = order[m["id"]] if order else i
        results.append(render_one(camp, m, n, args, brand, fixes, info))
    write_md(camp, results, args.rewrite_md)


def cmd_preview(args):
    camp = M.Campaign(args.campaign)
    outs = sorted((camp.root / "video" / "shorts").glob("*.mp4"))
    if args.id:
        outs = [o for o in outs if o.stem.startswith(args.id)] or outs
    for o in outs:
        png = camp.dir("video", "build", "stills") / f"{o.stem}-{args.at:g}s.png"
        M.run([M.ffmpeg(), "-v", "error", "-y", "-ss", str(args.at), "-i", o, "-frames:v", "1", png], quiet=True)
        print(png)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render")
    r.add_argument("campaign")
    r.add_argument("--ids", help="comma-separated moment ids; default: every moment with use 'short'")
    r.add_argument("--layout", choices=["split", "full"], default="split")
    r.add_argument("--crop", help="source region to show, X:Y:W:H in source pixels (e.g. the slide area)")
    r.add_argument("--cam", help="facecam region in the source, X:Y:W:H; shown under the captions (split)")
    r.add_argument("--mask", help="source region to paint over with the background color, X:Y:W:H")
    r.add_argument("--model", help="ggml whisper model; default: best found")
    r.add_argument("--vocab", default="", help="names and terms whisper should spell right; only words actually said")
    r.add_argument("--no-whisper", action="store_true", help="use transcript cue timings (coarse word sync)")
    r.add_argument("--fix", action="append", default=[], help="caption spelling fix, Wrong=Right (repeatable)")
    r.add_argument("--max-pause", type=float, default=0.5, help="pauses longer than this get shrunk")
    r.add_argument("--keep-pause", type=float, default=0.25)
    r.add_argument("--no-tighten", action="store_true", help="keep the moment's pauses as recorded")
    r.add_argument("--denoise", action="store_true")
    r.add_argument("--number-by", choices=["map", "run"], default="map",
                   help="NN in the file name: order in this run, or position in moments.json")
    r.add_argument("--rewrite-md", action="store_true", help="replace an existing shorts.md")
    g = r.add_argument_group("brand (overrides brain/BRAND.md)")
    for k in BRAND_FLAGS:
        g.add_argument("--" + k.replace("_", "-"), dest="brand_" + k)
    pv = sub.add_parser("preview")
    pv.add_argument("campaign")
    pv.add_argument("--id")
    pv.add_argument("--at", type=float, default=5)
    args = p.parse_args()
    {"render": cmd_render, "preview": cmd_preview}[args.cmd](args)


if __name__ == "__main__":
    main()
