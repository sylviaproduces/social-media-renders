#!/usr/bin/env python3
"""
frames_videos.py - build 9:16 "frames" comparison videos from any set of 16:9 videos.

Usage (two ways to give it videos; no project structure is assumed)
  A) files:      python3 frames_videos.py FINAL.mp4 PASS1.mp4 PASS2.mov ...      (the FIRST file is the final)
  B) directory:  python3 frames_videos.py /path/to/DIR                            (DIR/final/ holds the final;
                 every other video under DIR, in any subfolder, goes in the pool)

Options: [-o OUT_DIR] [--labels PATH] [--only 3up|2up] [--match TEXT] [--dry-run] [--check-only]
         [--overwrite] [--force] [--jobs N] [--fps N] [--draft] [--font PATH]

Labels: each video is labeled from labels.json (looked up by filename without extension) or, if it has no entry,
from its prettified filename. labels.json is read from the folder this script lives in, unless --labels PATH is given.
The final is labeled "Final" unless labels.json says otherwise.

Videos produced (final = the 16:9 final)
  3up : final always in the middle; every ordered pair (top, bottom) from the pool.
  2up : final on top with each pool item below, then final on the bottom with each pool item above.

Output: 1080x1920, same frame rate and length as the final, audio from the final, H.264 high profile CRF 14 / slow.
Layout: 3-up = three full-width 1080x608 frames with labels on the frames (some labels leave the safe band, reported
as NOTEs); 2-up = full-width frames with label strips above, kept inside the safe band.
Safe zones: the zone table below is ported 1:1 from "Safe Zone Check" (SafeZone_MultiPlatform.jsx,
YouTube Shorts + TikTok + Instagram Reels, blocked AND caution zones). Layout uses the strictest
vertical band, and every label's ink box is checked against every zone before rendering.
Requires: Pillow, and ffmpeg + ffprobe (on PATH, or via the static-ffmpeg package). Label font: Montserrat-Bold.ttf next to this script.
"""
import argparse, itertools, json, math, os, re, subprocess, sys, shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# ----------------------------------------------------------------------------- safe zones
# Ported from SafeZone_MultiPlatform.jsx. Rects are (x1, y1, x2, y2) on a 1080x1920 frame.
BASE_W, BASE_H = 1080, 1920
PLATFORMS = {
    "youtube": {"label": "YouTube Shorts", "short": "YT", "zones": [
        ('blocked', (0, 0, 1080, 240), 'Top bar (search / header)'),
        ('blocked', (0, 1540, 1080, 1920), 'Bottom (title, channel, subscribe)'),
        ('blocked', (0, 0, 60, 1920), 'Left edge'),
        ('blocked', (960, 0, 1080, 1920), 'Right edge'),
        ('blocked', (880, 720, 960, 1920), 'Button rail (like/dislike/comment/share)'),
        ('caution', (0, 0, 1080, 288), 'Top - Google ad safe zone (288px)'),
        ('caution', (0, 1248, 1080, 1920), 'Bottom - Google ad safe zone (672px)'),
        ('caution', (888, 0, 1080, 1920), 'Right - Google ad safe zone (192px)'),
    ]},
    "tiktok": {"label": "TikTok", "short": "TT", "zones": [
        ('blocked', (0, 0, 1080, 160), 'Top bar (Following / For You / search)'),
        ('blocked', (0, 1440, 1080, 1920), 'Bottom (username, caption, sound)'),
        ('blocked', (0, 0, 120, 1920), 'Left edge'),
        ('blocked', (960, 0, 1080, 1920), 'Right edge'),
        ('blocked', (780, 840, 960, 1920), 'Button rail (profile/like/comment/save/share)'),
        ('caution', (0, 0, 1080, 240), 'Top - TikTok In-Feed template (240px)'),
        ('caution', (0, 1260, 1080, 1920), 'Bottom - long captions / ad CTA (660px)'),
    ]},
    "instagram": {"label": "Instagram Reels", "short": "IG", "zones": [
        ('blocked', (0, 0, 1080, 250), 'Top bar (Reels header / camera)'),
        ('blocked', (0, 1600, 1080, 1920), 'Bottom (username, caption, audio)'),
        ('blocked', (0, 0, 120, 1920), 'Left edge'),
        ('blocked', (960, 0, 1080, 1920), 'Right edge'),
        ('blocked', (845, 1152, 960, 1920), 'Button rail (like/comment/share/save)'),
        ('caution', (0, 0, 1080, 269), 'Top - Meta 14% (269px)'),
        ('caution', (0, 1248, 1080, 1920), 'Bottom - Meta 35% (672px)'),
        ('caution', (853, 1152, 1080, 1920), 'Rail - Meta 40% bottom-right'),
    ]},
}

# ----------------------------------------------------------------------------- safe-zone logic
def all_zones():
    """Flatten PLATFORMS into one list of zone dicts (platform, level, name, x1,y1,x2,y2)."""
    out = []
    for key, p in PLATFORMS.items():
        for level, r, name in p["zones"]:
            out.append(dict(platform=key, short=p["short"], level=level, name=name,
                            x1=r[0], y1=r[1], x2=r[2], y2=r[3]))
    return out

def overlaps(b, z, tol=1):
    """True if box b=(x1,y1,x2,y2) overlaps zone z by more than `tol` px (same rule as the JSX checker)."""
    return b[0] < z["x2"] - tol and b[2] > z["x1"] + tol and b[1] < z["y2"] - tol and b[3] > z["y1"] + tol

def zone_hits(b, zones, tol=1):
    """Port of zoneHits(): return every zone box b touches.
    A CAUTION hit is dropped for a platform that already has a BLOCKED hit (avoids double-reporting)."""
    hits, blocked = [], set()
    for z in zones:
        if z["level"] == "blocked" and overlaps(b, z, tol):
            hits.append(z); blocked.add(z["platform"])
    for z in zones:
        if z["level"] == "caution" and z["platform"] not in blocked and overlaps(b, z, tol):
            hits.append(z)
    return hits

def strict_vertical_band():
    """Return (top, bottom) y-limits of the strictest vertical safe band.
    Takes the deepest full-width top zone and the highest full-width bottom zone across all platforms,
    blocked + caution, so text inside the band is clear of every platform UI."""
    top = max(z["y2"] for z in all_zones() if z["x1"] == 0 and z["x2"] == BASE_W and z["y1"] == 0)
    bot = min(z["y1"] for z in all_zones() if z["x1"] == 0 and z["x2"] == BASE_W and z["y2"] == BASE_H)
    return top, bot

# ----------------------------------------------------------------------------- accessibility
PHONE_CSS_W = 390          # common phone viewport width (CSS px)
MIN_BOLD_CSS_PX = 18.66    # WCAG "large text" threshold for bold (14pt)
MIN_CONTRAST = 4.5         # WCAG AA normal text (we get far more on black)

def lum(c):
    """WCAG relative luminance of an (r,g,b) color."""
    f = lambda v: (v / 255 / 12.92) if v / 255 <= 0.03928 else (((v / 255) + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])

def contrast(a, b):
    """WCAG contrast ratio (1..21) between two (r,g,b) colors."""
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)

# ----------------------------------------------------------------------------- config
W, H = BASE_W, BASE_H
BG = (0, 0, 0)
TEXT = (255, 255, 255)
FONT_PX = 52              # 52px @1080 wide = 18.8 CSS px on a 390px phone (>= 18.66 bold "large text")
STRIP_H = 72              # label strip height above each frame
GAP_AFTER = 8             # gap between a frame and the next strip
PILL_ALPHA = 0.70         # 3-up labels sit ON the video in a black pill at this opacity
PILL_PAD_X, PILL_TOP = 28, 20   # pill padding left/right of text, and gap from the frame's top edge
INK_PAD = 6               # extra margin around text ink when checking zones
SCRIPT_DIR = Path(__file__).resolve().parent      # labels.json and the bundled font live next to the script
BUNDLED_FONT = "Montserrat-Bold.ttf"
OUT_DIR_NAME = "frames_out"                       # default output folder name; never scanned for inputs
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".mxf", ".webm"}
FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/google-fonts/ofl/montserrat/Montserrat[wght].ttf",
    "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]

def load_font(px, path=None):
    """Load a bold TrueType font at `px` size: --font path first, then the Montserrat-Bold.ttf bundled next to
    this script, then common system fonts (with a one-time warning, since the look then depends on the machine)."""
    from PIL import ImageFont
    bundled = str(SCRIPT_DIR / BUNDLED_FONT)
    for p in ([path] if path else []) + [bundled] + FONT_CANDIDATES:
        if p and os.path.exists(p):
            if p != path and p != bundled and not getattr(load_font, "warned", False):
                print(f"WARN: {BUNDLED_FONT} not found next to the script; using system font {p}"); load_font.warned = True
            f = ImageFont.truetype(p, px)
            try: f.set_variation_by_name("Bold")   # variable fonts (Montserrat etc.)
            except Exception: pass
            return f
    sys.exit("No bold font found. Pass --font /path/to/Bold.ttf")

# ----------------------------------------------------------------------------- discovery
def prettify(stem):
    """Default label from a filename: drop a leading number and a trailing _v### version, separators -> spaces."""
    s = re.sub(r"^\d+[_\-\s]+", "", stem)
    s = re.sub(r"[_\-\s]v\d+$", "", s, flags=re.I)
    s = re.sub(r"[_\-]+", " ", s).strip()
    return s[:1].upper() + s[1:] if s.islower() or s.isupper() else s

def natural(s):
    """Sort key for natural ordering (stage_2 before stage_10)."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(s))]

def probe(path):
    """ffprobe a video: returns dict(w, h, dur seconds, audio bool, fps as an exact fraction string, fps_val float),
    or None if it has no video stream."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,width,height,r_frame_rate,avg_frame_rate:format=duration",
                        "-of", "json", str(path)], capture_output=True, text=True)
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    a = any(s.get("codec_type") == "audio" for s in d.get("streams", []))
    if not v: return None
    fps = v.get("r_frame_rate", "0/0")
    if fps in ("0/0", "0/1"): fps = v.get("avg_frame_rate", "30/1")       # fall back if the container has no r_frame_rate
    num, den = (fps.split("/") + ["1"])[:2]
    fps_val = float(num) / float(den or 1) if float(den or 1) else 30.0
    return dict(w=v["width"], h=v["height"], dur=float(d["format"].get("duration", 0)), audio=a, fps=fps, fps_val=fps_val)

def norm_key(s):
    """Normalize a name for labels.json matching: lowercase, and treat _ - and spaces as the same separator."""
    return re.sub(r"[_\-\s]+", "_", s.strip().lower())

def strip_version(s):
    """Drop a trailing version tag like _v002 from a normalized name."""
    return re.sub(r"_v\d+$", "", s)

class LabelMap:
    """labels.json lookup that forgives typos in separators, case, and version numbers.
    Match order for each video (by filename without extension):
      1. exact after normalizing (SHOT001-passes-preview-ao-v002 == SHOT001_passes_preview-ao_v002)
      2. same name ignoring the _vNNN version
      3. the key (version ignored) appears inside exactly one video name, e.g. 'viewport-solid-wire'.
    Tracks which keys were used so unmatched keys can be reported."""
    def __init__(self, raw):
        self.raw = raw
        self.keys = {k: norm_key(k) for k in raw}
        self.used = set()

    def find_key(self, stem):
        """Return the labels.json KEY that applies to a video stem (or None), marking it as used."""
        n = norm_key(stem)
        for k, nk in self.keys.items():                       # 1. exact (normalized)
            if nk == n: self.used.add(k); return k
        for k, nk in self.keys.items():                       # 2. ignoring version
            if strip_version(nk) == strip_version(n): self.used.add(k); return k
        hits = [k for k, nk in self.keys.items() if strip_version(nk) in strip_version(n)]
        if len(hits) == 1: self.used.add(hits[0]); return hits[0]   # 3. unique substring
        return None

    def get(self, stem):
        """Return the override label for a video stem, or None."""
        k = self.find_key(stem)
        return None if k is None else self.raw[k]

    def report(self, src, verbose=False):
        """Print how many labels.json entries matched the videos given. labels.json is shared between shots, so entries
        for other shots legitimately stay unmatched; --verbose lists them."""
        miss = [k for k in self.raw if k not in self.used]
        print(f"labels.json ({src}): {len(self.used)} of {len(self.raw)} entries used" + (f"; unused: {', '.join(miss)}" if miss and verbose else ""))

def is_video(p):
    """True for a visible video file (skips macOS '._' AppleDouble files and anything hidden)."""
    return p.is_file() and p.suffix.lower() in VIDEO_EXT and not p.name.startswith(".")

def gather_inputs(inputs, labels_arg, out_dir, verbose=False):
    """Turn the command-line inputs into (final, pool), each item a dict with path, label, and probed info.
      * ONE directory: DIR/<subfolder starting with 'final'>/ holds the final; every other video anywhere under
        DIR (not hidden, not in the final folder, not in the output folder) is the pool.
      * TWO OR MORE files: the first is the final, the rest are the pool, in the order given.
    Labels come from labels.json (--labels PATH, else the one next to this script), else the prettified filename.
    Warns on non-16:9 videos and duplicate labels; exits with a clear message on bad input."""
    paths = [Path(p).expanduser() for p in inputs]
    for p in paths:
        if not p.exists(): sys.exit(f"Not found: {p}")
    out_res = Path(out_dir).resolve()
    if len(paths) == 1 and paths[0].is_dir():
        root = paths[0]
        fdirs = sorted((d for d in root.iterdir() if d.is_dir() and d.name.lower().startswith("final") and not d.name.startswith(".")), key=natural)
        if not fdirs: sys.exit(f"No 'final' subfolder in {root}. Put the final video in {root}/final/ or pass the files directly (final first).")
        fdir = next((d for d in fdirs if d.name.lower() == "final"), fdirs[0])
        if len(fdirs) > 1: print(f"WARN: several final folders {[d.name for d in fdirs]}; using '{fdir.name}'")
        fv = sorted((f for f in fdir.rglob("*") if is_video(f)), key=natural)
        if not fv: sys.exit(f"No video found in {fdir}")
        if len(fv) > 1:
            fv.sort(key=lambda f: f.stat().st_mtime, reverse=True)
            print(f"WARN: {len(fv)} videos in {fdir.name}; using newest: {fv[0].name}")
        final_path = fv[0]
        fdir_res = fdir.resolve()
        rest = []
        for f in sorted(root.rglob("*"), key=natural):
            r = f.resolve()
            if not is_video(f) or fdir_res in r.parents or out_res in r.parents: continue
            if any(part.startswith(".") for part in f.relative_to(root).parts): continue   # hidden folders/files
            rest.append(f)
    elif len(paths) >= 2 and all(p.is_file() for p in paths):
        final_path, rest = paths[0], paths[1:]
    else:
        sys.exit("Give me either ONE directory (with a 'final' subfolder) or TWO+ video files with the final FIRST.")
    seen, pool_paths = {final_path.resolve()}, []
    for f in rest:                                    # drop duplicates and the final itself
        if f.resolve() not in seen: seen.add(f.resolve()); pool_paths.append(f)
    if not pool_paths: sys.exit("No videos besides the final were found, so there is nothing to compare against.")

    lj = Path(labels_arg).expanduser() if labels_arg else SCRIPT_DIR / "labels.json"
    if lj.exists(): overrides = LabelMap(json.loads(lj.read_text()))
    elif labels_arg: sys.exit(f"--labels file not found: {lj}")
    else: overrides = LabelMap({}); print(f"WARN: no labels.json next to the script ({SCRIPT_DIR}); using filenames as labels")
    final = dict(path=final_path, label=overrides.get(final_path.stem) or "Final")
    pool = [dict(path=f, label=overrides.get(f.stem) or prettify(f.stem)) for f in pool_paths]
    for item in [final] + pool:                       # probe every video, flag non-16:9
        info = probe(item["path"])
        if not info: sys.exit(f"Cannot read video: {item['path']}")
        item.update(info)
        if abs(info["w"] / info["h"] - 16 / 9) > 0.02:
            print(f"WARN: {item['path'].name} is {info['w']}x{info['h']}, not 16:9 (will be letterboxed into a 16:9 slot)")
    if lj.exists(): overrides.report(lj, verbose)
    labels = [i["label"] for i in [final] + pool]
    for l in set(labels):
        if labels.count(l) > 1: print(f"WARN: duplicate label '{l}' - add labels.json overrides")
    return final, pool

# ----------------------------------------------------------------------------- layout
def even(n):
    """Round down to an even integer (H.264 yuv420p needs even dimensions)."""
    return int(n) // 2 * 2

def layout(kind, final_pos, band):
    """Compute where each strip + frame goes. Returns slots top->bottom: dicts with strip_y, frame (x,y,w,h). Labels sit in the strip directly above each frame.
    kind '3up' -> final is slot 1 (middle). kind '2up' -> final_pos 'top' (slot 0) or 'bottom' (slot 1)."""
    top, bot = band                      # strictest vertical safe band
    if kind == "3up":
        # FULL-WIDTH 3-up: three 1080x608 frames stacked (1824px) and centered. There is no room for label strips
        # (and the labels could not all fit in the safe band at 608px spacing), so labels sit ON each frame's top edge.
        y0 = (H - 3 * 608) // 2
        return [dict(overlay=True, strip_y=None, x=0, y=y0 + i * 608, w=W, h=608) for i in range(3)]
    n = 2
    # label of last slot must end by `bot`; first strip starts at `top`  =>  (n-1)*pitch + STRIP_H <= bot-top
    pitch = ((bot - top) - STRIP_H) / (n - 1)
    fh = even(pitch - STRIP_H - GAP_AFTER)
    fw = even(fh * 16 / 9)
    if fw >= W: fw, fh = W, 608   # full width (1080x608 = 16:9 within 0.1%)
    pitch = STRIP_H + fh + GAP_AFTER
    slots = []
    for i in range(n):
        sy = top + i * pitch
        slots.append(dict(strip_y=sy, x=(W - fw) // 2, y=sy + STRIP_H, w=fw, h=fh))
    return slots

# ----------------------------------------------------------------------------- labels + check
def render_base(slots, texts, font_path, out_png):
    """Draw the black 1080x1920 base image with every label centered in its strip and save it to out_png.
    The videos are overlaid on this image later. Returns one padded text-ink box per label (for the zone check)."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(img)
    boxes = []
    font = load_font(FONT_PX, font_path)
    if slots[0].get("overlay"):
        # 3-up: base stays black; labels go on a separate transparent layer drawn ON TOP of the videos,
        # each in a rounded black pill (70% opaque) at the top-center of its frame. The pill box is what gets zone-checked.
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        for s, t in zip(slots, texts):
            tl, tt, tr, tb = ld.textbbox((0, 0), t, font=font, anchor="lt")
            pw, ph = (tr - tl) + 2 * PILL_PAD_X, STRIP_H   # pill: text width + padding, STRIP_H tall
            px, py = (W - pw) // 2, s["y"] + PILL_TOP
            ld.rounded_rectangle((px, py, px + pw, py + ph), radius=ph // 2, fill=(0, 0, 0, int(255 * PILL_ALPHA)))
            ld.text((W // 2, py + ph // 2), t, font=font, fill=TEXT + (255,), anchor="mm")
            boxes.append((px, py, px + pw, py + ph))
        img.save(out_png); lay.save(Path(out_png).with_suffix(".lbl.png"))
        return boxes
    for s, t in zip(slots, texts):
        cx, cy = W // 2, s["strip_y"] + STRIP_H // 2
        dr.text((cx, cy), t, font=font, fill=TEXT, anchor="mm")
        l, tp, r, b = dr.textbbox((cx, cy), t, font=font, anchor="mm")
        boxes.append((l - INK_PAD, tp - INK_PAD, r + INK_PAD, b + INK_PAD))
    img.save(out_png)
    return boxes

def check_boxes(boxes, texts):
    """Run every label box through zone_hits() against all platforms; return human-readable problem strings."""
    zones, problems = all_zones(), []
    for b, t in zip(boxes, texts):
        for z in zone_hits(b, zones):
            problems.append(f"'{t}' ink box {tuple(int(v) for v in b)} hits {z['short']} {z['level'].upper()}: {z['name']}")
    return problems

def a11y_report():
    """Check label size (CSS px on a 390px phone) and contrast against WCAG; returns (css_px, ratio, problems)."""
    css_px = FONT_PX * PHONE_CSS_W / W
    ratio = contrast(TEXT, BG)
    # 3-up labels sit on video: worst case is a pure-white pixel under the 70% black pill
    worst_bg = tuple(round(255 * (1 - PILL_ALPHA)) for _ in range(3))
    ratio = min(ratio, contrast(TEXT, worst_bg))
    probs = []
    if css_px < MIN_BOLD_CSS_PX: probs.append(f"text {css_px:.1f} CSS px on a {PHONE_CSS_W}px phone < {MIN_BOLD_CSS_PX}")
    if ratio < MIN_CONTRAST: probs.append(f"contrast {ratio:.1f}:1 < {MIN_CONTRAST}:1")
    return css_px, ratio, probs

# ----------------------------------------------------------------------------- jobs
def slug(s):
    """Filesystem-safe version of a label for output filenames."""
    return _slug(s)

def _slug(s): return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-")

def build_jobs(final, pool):
    """Enumerate every video to make: 3-up = ordered (top,bottom) pairs with final in the middle;
    2-up = final on top with each pool item below, and final on the bottom with each pool item above."""
    jobs = []
    for a, b in itertools.permutations(pool, 2):
        jobs.append(dict(kind="3up", items=[a, final, b], name=f"3up__{slug(a['label'])}__FINAL__{slug(b['label'])}"))
    for p in pool:
        jobs.append(dict(kind="2up", items=[final, p], name=f"2up__FINAL-top__{slug(p['label'])}"))
        jobs.append(dict(kind="2up", items=[p, final], name=f"2up__FINAL-bottom__{slug(p['label'])}"))
    return jobs

def ffmpeg_cmd(job, final, slots, base_png, out, fps, dur, draft=False):
    """Build the ffmpeg command for one job: base image + each video scaled into its slot, overlaid in order.
    Short clips hold their last frame; longer ones are trimmed to the final's length; audio comes from the final.
    Frame rate: `fps` is the final's exact rate (a fraction like 30000/1001 is fine); other clips are converted by
    dropping/duplicating frames. Encode: H.264 high profile, CRF 14, preset slow, bt709 (--draft: CRF 18 veryfast)."""
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", str(base_png)]
    for it in job["items"]: cmd += ["-i", str(it["path"])]
    lbl = slots[0].get("overlay")        # 3-up: transparent label layer goes on top of the videos
    if lbl: cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", str(Path(base_png).with_suffix(".lbl.png"))]
    fc, last = [], "0:v"   # filter chain; "0:v" is the base image, each overlay feeds the next
    for i, (it, s) in enumerate(zip(job["items"], slots)):
        fc.append(f"[{i+1}:v]fps={fps},scale={s['w']}:{s['h']}:force_original_aspect_ratio=decrease:flags=lanczos,"
                  f"pad={s['w']}:{s['h']}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,tpad=stop_mode=clone:stop_duration={dur:.3f},"
                  f"trim=duration={dur:.3f},setpts=PTS-STARTPTS[f{i}]")
        fc.append(f"[{last}][f{i}]overlay={s['x']}:{s['y']}:shortest=0[o{i}]")
        last = f"o{i}"
    if lbl:
        fc.append(f"[{last}][{len(job['items']) + 1}:v]overlay=0:0:shortest=0[olbl]"); last = "olbl"
    fc.append(f"[{last}]format=yuv420p[vout]")
    cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]"]
    fi = job["items"].index(final) + 1
    if final["audio"]: cmd += ["-map", f"{fi}:a:0", "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-t", f"{dur:.3f}", "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast" if draft else "slow", "-crf", "18" if draft else "14",
            "-profile:v", "high", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-movflags", "+faststart", str(out)]
    return cmd

def ensure_ffmpeg():
    """Make sure ffmpeg and ffprobe are available: use the ones on PATH, otherwise fall back to the copy shipped by
    the optional static-ffmpeg package (pip install static-ffmpeg; downloads about 40 MB on first use)."""
    if shutil.which("ffmpeg") and shutil.which("ffprobe"): return
    try:
        import static_ffmpeg
        print("ffmpeg not found on PATH; using the copy from static-ffmpeg (first run downloads about 40 MB)...")
        static_ffmpeg.add_paths()
    except ImportError:
        sys.exit("ffmpeg/ffprobe not found. Install ffmpeg (macOS: brew install ffmpeg) or run: pip3 install static-ffmpeg")
    except Exception as e:
        sys.exit(f"static-ffmpeg could not download ffmpeg ({e}). Check your connection or install ffmpeg yourself.")
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")): sys.exit("ffmpeg still not found after using static-ffmpeg.")

def main():
    """CLI entry: discover videos, print the plan, run layout + safe-zone + accessibility checks, then render."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", metavar="INPUT", help="ONE directory (with a 'final' subfolder) OR video files, FINAL FIRST")
    ap.add_argument("-o", "--out", default=None, help=f"output folder (default: {OUT_DIR_NAME}/ next to the directory or the final file)")
    ap.add_argument("--labels", default=None, help="labels.json to use instead of the one next to the script")
    ap.add_argument("--draft", action="store_true", help="fast preview encode (CRF 18, veryfast) instead of the CRF 14 slow master")
    ap.add_argument("--verbose", action="store_true", help="also list labels.json entries that matched no video")
    ap.add_argument("--only", choices=["3up", "2up"]); ap.add_argument("--match", help="only jobs whose name contains this text")
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--overwrite", action="store_true"); ap.add_argument("--force", action="store_true", help="render 2-up videos even if a label fails the safe-zone check")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--fps", type=float, default=None, help="force an output frame rate (default: the final's own rate)")
    ap.add_argument("--font"); a = ap.parse_args()
    ensure_ffmpeg()
    first = Path(a.inputs[0]).expanduser()
    out_dir = Path(a.out).expanduser() if a.out else ((first if first.is_dir() else first.parent) / OUT_DIR_NAME)
    work = out_dir / ".work"
    final, pool = gather_inputs(a.inputs, a.labels, out_dir, a.verbose)
    fps = a.fps if a.fps else final["fps"]            # exact fraction string from the final unless --fps given
    band = strict_vertical_band()
    css, ratio, ap_probs = a11y_report()
    print(f"Final: {final['path'].name} -> '{final['label']}' ({final['w']}x{final['h']}, {final['fps_val']:.3f}fps, {final['dur']:.2f}s)")
    print(f"Pool ({len(pool)}):")
    for p in pool:
        note = "" if abs(p["fps_val"] - final["fps_val"]) < 0.01 else f"  [{p['fps_val']:.3f}fps -> converted to {final['fps_val']:.3f}]"
        if p["dur"] < final["dur"] - 0.05: note += f"  [{p['dur']:.2f}s < final: holds last frame]"
        elif p["dur"] > final["dur"] + 0.05: note += f"  [{p['dur']:.2f}s > final: trimmed]"
        print(f"  {p['path'].name} -> '{p['label']}'{note}")
    print(f"Strictest vertical safe band (all platforms, blocked+caution): y {band[0]}..{band[1]} ({band[1]-band[0]}px)")
    print(f"Labels: {FONT_PX}px bold = {css:.1f} CSS px on a {PHONE_CSS_W}px phone, contrast {ratio:.1f}:1 -> {'OK' if not ap_probs else 'FAIL ' + '; '.join(ap_probs)}")
    for k in ("3up", "2up"):
        s = layout(k, None, band)[0]
        print(f"  {k} frame size: {s['w']}x{s['h']}")
    jobs = [j for j in build_jobs(final, pool) if (not a.only or j["kind"] == a.only) and (not a.match or a.match.lower() in j["name"].lower())]
    print(f"{len(jobs)} videos ({sum(j['kind']=='3up' for j in jobs)} three-up, {sum(j['kind']=='2up' for j in jobs)} two-up)")
    ready, failed = [], []   # jobs that pass / fail the safe-zone check
    work.mkdir(parents=True, exist_ok=True)
    for j in jobs:
        j["slots"] = layout(j["kind"], None, band)
        texts = [it["label"] for it in j["items"]]
        j["base"] = work / f"{j['name']}.png"
        boxes = render_base(j["slots"], texts, a.font, j["base"])
        probs = check_boxes(boxes, texts)
        j["probs"] = probs
        # 3-up full-width labels are known to leave the safe band (accepted layout): warn but still render.
        (failed if probs and j["kind"] != "3up" else ready).append(j)
    for j in failed:
        print(f"SAFE-ZONE FAIL {j['name']}:"); [print("   ", p) for p in j["probs"]]
    three = [j for j in jobs if j["kind"] == "3up"]
    if three:
        # same slot positions in every 3-up, so report once per slot instead of once per video
        zs = all_zones()
        bx = [render_base(three[0]["slots"], ["Label"] * 3, a.font, work / "_probe.png")][0]
        for i, b in enumerate(bx):
            hit = sorted({f"{z['short']} {z['name']}" for z in zone_hits(b, zs)})
            print(f"NOTE 3-up {['top','middle','bottom'][i]} label (pill y {b[1]}-{b[3]}): " + ("inside all safe zones" if not hit else "OVERLAPS " + "; ".join(hit)))
    print(f"Safe-zone check: {len(ready)} OK/accepted, {len(failed)} fail across YT/TT/IG")
    if ap_probs: sys.exit("Accessibility check failed")
    if a.check_only or a.dry_run:
        for j in jobs: print(("  " if j in ready else "! ") + j["name"])
        return
    todo = ready + (failed if a.force else [])
    def run(j):
        """Render one job (skips existing output unless --overwrite); returns a status line."""
        sub = out_dir / j["kind"]; sub.mkdir(parents=True, exist_ok=True)
        out = sub / f"{j['name']}.mp4"
        if out.exists() and not a.overwrite: return f"skip  {out.name}"
        r = subprocess.run(ffmpeg_cmd(j, final, j["slots"], j["base"], out, fps, final["dur"], a.draft), capture_output=True, text=True)
        return (f"ok    {out.name}" if r.returncode == 0 else f"ERROR {out.name}\n{r.stderr[-600:]}")
    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        for msg in ex.map(run, todo): print(msg)
    print(f"Done -> {out_dir}")

if __name__ == "__main__":
    main()
