#!/usr/bin/env python3
"""Shared helpers for the repurpose-longform, repurpose-shorts and repurpose-podcast skills.

Standard library only. Wraps ffmpeg, ffprobe, whisper-cli (whisper.cpp) and, for text
rendering, a headless Chrome or Chromium. Import it from a sibling skill with:

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "repurpose-longform" / "scripts"))
    import media

What lives here:
  tools        find ffmpeg, ffprobe, whisper-cli, Chrome, and a whisper model
  Campaign     read <campaign>/source, transcript.json, range.json, moments.json, facts.md
  speech_map   energy VAD (adapts to the recording's noise floor), used to snap cuts to silence
  transcribe   chunked whisper run with tight word timings, or a coarse fallback from cues
  intervals    subtract, intersect, keep lists, raw time to output time
  render       per-segment cut and join, two-pass loudness normalization
  brand        colors, fonts, name line and end-card text from flags or brain/BRAND.md
  html_png     render HTML to PNG with headless Chrome (ffmpeg builds often lack libass/drawtext)
"""
import base64
import concurrent.futures as cf
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO_EXT = {".m4a", ".mp3", ".wav", ".aac", ".flac", ".ogg", ".opus"}
TRANSCRIPT_EXT = {".vtt", ".srt", ".json", ".txt"}
HALLUCINATIONS = {"you", "thankyou", "thanks", "bye", "thanksforwatching", "okay"}
FILLERS = re.compile(r"^(um+|uh+|uhm+|umm+|erm+|er|ah+|hmm+|mm+|eh)$", re.I)


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def norm(text):
    return re.sub(r"[^\w']", "", text).lower()


def fmt(t, hours=None):
    """Seconds to M:SS, or H:MM:SS when hours is True or t >= 3600."""
    t = max(0, int(round(t)))
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    if hours or (hours is None and h):
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def fmt_ms(t):
    m, s = divmod(t, 60)
    return f"{int(m):02d}:{s:05.2f}"


def parse_time(v):
    """'2:57', '1:02:03', '177.5' or a number -> seconds."""
    if isinstance(v, (int, float)):
        return float(v)
    parts = [float(p) for p in str(v).strip().split(":")]
    t = 0.0
    for p in parts:
        t = t * 60 + p
    return t


# ---------------------------------------------------------------- tools

def tool(name, env=None):
    """Resolve a binary: env var, then PATH, then the usual Homebrew and local prefixes."""
    if env and os.environ.get(env):
        return os.environ[env]
    found = shutil.which(name)
    if found:
        return found
    for prefix in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"):
        p = Path(prefix) / name
        if p.exists():
            return str(p)
    return None


def ffmpeg():
    p = tool("ffmpeg", "FFMPEG")
    if not p:
        sys.exit("ffmpeg not found. Install it (macOS: brew install ffmpeg) or set FFMPEG=/path/to/ffmpeg")
    return p


def ffprobe():
    p = tool("ffprobe", "FFPROBE")
    if not p:
        sys.exit("ffprobe not found. It ships with ffmpeg.")
    return p


def whisper_cli():
    return tool("whisper-cli", "WHISPER_CLI")


MODEL_DIRS = [
    "~/.cache/whisper-models",
    "~/.cache/whisper.cpp",
    "~/.cache/hyperframes/whisper/models",
    "~/.local/share/whisper.cpp/models",
    "~/whisper.cpp/models",
    "/opt/homebrew/share/whisper-cpp",
    "/usr/local/share/whisper-cpp",
    "./models",
]
# best first for word timing on English speech; tiny test models are skipped
MODEL_ORDER = ["medium.en", "large-v3-turbo", "large-v3", "small.en", "medium", "small", "base.en", "base", "tiny.en", "tiny"]


def find_model(explicit=None):
    """A ggml whisper model path, or None. Order: --model, $WHISPER_MODEL, the known cache dirs."""
    for cand in (explicit, os.environ.get("WHISPER_MODEL")):
        if cand:
            p = Path(cand).expanduser()
            if p.exists():
                return p
            sys.exit(f"whisper model not found: {p}")
    found = []
    for d in MODEL_DIRS:
        d = Path(d).expanduser()
        if d.is_dir():
            found += [p for p in d.glob("ggml-*.bin") if "for-tests" not in p.name]

    def rank(p):
        stem = p.name[len("ggml-"):-len(".bin")]
        for i, name in enumerate(MODEL_ORDER):
            if stem == name or stem.startswith(name + "-q") or stem.startswith(name + "-"):
                return i
        return len(MODEL_ORDER)
    found.sort(key=lambda p: (rank(p), p.name))
    return found[0] if found else None


def find_chrome(explicit=None):
    for cand in (explicit, os.environ.get("CHROME")):
        if cand and Path(cand).exists():
            return cand
    for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              "/Applications/Chromium.app/Contents/MacOS/Chromium",
              "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"):
        if Path(p).exists():
            return p
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"):
        p = shutil.which(name)
        if p:
            return p
    return None


def run(cmd, quiet=False, **kw):
    cmd = [str(c) for c in cmd]
    if not quiet:
        log("+", " ".join(cmd)[:240])
    return subprocess.run(cmd, check=True, **kw)


def probe(path):
    out = subprocess.run([ffprobe(), "-v", "error", "-show_entries",
                          "stream=index,codec_type,r_frame_rate,width,height,channels:format=duration",
                          "-of", "json", str(path)], check=True, capture_output=True, text=True).stdout
    info = json.loads(out)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    res = {"duration": float(info["format"]["duration"]), "audio_tracks": len(audio), "video": bool(video)}
    if video:
        num, den = video["r_frame_rate"].split("/")
        res.update(fps=round(float(num) / float(den), 3), width=video["width"], height=video["height"])
    return res


# ---------------------------------------------------------------- campaign

class Campaign:
    """One campaign folder, per the shared repurpose input contract."""

    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        if not self.root.is_dir():
            sys.exit(f"campaign folder not found: {self.root}")
        self.sources = self._sources()
        self.video = self.sources.get("video")
        self.audio = self.sources.get("audio")
        tj = self.root / "transcript.json"
        self.transcript = json.loads(tj.read_text()) if tj.exists() else {"segments": [], "words": []}
        if isinstance(self.transcript, list):  # tolerate a bare segment list
            self.transcript = {"segments": self.transcript, "words": []}
        rj = self.root / "range.json"
        self.range = json.loads(rj.read_text()) if rj.exists() else {}
        mj = self.root / "moments.json"
        self.moments = json.loads(mj.read_text()) if mj.exists() else []
        fm = self.root / "facts.md"
        self.facts = parse_facts(fm.read_text()) if fm.exists() else {}

    def _sources(self):
        src = self.root / "source"
        out = {}
        for sj in (src / "source.json", self.root / "source.json"):  # either place
            if sj.exists():
                for k, v in json.loads(sj.read_text()).items():
                    if v and isinstance(v, str) and k not in out:
                        p = Path(v).expanduser()
                        out[k] = p if p.is_absolute() else (sj.parent / p).resolve()
        if src.is_dir():
            for p in sorted(src.iterdir()):
                ext = p.suffix.lower()
                if ext in VIDEO_EXT and "video" not in out:
                    out["video"] = p
                elif ext in AUDIO_EXT and "audio" not in out:
                    out["audio"] = p
                elif ext in TRANSCRIPT_EXT and p.name != "source.json" and "transcript" not in out:
                    out["transcript"] = p
        for k, p in out.items():
            if k in ("video", "audio") and not Path(p).exists():
                sys.exit(f"source {k} listed but missing: {p}")
        return out

    def need_video(self):
        if not self.video:
            sys.exit(f"no video in {self.root}/source (add the file, or a source.json with \"video\")")
        return self.video

    def audio_source(self):
        """The best file to take audio from: the separate audio track if there is one."""
        a = self.audio or self.video
        if not a:
            sys.exit(f"no audio or video in {self.root}/source")
        return a

    @property
    def segments(self):
        return self.transcript.get("segments") or []

    def talk(self, duration=None):
        """(talk_start, talk_end, exclude list). Falls back to the whole file."""
        s = parse_time(self.range.get("talk_start", 0))
        e = self.range.get("talk_end")
        e = parse_time(e) if e is not None else (duration or (self.segments[-1]["end"] if self.segments else 0))
        exc = [[parse_time(a), parse_time(b)] for a, b in self.range.get("exclude", [])]
        return s, e, exc

    def talk_windows(self, duration=None, within=None):
        s, e, exc = self.talk(duration)
        if within:
            s, e = max(s, within[0]), min(e, within[1])
        return subtract([[s, e]], exc)

    def dir(self, *parts):
        d = self.root.joinpath(*parts)
        d.mkdir(parents=True, exist_ok=True)
        return d


def parse_facts(text):
    """facts.md -> {"F1": {"text": ..., "source": ...}}. Accepts '- F1: text' / '**F1** text' / '## F1 ...'."""
    facts, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^\s*(?:[-*]\s*|#+\s*)?\**\s*(F\d+)\**\s*[:.)\-]?\s*(.*)$", line)
        if m:
            cur = m.group(1)
            facts[cur] = {"text": m.group(2).strip(" *"), "source": ""}
            continue
        if cur:
            s = re.match(r"^\s*[-*]?\s*\**source\**\s*[:\-]\s*(.*)$", line, re.I)
            if s:
                facts[cur]["source"] = s.group(1).strip()
            elif line.strip() and not facts[cur]["text"]:
                facts[cur]["text"] = line.strip()
    return facts


# ---------------------------------------------------------------- intervals

def subtract(intervals, cuts):
    out = []
    for s, e in intervals:
        pieces = [[s, e]]
        for cs, ce in cuts:
            nxt = []
            for ps, pe in pieces:
                if ce <= ps or cs >= pe:
                    nxt.append([ps, pe])
                    continue
                if cs > ps:
                    nxt.append([ps, cs])
                if ce < pe:
                    nxt.append([ce, pe])
            pieces = nxt
        out.extend(pieces)
    return [p for p in out if p[1] - p[0] > 1e-3]


def intersect(segs, windows, min_len=0.08):
    out = []
    for s, e in segs:
        for a, b in windows:
            x, y = max(s, a), min(e, b)
            if y - x >= min_len:
                out.append([x, y])
    return sorted(out)


def with_out(segs):
    res, t = [], 0.0
    for s, e in segs:
        res.append({"start": round(s, 3), "end": round(e, 3), "out": round(t, 3)})
        t += e - s
    return res


def keep_duration(keep):
    return keep[-1]["out"] + keep[-1]["end"] - keep[-1]["start"] if keep else 0.0


def quantize(segs, fps):
    """Snap cut points to the frame grid so audio and video lengths match per segment."""
    out = []
    for s, e in segs:
        a, b = round(s * fps) / fps, round(e * fps) / fps
        if b - a >= 2 / fps:
            out.append([a, b])
    return with_out(out)


def raw_to_out(t, keep):
    """Map a source time onto the cut timeline. Times inside a removed gap move to the next kept frame."""
    for k in keep:
        if t < k["start"]:
            return k["out"]
        if t <= k["end"]:
            return k["out"] + (t - k["start"])
    return keep_duration(keep) if keep else 0.0


def remap_words(words, keep):
    """Words in source time -> words on the keep timeline, by midpoint (whisper times are approximate)."""
    res = []
    for w in words:
        mid = (w["start"] + w["end"]) / 2
        k = next((k for k in keep if k["start"] <= mid <= k["end"]), None)
        if k is None:
            continue
        off = k["out"] - k["start"]
        res.append(dict(w, start=round(max(w["start"], k["start"]) + off, 3),
                        end=round(min(w["end"], k["end"]) + off, 3)))
    return sorted(res, key=lambda w: w["start"])


# ---------------------------------------------------------------- VAD

def speech_map(path, start=0.0, end=None, audio_track=0, win=0.02):
    """Energy VAD over [start, end] of a media file, via ffmpeg astats.
    Returns (speech_runs, silence_runs, levels) in source seconds. Threshold adapts to the
    recording: hysteresis between floor + 20% and floor + 40% of the floor-to-loud range.
    Ported from the edit-recording skill."""
    n = int(16000 * win)
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    if end:
        cmd += ["-t", f"{end - start:.3f}"]
    cmd += ["-i", str(path), "-map", f"0:a:{audio_track}", "-af",
            f"aformat=channel_layouts=mono,aresample=16000,asetnsamples=n={n}:p=0,astats=metadata=1:reset=1,"
            "ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-", "-f", "null", "-"]
    out = subprocess.run(cmd, check=True, capture_output=True, text=True).stdout
    db = []
    for line in out.splitlines():
        if line.startswith("lavfi."):
            v = line.split("=", 1)[1]
            db.append(-120.0 if "inf" in v else float(v))
    if not db:
        return [], [], {"floor_db": 0, "loud_db": 0, "threshold_db": 0, "frames": [], "win": win, "offset": start}
    pw = [10 ** (d / 10) for d in db]
    k = 5
    sm = []
    for i in range(len(pw)):  # ~100ms smoothing in the power domain
        lo, hi = max(0, i - k // 2), min(len(pw), i + k // 2 + 1)
        sm.append(10 * math.log10(max(sum(pw[lo:hi]) / (hi - lo), 1e-12)))
    srt = sorted(sm)
    floor, loud = srt[len(srt) // 5], srt[int(len(srt) * 0.95)]
    rng = max(loud - floor, 12.0)
    hi_thr, lo_thr = floor + 0.4 * rng, floor + 0.2 * rng
    runs, cur = [], None
    for i, d in enumerate(sm):
        if cur is None and d > hi_thr:
            cur = [i * win, (i + 1) * win]
        elif cur is not None and d > lo_thr:
            cur[1] = (i + 1) * win
        elif cur is not None:
            runs.append(cur)
            cur = None
    if cur:
        runs.append(cur)
    merged = []
    for r in runs:  # bridge consonant dips
        if merged and r[0] - merged[-1][1] < 0.12:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    speech = [r for r in merged if r[1] - r[0] >= 0.15]
    edge_thr, reach = floor + 4.0, int(0.3 / win)

    def grow(i, step):  # soft onsets and trailing consonants
        best, quiet = i, 0
        for m in range(1, reach + 1):
            j = i + step * m
            if j < 0 or j >= len(db):
                break
            if db[j] > edge_thr:
                best, quiet = j, 0
            else:
                quiet += 1
                if quiet > 2:
                    break
        return best

    for r in speech:
        r[0] = grow(int(r[0] / win), -1) * win
        r[1] = (grow(int(r[1] / win) - 1, 1) + 1) * win
    for a_, b_ in zip(speech, speech[1:]):
        a_[1] = min(a_[1], b_[0])
    total = len(db) * win
    silence, t = [], 0.0
    for s, e in speech:
        if s > t:
            silence.append([t, s])
        t = e
    if t < total:
        silence.append([t, total])
    shift = lambda rs: [[round(a + start, 3), round(b + start, 3)] for a, b in rs]  # noqa: E731
    levels = {"floor_db": round(floor, 1), "loud_db": round(loud, 1), "threshold_db": round(hi_thr, 1),
              "frames": db, "win": win, "offset": start}
    return shift(speech), shift(silence), levels


# ---------------------------------------------------------------- transcription

def spread_stacked(ws):
    """whisper sometimes emits zero-length words followed by one word that owns the span; spread them."""
    i = 0
    while i < len(ws):
        j = i
        while j + 1 < len(ws) and ws[j]["end"] - ws[j]["start"] < 0.05:
            j += 1
        if j > i:
            a, b = ws[i]["start"], ws[j]["end"]
            lens = [max(len(norm(w["text"])), 1) for w in ws[i:j + 1]]
            t = a
            for w, n in zip(ws[i:j + 1], lens):
                w["start"] = t
                t += (b - a) * n / sum(lens)
                w["end"] = t
        i = j + 1
    for w in ws:
        w["start"], w["end"] = round(w["start"], 3), round(w["end"], 3)


def transcribe(path, start=0.0, end=None, model=None, vocab="", language="en", audio_track=0,
               max_chunk=6.0, split_gap=0.35):
    """Word-level transcript of [start, end] in source seconds.

    Whisper over one long file drifts by seconds. So: split at pauses found by the VAD into
    chunks of max_chunk seconds or less, run every chunk through one whisper-cli call (the model
    loads once), then rescale each chunk's words into its measured speech span.
    Ported from the edit-recording skill (filler pass left out)."""
    wc = whisper_cli()
    if not wc:
        sys.exit("whisper-cli not found (macOS: brew install whisper-cpp)")
    model = Path(model)
    speech, _, levels = speech_map(path, start, end, audio_track)
    db, win, off = levels["frames"], levels["win"], levels["offset"]

    def split_long(s, e):
        if e - s <= max_chunk:
            return [[s, e]]
        lo, hi = int((s - off + 1.0) / win), int((e - off - 1.0) / win)
        if hi <= lo:
            return [[s, e]]
        i = min(range(lo, hi), key=lambda j: db[j])
        cut = i * win + off
        return split_long(s, cut) + split_long(cut + win, e)

    chunks = []
    for s0, e0 in speech:
        for s, e in split_long(s0, e0):
            if chunks and s - chunks[-1][1] < split_gap and e - chunks[-1][0] <= max_chunk:
                chunks[-1][1] = e
            else:
                chunks.append([s, e])
    tmp = Path(tempfile.mkdtemp(prefix="rp-chunks-"))
    files = []

    def cut_chunk(i_se):
        i, (s, e) = i_se
        f = tmp / f"c{i:05d}.wav"
        a = max(0.0, s - 0.1)
        subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-ss", f"{a:.3f}", "-to", f"{e + 0.15:.3f}",
                        "-i", str(path), "-map", f"0:a:{audio_track}", "-ac", "1", "-ar", "16000",
                        "-af", "adelay=300:all=1,apad=pad_dur=0.5", str(f)], check=True)
        return (f, a - 0.3, s, e)  # 300ms of leading silence shifts whisper's zero

    with cf.ThreadPoolExecutor(8) as ex:
        files = list(ex.map(cut_chunk, enumerate(chunks)))
    log(f"{len(chunks)} speech chunks (VAD floor {levels['floor_db']} dB, speech {levels['loud_db']} dB); "
        f"transcribing with {model.name}")

    def run_whisper(targets, prompt):
        for b in range(0, len(targets), 200):
            cmd = [wc, "-m", str(model), "-l", language, "-ml", "1", "-sow", "-oj", "-np"]
            if prompt:
                cmd += ["--prompt", prompt]
            for f, *_ in targets[b:b + 200]:
                cmd += ["-f", str(f)]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def read_chunk(ci):
        f, offset, s, e = files[ci]
        data = json.loads(Path(f"{f}.json").read_text())
        ws, in_tag = [], False
        for seg in data["transcription"]:
            text = seg["text"].strip()
            if text.startswith(("[", "(")):
                in_tag = True
            if in_tag or not text:  # [BLANK_AUDIO], (music)
                in_tag = in_tag and not text.endswith(("]", ")"))
                continue
            a = seg["offsets"]["from"] / 1000 + offset
            b = seg["offsets"]["to"] / 1000 + offset
            if norm(text) == "" and ws:
                ws[-1]["text"] += text
                continue
            ws.append({"text": text, "start": a, "end": max(b, a + 0.02), "chunk": ci})
        if ws:
            rs, re_ = ws[0]["start"], ws[-1]["end"]
            ns, ne = max(rs, s), min(re_, e)
            k = (ne - ns) / (re_ - rs) if re_ > rs else 1.0
            for w in ws:
                w["start"] = ns + (w["start"] - rs) * k
                w["end"] = ns + (w["end"] - rs) * k
            spread_stacked(ws)
        return ws

    def squash(ws):
        return "".join(norm(w["text"]) for w in ws)

    run_whisper(files, vocab)
    per_chunk = [read_chunk(ci) for ci in range(len(files))]
    pn = norm(vocab.replace(" ", ""))
    echoes = [ci for ci, ws in enumerate(per_chunk) if pn and len(squash(ws)) > 3 and squash(ws) in pn]
    if echoes:  # on unclear audio whisper echoes the prompt back; redo those without it
        log(f"{len(echoes)} chunks echoed the vocab prompt; redoing them without it")
        run_whisper([files[ci] for ci in echoes], "")
        for ci in echoes:
            per_chunk[ci] = read_chunk(ci)
    words = []
    for ws in per_chunk:
        if squash(ws) in HALLUCINATIONS:
            continue
        words += ws
    for i, w in enumerate(words):
        w["id"] = f"w{i}"
    shutil.rmtree(tmp, ignore_errors=True)
    return [{"id": w["id"], "text": w["text"], "start": w["start"], "end": w["end"], "chunk": w["chunk"]}
            for w in words]


def cue_words(segments, start=0.0, end=None):
    """Coarse word timings from transcript cues: each cue's span split across its words by length.
    Good enough for phrase captions, not for word-accurate highlight or filler cuts."""
    words = []
    for ci, seg in enumerate(segments):
        a, b = float(seg["start"]), float(seg["end"])
        if (end is not None and a >= end) or b <= start:
            continue
        toks = seg["text"].split()
        if not toks:
            continue
        total = sum(len(t) + 1 for t in toks)
        t = a
        for tok in toks:
            d = (b - a) * (len(tok) + 1) / total
            if t + d > start and (end is None or t < end):
                words.append({"text": tok, "start": round(t, 3), "end": round(t + d, 3), "chunk": ci})
            t += d
    for i, w in enumerate(words):
        w["id"] = f"w{i}"
    return words


def get_words(camp, start, end, model_arg=None, vocab="", no_whisper=False, media=None):
    """Best available word timings for [start, end]: whisper on the source if a model exists,
    else the transcript's own words, else cue-split words. Returns (words, mode)."""
    media = media or camp.audio_source()
    model = None if no_whisper else find_model(model_arg)
    if model and whisper_cli():
        return transcribe(media, start, end, model, vocab), f"whisper ({model.name})"
    tw = [w for w in camp.transcript.get("words") or [] if w["end"] > start and w["start"] < end]
    if tw:
        for i, w in enumerate(tw):
            w.setdefault("id", f"w{i}")
        return tw, "transcript words"
    why = "no whisper model found" if not no_whisper else "--no-whisper"
    log(f"WARNING: {why}; word timings come from transcript cues, so word sync is coarser "
        f"(each cue's time split across its words by length).")
    return cue_words(camp.segments, start, end), "transcript cues (coarse)"


def apply_fixes(text, fixes):
    for a, b in fixes:
        text = re.sub(rf"\b{re.escape(a)}\b", b, text)
    return text


def load_fixes(camp, extra=()):
    """Spelling fixes for captions: <campaign>/replace.json {"Wrong": "Right"} plus --fix A=B flags."""
    fixes = []
    for p in (camp.root / "replace.json", camp.root / "video" / "replace.json"):
        if p.exists():
            fixes += list(json.loads(p.read_text()).items())
    for f in extra or []:
        if "=" in f:
            a, b = f.split("=", 1)
            fixes.append((a, b))
    return fixes


# ---------------------------------------------------------------- render

AUDIO_SEG = ["-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"]


def cut_segments(src, keep, work, fps, vf=None, audio_track=0, jobs=6, crf=16, video=True):
    """Encode each keep segment on its own (fast seek, 12 ms audio fades at every join), then
    stream-copy concat. Returns the joined .mkv. Much faster than one trim/concat graph on long cuts."""
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    ff = ffmpeg()

    def one(i_k):
        i, k = i_k
        d = k["end"] - k["start"]
        f = work / f"seg{i:05d}.mkv"
        if f.exists():
            return f
        af = f"afade=t=in:d=0.012,afade=t=out:st={max(0, d - 0.012):.3f}:d=0.012"
        cmd = [ff, "-v", "error", "-y", "-ss", f"{k['start']:.3f}", "-i", str(src), "-t", f"{d:.3f}",
               "-map", f"0:a:{audio_track}", "-map_chapters", "-1", "-af", af]
        if video:
            cmd += ["-map", "0:v:0", "-r", str(fps)]
            if vf:
                cmd += ["-vf", vf]
            cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
                    "-g", str(int(fps * 2))]
        else:
            cmd += ["-vn"]
        tmp = str(f) + ".tmp.mkv"
        subprocess.run(cmd + AUDIO_SEG + [tmp], check=True)
        Path(tmp).rename(f)
        return f

    with cf.ThreadPoolExecutor(jobs) as ex:
        files = list(ex.map(one, enumerate(keep)))
    return concat_files(files, work / "joined.mkv")


def concat_files(files, out):
    lst = Path(out).with_suffix(".txt")
    lst.write_text("".join(f"file '{Path(f).resolve()}'\n" for f in files))
    run([ffmpeg(), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])
    return Path(out)


def audio_chain(denoise=False, highpass=80):
    ch = []
    if highpass:
        ch.append(f"highpass=f={highpass}")
    if denoise:
        ch.append("afftdn=nf=-25")
    return ch


def measure_loudness(path, pre=()):
    """Run loudnorm in measure mode (after the optional pre-chain). Returns its JSON."""
    af = ",".join(list(pre) + ["loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json"])
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path), "-map", "0:a:0", "-af", af, "-f", "null", "-"],
                       capture_output=True, text=True)
    return json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])


def loudnorm_filter(path, target=-14.0, tp=-1.5, pre=()):
    """Two-pass, linear loudnorm filter string for `path` (measure first, then apply)."""
    m = measure_loudness(path, pre)
    ln = (f"loudnorm=I={target}:TP={tp}:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
          f"offset={m['target_offset']}:linear=true")
    return ",".join(list(pre) + [ln, "aresample=48000"])


def integrated_loudness(path):
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path), "-map", "0:a:0", "-af",
                        "ebur128=peak=true:framelog=quiet", "-f", "null", "-"], capture_output=True, text=True)
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    p = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r.stderr)
    return (float(i[-1]) if i else None, float(p[-1]) if p else None)


# ---------------------------------------------------------------- brand

BRAND_DEFAULTS = {
    "background": "#111111",      # canvas behind the video (Shorts, end card)
    "surface": "#1c1c1c",
    "ink": "#ffffff",             # main text
    "muted": "#a3a3a3",
    "accent": "#7c5cff",          # small labels, frame shadow
    "highlight": "#ffd60a",       # active caption word and hook highlight
    "highlight_ink": "#111111",   # text on the highlight
    "font": "Inter, 'Helvetica Neue', Helvetica, Arial, sans-serif",
    "display_font": "",           # headlines; defaults to font
    "font_file": "",
    "display_font_file": "",
    "name_line": "",              # e.g. "Jane Doe · Acme"; empty hides it
    "url": "",                    # small footer text on Shorts and the end card
    "end_card_title": "",
    "end_card_text": "",
}


def find_brand_md(start):
    """brain/BRAND.md in the campaign folder or any parent, else in the working directory."""
    for d in [Path(start).resolve(), *Path(start).resolve().parents, Path.cwd()]:
        p = d / "brain" / "BRAND.md"
        if p.exists():
            return p
    return None


def load_brand(camp_root, overrides=None):
    """Brand tokens: defaults < brain/BRAND.md '## Video' section < flags.

    BRAND.md format (any '## Video' or '## Visual' section, one 'key: value' per line):
        ## Video
        background: #f5efe4
        ink: #0a0a0a
        highlight: #dfff05
        font_file: brand/fonts/Inter.woff2
        name_line: Jane Doe · Acme
        url: acme.com
        end_card_title: Get the checklist
        end_card_text: Link in the description."""
    brand = dict(BRAND_DEFAULTS)
    src = "defaults"
    p = find_brand_md(camp_root)
    if p:
        sec = None
        for line in p.read_text().splitlines():
            h = re.match(r"^#{1,4}\s+(.*)$", line)
            if h:
                sec = h.group(1).strip().lower()
                continue
            if sec and (sec.startswith("video") or sec.startswith("visual")):
                m = re.match(r"^\s*[-*]?\s*`?([a-z_]+)`?\s*:\s*(.+?)\s*$", line)
                if m and m.group(1) in brand:
                    v = m.group(2).strip("`\"' ")
                    if m.group(1).endswith("_file") and v:
                        v = str((p.parent.parent / v).resolve()) if not Path(v).is_absolute() else v
                    brand[m.group(1)] = v
                    src = str(p)
    for k, v in (overrides or {}).items():
        if v not in (None, ""):
            brand[k] = v
    brand["display_font"] = brand["display_font"] or brand["font"]
    brand["_source"] = src
    return brand


def _font_face(family, path):
    p = Path(path).expanduser()
    if not p.exists():
        log(f"font file not found, using system fonts: {p}")
        return ""
    mime = {".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf"}.get(p.suffix.lower(),
                                                                                                    "font/ttf")
    uri = f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()
    return f"@font-face{{font-family:'{family}';src:url({uri});font-weight:100 900;font-style:normal}}"


def brand_css(brand):
    css = ""
    body, disp = brand["font"], brand["display_font"]
    if brand.get("font_file"):
        css += _font_face("BrandBody", brand["font_file"])
        body = f"'BrandBody', {body}"
    if brand.get("display_font_file"):
        css += _font_face("BrandDisplay", brand["display_font_file"])
        disp = f"'BrandDisplay', {disp}"
    elif brand.get("font_file") and brand["display_font"] == brand["font"]:
        disp = body
    css += (f":root{{--bg:{brand['background']};--surface:{brand['surface']};--ink:{brand['ink']};"
            f"--muted:{brand['muted']};--accent:{brand['accent']};--hl:{brand['highlight']};"
            f"--hl-ink:{brand['highlight_ink']};--font:{body};--display:{disp}}}")
    return css


E = html.escape


def html_png(body, w, h, out, brand, transparent=False, chrome=None):
    """Render an HTML body to a w x h PNG with headless Chrome."""
    ch = find_chrome(chrome)
    if not ch:
        sys.exit("Chrome or Chromium not found; it renders captions, hooks and the end card "
                 "(set CHROME=/path/to/chrome). Homebrew's ffmpeg has no libass or drawtext.")
    doc = (f"<!doctype html><html><head><meta charset='utf-8'><style>{brand_css(brand)}"
           "*{box-sizing:border-box;margin:0;padding:0}"
           f"html,body{{width:{w}px;height:{h}px;overflow:hidden;position:relative;"
           f"background:{'transparent' if transparent else 'var(--bg)'};color:var(--ink);font-family:var(--font)}}"
           ".abs{position:absolute}"
           f"</style></head><body>{body}</body></html>")
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
        f.write(doc)
    args = [ch, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
            "--no-first-run", "--no-default-browser-check", f"--window-size={w},{h}",
            "--virtual-time-budget=3000", f"--screenshot={Path(out).resolve()}"]
    if transparent:
        args.append("--default-background-color=00000000")
    subprocess.run(args + [f"file://{f.name}"], check=True, capture_output=True)
    Path(f.name).unlink()
    if not Path(out).exists():
        sys.exit(f"Chrome did not write {out}")
    return Path(out)


def html_png_batch(blocks, w, h, outs, brand, transparent=True, per=40):
    """Render many same-size HTML blocks: stack them in one page, screenshot, slice with ffmpeg
    (crop y = frame number * h). One Chrome launch per `per` frames."""
    for s in range(0, len(blocks), per):
        part = blocks[s:s + per]
        tmp = Path(tempfile.mkdtemp(prefix="rp-strip-"))
        strip = tmp / "strip.png"
        body = "".join(f"<div style='position:absolute;left:0;top:{j * h}px;width:{w}px;height:{h}px'>{b}</div>"
                       for j, b in enumerate(part))
        html_png(body, w, h * len(part), strip, brand, transparent)
        pattern = tmp / "f%05d.png"
        run([ffmpeg(), "-v", "error", "-y", "-loop", "1", "-i", strip, "-vf", f"crop={w}:{h}:0:n*{h}",
             "-frames:v", str(len(part)), "-start_number", "0", pattern], quiet=True)
        for j, o in enumerate(outs[s:s + per]):
            shutil.move(str(tmp / f"f{j:05d}.png"), str(o))
        shutil.rmtree(tmp, ignore_errors=True)


def hl_markup(text):
    """'Named in 23 of 25. *Cited in 3.*' -> escaped HTML with the *starred* part highlighted."""
    parts = re.split(r"\*([^*]+)\*", text)
    out = []
    for i, p in enumerate(parts):
        out.append(f"<span class='hl'>{E(p)}</span>" if i % 2 else E(p))
    return "".join(out)


def end_card_png(out, brand, w=1920, h=1080, title=None, text=None, url=None):
    title = title or brand.get("end_card_title") or "Thanks for watching"
    text = text if text is not None else brand.get("end_card_text", "")
    url = url if url is not None else brand.get("url", "")
    s = w / 1920
    body = (f"<style>.hl{{background:var(--hl);color:var(--hl-ink);padding:0 .12em;"
            f"box-decoration-break:clone;-webkit-box-decoration-break:clone}}</style>"
            f"<div class='abs' style='left:{140 * s}px;top:0;bottom:0;width:{1500 * s}px;display:flex;"
            f"flex-direction:column;justify-content:center;gap:{36 * s}px'>"
            f"<div style='font:800 {104 * s}px/1.14 var(--display)'>{hl_markup(title)}</div>"
            + (f"<div style='font:500 {42 * s}px/1.35 var(--font);color:var(--muted);max-width:{1300 * s}px'>{E(text)}</div>" if text else "")
            + (f"<div style='align-self:flex-start;background:var(--hl);color:var(--hl-ink);font:800 {44 * s}px var(--display);"
               f"padding:{20 * s}px {32 * s}px'>{E(url)}</div>" if url else "")
            + "</div>"
            + (f"<div class='abs' style='left:{140 * s}px;bottom:{64 * s}px;font:600 {28 * s}px var(--font);color:var(--muted)'>"
               f"{E(brand['name_line'])}</div>" if brand.get("name_line") else ""))
    return html_png(body, w, h, out, brand)
