#!/usr/bin/env python3
"""
tiktok_text_videos.py
=====================
Turn b-roll clips into TikTok-style text videos (1080x1920, 5.1 s, no audio).

For every input video the script will:
  1. find the most stable 5.1 s window (camera-motion analysis, scene cuts penalised)
  2. trim to that window and crop/scale it to vertical 9:16
  3. auto-stabilize it (ffmpeg "vidstab" if installed, otherwise an OpenCV fallback)
  4. strip the audio
  5. burn in text taken from the FILE NAME, in two styles:
        - white text with a black outline        ("white-outline")
        - black text on a white rounded block      ("black-on-white")
  6. keep the text inside TikTok's safe zone so the app's buttons don't cover it

Output files (one pair per clip, per position):
    <out>/<name>__white-outline__<position>.mp4
    <out>/<name>__black-on-white__<position>.mp4

Pipeline overview (which function does what)
--------------------------------------------
    main()
      -> collect_inputs()        list the videos to process (one file or a folder)
      -> process()               runs the steps below for each video
           -> probe()                 read width/height/fps/duration with ffprobe
           -> text_from_filename()    decide what text goes on screen
           -> best_window_start()     pick the steadiest 5.1 s
                -> motion_scores()        per-frame "how unstable is the camera" score
           -> prepare_clip()          trim + fit to 9:16 + stabilize + no audio (cached)
                -> stabilize_vidstab() or stabilize_opencv()
           -> render_overlay()        draw the text onto a transparent 1080x1920 PNG
                -> layout()               choose font size + line breaks that fit
                     -> balanced_wrap()   even-length line breaks
                          -> wrap_lines() greedy word wrap
           -> burn_text()             ffmpeg overlays the PNG on the clip -> final mp4

See README.md for installation and the full list of command-line options.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2                      # OpenCV: reads video frames, tracks motion
import numpy as np              # numeric arrays for the motion maths
from PIL import Image, ImageDraw, ImageFont   # Pillow: draws the text overlay


# ============================================================================
# SETTINGS  (the constants you are most likely to want to tweak)
# ============================================================================

# Output canvas: TikTok's vertical format.
W, H = 1080, 1920

# Output frame rate and length. 5.1 s at 30 fps is exactly 153 frames.
FPS = 30
DURATION = 5.1
N_FRAMES = round(DURATION * FPS)  # 153

# File extensions treated as videos when you point the script at a folder.
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm"}

# "Safe zones": pixels to keep clear on the 1080x1920 canvas so TikTok's own
# interface (username, caption, buttons) doesn't cover the text. Numbers come
# from the project's vertical-safe-zone doc.
#   strict  = TikTok's ad-safe area (recommended: safe for organic posts AND ads)
#   organic = only what the app UI covers on a normal post (more room, less safe)
#   off     = no restriction
SAFE_ZONES = {
    "strict": dict(top=240, bottom=660, left=120, right=120),
    "organic": dict(top=160, bottom=480, left=120, right=120),
    "off": dict(top=0, bottom=0, left=0, right=0),
}

# Where the vertical CENTRE of the text block is aimed for each position.
# top = middle of the top third, center = middle of the screen,
# lower = middle of the bottom third. The block is then pushed back inside the
# safe zone if it would stick out (so "lower" ends up just above the bottom
# safe margin rather than in the very bottom third).
POSITION_CENTER_Y = {"top": H // 6, "center": H // 2, "lower": H * 5 // 6}

# Bold fonts to try, in order, when --font isn't given (Mac, Windows, Linux).
FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",             # macOS
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "C:/Windows/Fonts/arialbd.ttf",                                   # Windows
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",   # Linux
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]

# Largest font size (in pixels, on the 1080-wide canvas) the text may use for each
# --text-size choice. The script still shrinks the text further if it won't fit
# the safe zone, so these are ceilings, not exact sizes. "large" is the default.
TEXT_SIZES = {"large": 112, "medium": 84, "small": 64}
MIN_FONT_SIZE = 36        # never go smaller than this (unreadable on a phone)

# black-on-white style: a line whose white strip is at least this fraction of the
# widest line's strip is stretched to the full block width, so nearly-equal lines
# form one clean straight edge. Only clearly shorter lines (like a short last
# line) keep their own, narrower step. 1.0 = every line keeps its own width;
# 0.0 = a plain rectangle behind everything.
LABEL_MERGE = 0.80

# The two text styles. The value is the word used in the output file name.
STYLES = {
    "white-outline": "white-outline",
    "black-on-white": "black-on-white",
}

# ffmpeg video-encoding options used for every intermediate/cached clip.
# libx264 + yuv420p plays everywhere; crf 17 is visually lossless-ish;
# "-an" removes the audio track.
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
       "-movflags", "+faststart", "-an"]


# ============================================================================
# SMALL HELPERS
# ============================================================================
def run(cmd, cwd=None):
    """Run a command-line program and wait for it to finish.

    `cmd` is a list like ["ffmpeg", "-i", ...]. If the program exits with an
    error, raise RuntimeError that includes the last part of its error output,
    so the failure message tells you what ffmpeg complained about.
    Returns the finished process (its .stdout holds the program's output).
    """
    r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(map(str, cmd))}\n{r.stderr[-2000:]}")
    return r


def ensure_ffmpeg():
    """Make sure `ffmpeg` and `ffprobe` can be found, using static-ffmpeg if needed.

    If both programs are already on your PATH (for example from Homebrew),
    nothing happens. Otherwise, if the optional `static-ffmpeg` Python package
    is installed (`pip install static-ffmpeg`), ask it to add its own copies
    to PATH for this run. The first time, it downloads them (about 40 MB).
    This lets you run the script without Homebrew or admin rights.
    """
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return
    try:
        import static_ffmpeg
    except ImportError:
        return          # not installed: need_tool() will print the install help
    print("ffmpeg not found on PATH; using the copy from static-ffmpeg "
          "(first run downloads it, please wait)...")
    try:
        static_ffmpeg.add_paths()
    except Exception as e:   # e.g. no internet connection during the first-run download
        sys.exit(f"ERROR: static-ffmpeg could not download ffmpeg ({e}).\n"
                 "Check your internet connection and try again, or install ffmpeg another way (see README).")


def need_tool(name):
    """Stop the script with a friendly message if `name` (e.g. ffmpeg) isn't installed."""
    if shutil.which(name) is None:
        sys.exit(f"ERROR: '{name}' not found. Install ffmpeg with `brew install ffmpeg`, "
                 "or without Homebrew run `pip install static-ffmpeg` (see README).")


def has_vidstab():
    """Return True if this ffmpeg build includes the 'vidstab' stabilization filters.

    vidstab gives better stabilization than the OpenCV fallback in this file,
    but not every ffmpeg build ships with it.
    """
    r = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, text=True)
    return "vidstabdetect" in r.stdout


def probe(path):
    """Read basic facts about a video using ffprobe.

    Returns a dict: width, height (pixels), fps (frames per second) and
    duration (seconds).
    """
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height,r_frame_rate,nb_frames:format=duration",
             "-of", "json", str(path)])
    d = json.loads(r.stdout)
    s = d["streams"][0]
    # ffprobe reports frame rate as a fraction such as "30000/1001" (29.97 fps).
    num, den = s["r_frame_rate"].split("/")
    fps = float(num) / float(den) if float(den) else 30.0
    dur = float(d["format"].get("duration") or 0)
    return dict(width=int(s["width"]), height=int(s["height"]), fps=fps, duration=dur)


def text_from_filename(path, override=None):
    """Work out the on-screen text for a video.

    Normally the text IS the file name (without the extension), e.g.
    "This is your sign to stop doing the most.mp4" -> "This is your sign to stop doing the most".
    Tidy-ups:
      * a trailing " (1)" added by the operating system to duplicate files is removed
      * if the name has no spaces but has underscores (My_text_here), the
        underscores become spaces
    If `override` is given (the --text option), that text is used instead.
    """
    if override:
        return override.strip()
    stem = Path(path).stem
    stem = re.sub(r"\s*\(\d+\)$", "", stem)          # "clip (1)" -> "clip"
    if " " not in stem and "_" in stem:
        stem = stem.replace("_", " ")
    return re.sub(r"\s+", " ", stem).strip()          # collapse repeated spaces


def find_font(user_font=None):
    """Return the path of a usable bold font.

    Uses the --font path if you gave one, otherwise the first file from
    FONT_CANDIDATES that exists on this computer. Exits with a message if none.
    """
    for p in ([user_font] if user_font else []) + FONT_CANDIDATES:
        if p and Path(p).exists():
            return p
    sys.exit("ERROR: no bold font found. Pass one with --font /path/to/font.ttf")


# ============================================================================
# STEP 1: FIND THE MOST STABLE 5.1 SECOND WINDOW
# ============================================================================
def _hist(bgr):
    """Colour histogram of a frame (hue x saturation), normalised to sum to 1.

    Used only for scene-cut detection: two frames from the same shot have
    similar colour histograms even if the camera shakes, whereas a hard cut to
    a different shot changes the histogram a lot.
    """
    h = cv2.calcHist([cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)], [0, 1], None, [16, 8],
                     [0, 180, 0, 256])
    return cv2.normalize(h, h, 1, 0, cv2.NORM_L1)


def motion_scores(path, analysis_width=320):
    """Score every frame of a video for how unstable the camera is.

    Returns (scores, fps). `scores` has one number per frame; LOWER = steadier.
    The score for a frame is built from three things:
      * motion  - how far the camera moved since the previous frame
                  (sideways/up-down shift plus a little for rotation)
      * jerk    - how much that motion CHANGED (shaky = jerky; a smooth slow
                  pan has motion but low jerk, so it is not punished much)
      * cut     - a big penalty if the picture jumps to a different shot,
                  so a window never contains a scene change

    How camera motion is measured: pick easy-to-follow corner points in the
    previous frame, find where they moved to in this frame (Lucas-Kanade
    optical flow), then fit one overall shift+rotation to all those points.
    Frames are shrunk to `analysis_width` pixels wide first, which makes this
    fast and hides tiny noise.
    """
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    prev_gray = None
    dx, dy, da, cut = [], [], [], []      # per-frame: x shift, y shift, rotation, cut flag

    while True:
        ok, frame = cap.read()
        if not ok:
            break                           # end of the video

        # Shrink the frame and make a grey copy (optical flow works on grey).
        h, w = frame.shape[:2]
        scale = analysis_width / w
        small = cv2.resize(frame, (analysis_width, int(h * scale)), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

        if prev_gray is None:
            # The very first frame has nothing to compare with.
            dx.append(0.0); dy.append(0.0); da.append(0.0); cut.append(0.0)
        else:
            # --- scene-cut check (colour histogram jump) ---
            hist = _hist(small)
            cut.append(1.0 if cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA) > 0.5
                       else 0.0)

            # --- camera motion since the previous frame ---
            pts = cv2.goodFeaturesToTrack(prev_gray, maxCorners=200, qualityLevel=0.01,
                                          minDistance=8)
            tx = ty = ta = 0.0              # x shift, y shift, rotation (radians)
            if pts is not None and len(pts) >= 8:
                nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_gray, gray, pts, None)
                good = st.flatten() == 1    # points that were successfully tracked
                if good.sum() >= 8:
                    # Fit a single shift+rotate+scale to all tracked points.
                    # `inl` marks which points agreed with that fit.
                    m, inl = cv2.estimateAffinePartial2D(pts[good], nxt[good])
                    if m is not None:
                        tx, ty = m[0, 2], m[1, 2]
                        ta = np.arctan2(m[1, 0], m[0, 0])
                        # If almost no point agrees, tracking collapsed - that
                        # usually means a hard cut the histogram check missed.
                        if inl is not None and inl.mean() < 0.25:
                            cut[-1] = max(cut[-1], 0.5)
            # Store shifts as a fraction of frame width so the score doesn't
            # depend on video resolution.
            dx.append(tx / analysis_width); dy.append(ty / analysis_width); da.append(ta)

        prev_gray = gray
        prev_hist = _hist(small)
    cap.release()

    dx, dy, da, cut = map(np.array, (dx, dy, da, cut))
    n = len(dx)
    if n == 0:
        return np.zeros(0), fps

    mag = np.hypot(dx, dy) + 2.0 * np.abs(da)           # how much the camera moves
    jerk = np.zeros(n)                                    # how much that motion changes
    jerk[1:] = np.hypot(np.diff(dx), np.diff(dy)) + 2.0 * np.abs(np.diff(da))
    score = mag + 2.0 * jerk + 10.0 * cut                 # a cut disqualifies a window
    return score, fps


def best_window_start(path, info, manual_start=None):
    """Return the start time (seconds) of the steadiest DURATION-second window.

    * Clips no longer than 5.1 s: just start at 0.
    * `manual_start` (the --start option): skip the analysis and use that time,
      nudged back if it would run past the end of the clip.
    * Otherwise: slide a 5.1 s window along the whole clip and choose the
      position whose AVERAGE instability score is lowest. A running total
      (cumulative sum) makes checking every possible start instant.
    """
    if info["duration"] <= DURATION + 0.05:
        return 0.0
    if manual_start is not None:
        return max(0.0, min(manual_start, info["duration"] - DURATION))

    score, fps = motion_scores(path)
    win = int(round(DURATION * fps))                    # window length in frames
    if len(score) <= win:
        return 0.0
    c = np.concatenate([[0.0], np.cumsum(score)])       # running totals
    window_mean = (c[win:] - c[:-win]) / win            # mean score for every possible start
    start_frame = int(np.argmin(window_mean))           # the steadiest one
    return start_frame / fps


# ============================================================================
# STEPS 2-4: TRIM, FIT TO 9:16, STABILIZE, REMOVE AUDIO  (result is cached)
# ============================================================================
def fit_filter(info):
    """Return the ffmpeg video-filter string that makes any clip 1080x1920 at 30 fps.

    It scales the clip up until it FILLS the vertical frame, then crops the
    overflow from the centre (so there are no black bars). `info` is accepted
    for future per-clip tweaks but isn't needed today.
    """
    return (f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H},setsar=1")


def stabilize_vidstab(src, dst, tmp):
    """Stabilize with ffmpeg's vidstab filters (two passes).

    Pass 1 (vidstabdetect) watches the clip and writes the camera movement to
    a file called motion.trf inside the temp folder `tmp`.
    Pass 2 (vidstabtransform) reads that file and counter-moves every frame to
    smooth the camera path (smoothing=20 -> averages over ~20 frames each way),
    zooming in just enough (optzoom=1) to hide the moving edges. A light
    sharpen (unsharp) follows because stabilizing softens the picture slightly.
    ffmpeg runs inside `tmp` so the .trf file can be referenced by a plain name
    (avoids problems with special characters in paths).
    """
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
         "-vf", "vidstabdetect=shakiness=6:accuracy=15:result=motion.trf", "-f", "null", "-"],
        cwd=tmp)
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
         "-vf", "vidstabtransform=input=motion.trf:smoothing=20:optzoom=1:zoom=0:interpol=bicubic,"
                "unsharp=5:5:0.6:3:3:0.0",
         *ENC, str(dst)], cwd=tmp)


def stabilize_opencv(src, dst, radius=15, zoom=1.08):
    """Fallback stabilizer used when ffmpeg has no vidstab.

    Idea: measure how the camera moved between each pair of frames, add those
    up to get the camera's path, smooth that path with a moving average, and
    then shift every frame by the DIFFERENCE between the smooth path and the
    real (shaky) path. Finally zoom in a little (`zoom`) so the empty edges
    created by shifting are cropped away.

    radius = how many frames either side are averaged (bigger = smoother).
    The clip is only ~5 s long, so holding all frames in memory is fine.
    """
    # Load every frame into memory.
    cap = cv2.VideoCapture(str(src))
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    cap.release()
    n = len(frames)
    if n < 2:
        raise RuntimeError("Not enough frames to stabilize")

    # Camera movement between each consecutive pair of frames: (x, y, rotation).
    # Same optical-flow technique as motion_scores(), at full resolution.
    transforms = np.zeros((n - 1, 3))
    prev = cv2.cvtColor(frames[0], cv2.COLOR_BGR2GRAY)
    for i in range(1, n):
        cur = cv2.cvtColor(frames[i], cv2.COLOR_BGR2GRAY)
        pts = cv2.goodFeaturesToTrack(prev, 300, 0.01, 20)
        tx = ty = ta = 0.0
        if pts is not None and len(pts) >= 8:
            nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev, cur, pts, None)
            g = st.flatten() == 1
            if g.sum() >= 8:
                m, _ = cv2.estimateAffinePartial2D(pts[g], nxt[g])
                if m is not None:
                    tx, ty, ta = m[0, 2], m[1, 2], np.arctan2(m[1, 0], m[0, 0])
        transforms[i - 1] = (tx, ty, ta)
        prev = cur

    # Camera path = running total of the per-frame movements (frame 0 is the origin).
    traj = np.vstack([np.zeros((1, 3)), np.cumsum(transforms, axis=0)])
    # Smooth the path with a moving average (edges padded by repeating end values).
    pad = np.pad(traj, ((radius, radius), (0, 0)), mode="edge")
    kernel = np.ones(2 * radius + 1) / (2 * radius + 1)
    smooth = np.stack([np.convolve(pad[:, k], kernel, mode="valid") for k in range(3)], axis=1)
    # How far to nudge each frame so the real path matches the smooth one.
    correction = smooth - traj

    # Stream corrected frames straight into ffmpeg (raw video on its stdin),
    # which encodes them with the same settings as the other clips.
    h, w = frames[0].shape[:2]
    p = subprocess.Popen(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo",
         "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", *ENC, str(dst)],
        stdin=subprocess.PIPE)
    for i in range(n):
        tx, ty, ta = correction[i]
        # 2x3 matrix = rotate by `ta`, then shift by (tx, ty).
        m = np.array([[np.cos(ta), -np.sin(ta), tx], [np.sin(ta), np.cos(ta), ty]])
        out = cv2.warpAffine(frames[i], m, (w, h), borderMode=cv2.BORDER_REPLICATE)
        p.stdin.write(_zoom(out, zoom).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg failed while writing stabilized video")


def _zoom(img, z):
    """Zoom an image in by factor `z` around its centre, keeping the same size.

    Crops away the borders; used to hide the blank edges left after the
    stabilizer shifts frames around.
    """
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), 0, z)   # rotate by 0, scale by z
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR)


def prepare_clip(src, cache_path, start, info, use_vidstab, no_stabilize):
    """Produce the stabilized, silent, 1080x1920, exactly-5.1-second base clip.

    Steps: cut 5.1 s starting at `start`, fit it to 9:16, then stabilize
    (vidstab, OpenCV fallback, or neither with --no-stabilize), writing the
    result to `cache_path`. The text styles/positions are added later on top
    of this one file, which is why re-making a video with a different text
    position is fast.
    If the source is shorter than 5.1 s, the last frame is held to fill the time.
    """
    with tempfile.TemporaryDirectory() as tmp:         # scratch space, auto-deleted
        tmp = Path(tmp)
        trimmed = tmp / "trim.mp4"
        vf = fit_filter(info)

        # Too-short clip: freeze the final frame until DURATION is reached.
        short = info["duration"] < DURATION - 0.05
        if short:
            print(f"    ! clip is only {info['duration']:.2f}s; last frame will be held to reach {DURATION}s")
            vf += f",tpad=stop_mode=clone:stop_duration={DURATION}"

        # -ss BEFORE -i seeks to the start time; -frames:v caps the length at 153 frames.
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{start:.3f}",
             "-i", str(src), "-vf", vf, "-frames:v", str(N_FRAMES), *ENC, str(trimmed)])

        if no_stabilize:
            shutil.copy(trimmed, cache_path)
        elif use_vidstab:
            stabilize_vidstab(trimmed, cache_path, tmp)
        else:
            stabilize_opencv(trimmed, cache_path)


# ============================================================================
# STEP 5: THE TEXT OVERLAY
# ============================================================================
def wrap_lines(draw, text, font, max_w, stroke):
    """Greedy word-wrap: fill each line with as many words as fit in `max_w` pixels.

    `draw` is a Pillow drawing context (used to measure text width), `stroke`
    is the outline thickness (it adds width on both sides). A single word wider
    than the line is still placed on its own line rather than dropped.
    Returns a list of line strings.
    """
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        trial = (cur + " " + w_).strip()
        if draw.textlength(trial, font=font) + 2 * stroke <= max_w or not cur:
            cur = trial                  # the word fits: keep adding to this line
        else:
            lines.append(cur)            # line is full: start a new one
            cur = w_
    if cur:
        lines.append(cur)
    return lines


def balanced_wrap(draw, text, font, max_w, stroke):
    """Wrap text so the lines are similar lengths instead of one long + one tiny.

    First do the normal greedy wrap to find the minimum number of lines `n`.
    Then repeatedly narrow the allowed width (binary search, 14 rounds) for as
    long as the text STILL fits in `n` lines. The narrowest width that works
    gives evenly sized lines - the centred, balanced look of TikTok captions.
    """
    lines = wrap_lines(draw, text, font, max_w, stroke)
    n = len(lines)
    lo, hi = max_w * 0.35, max_w
    for _ in range(14):
        mid = (lo + hi) / 2
        if len(wrap_lines(draw, text, font, mid, stroke)) <= n:
            hi = mid                     # still n lines: try even narrower
        else:
            lo = mid                     # too narrow: back off
    return wrap_lines(draw, text, font, hi, stroke)


def layout(text, style, font_path, max_w, max_h, max_size=112):
    """Choose the biggest font size at which the text fits the allowed area.

    Tries sizes from `max_size` px (the --text-size ceiling) down to 36 px
    (in steps of 2). For each size it
    wraps the text and measures the block; the first size whose block fits
    within `max_w` x `max_h` wins. Style-specific spacing:
      * white-outline : an outline `stroke` thickness, tight line spacing
      * black-on-white: horizontal padding either side of each line, and taller
                        lines so the text sits vertically centred in the white block
    Returns a dict describing the layout (font, size, lines, heights, ...).
    """
    probe_img = Image.new("RGBA", (10, 10))       # throwaway canvas just for measuring text
    d = ImageDraw.Draw(probe_img)
    for size in range(max(max_size, MIN_FONT_SIZE), MIN_FONT_SIZE - 1, -2):
        font = ImageFont.truetype(font_path, size)
        if style == "white-outline":
            stroke = max(3, round(size * 0.11))   # outline grows with the font size
            pad_x = 0
            line_h = round(size * 1.14)
            block_pad_y = stroke
        else:  # black-on-white
            stroke = 0
            pad_x = round(size * 0.38)            # space left/right of the words inside the box
            line_h = round(size * 1.42)           # box height per line
            block_pad_y = 0
        lines = balanced_wrap(d, text, font, max_w - 2 * pad_x, stroke)
        height = len(lines) * line_h + 2 * block_pad_y
        widest = max(d.textlength(l, font=font) for l in lines)
        if height <= max_h and widest + 2 * pad_x + 2 * stroke <= max_w + 1:
            break                                  # this size fits - use it
    return dict(font=font, size=size, stroke=stroke, pad_x=pad_x, line_h=line_h,
                lines=lines, height=height, block_pad_y=block_pad_y)


def label_shape_alpha(line_widths, cx, top, line_h, radius):
    """Build ONE connected white shape behind the whole text block (TikTok "label" look).

    Returns a 1080x1920 uint8 array: 255 inside the shape,
    0 outside, with smooth anti-aliased edges.

    How it works, in plain terms:
      1. Stack one rectangle per line (each as wide as its text + padding),
         centred on `cx`, with no gaps between lines. Their union is a
         "stepped" outline - wider and narrower lines make steps.
      2. CLOSING (grow by `radius`, then shrink back) smooths the INNER corners
         where one line meets a wider/narrower neighbour. Tiny steps simply
         disappear, so nearly-equal lines merge into one straight edge.
      3. OPENING (shrink by `radius`, then grow back) rounds the OUTER corners.
    Growing/shrinking by a round amount is done with distance transforms
    (OpenCV), which is fast and gives perfectly round corners. Everything is
    drawn at 3x size and scaled down, which gives smooth (anti-aliased) edges.
    """
    S = 3                                                    # supersampling factor
    margin = int(radius) + 6                                 # blank border so growing never hits the edge
    max_w = max(line_widths)
    x0 = int(round(cx - max_w / 2)) - margin                 # top-left of our working area (full-size px)
    y0 = int(round(top)) - margin
    wc = int(round(max_w)) + 2 * margin                      # working-area size (full-size px)
    hc = int(round(line_h * len(line_widths))) + 2 * margin

    # 1) union of one rectangle per line, drawn at 3x size
    mask = np.zeros((hc * S, wc * S), np.uint8)
    for i, bw in enumerate(line_widths):
        xa = int(round((cx - bw / 2 - x0) * S)); xb = int(round((cx + bw / 2 - x0) * S))
        ya = int(round((top + i * line_h - y0) * S)); yb = int(round((top + (i + 1) * line_h - y0) * S))
        mask[ya:yb, xa:xb] = 255

    r = radius * S

    def grow(m):      # every pixel within r of the shape becomes part of it
        dist_to_shape = cv2.distanceTransform(255 - m, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        return np.where(dist_to_shape <= r, 255, 0).astype(np.uint8)

    def shrink(m):    # keep only pixels more than r away from the outside
        dist_to_outside = cv2.distanceTransform(m, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        return np.where(dist_to_outside > r, 255, 0).astype(np.uint8)

    mask = shrink(grow(mask))                                # closing: smooth inner corners
    mask = grow(shrink(mask))                                # opening: round outer corners
    alpha = cv2.resize(mask, (wc, hc), interpolation=cv2.INTER_AREA)   # back to normal size, smooth edges

    # Copy the working area into a full-canvas array (clipped if it hangs off the canvas).
    full = np.zeros((H, W), np.uint8)
    fx0, fy0 = max(x0, 0), max(y0, 0)
    fx1, fy1 = min(x0 + wc, W), min(y0 + hc, H)
    full[fy0:fy1, fx0:fx1] = alpha[fy0 - y0:fy1 - y0, fx0 - x0:fx1 - x0]
    return full


def render_overlay(text, style, position, safe, font_path, out_png, max_size=112):
    """Draw the text onto a transparent 1080x1920 PNG and save it to `out_png`.

    1. Work out the allowed area from the safe zone (`safe`).
    2. Use layout() to get font size + line breaks (`max_size` = biggest font allowed).
    3. Place the block vertically: aim its centre at the `position` preset
       (top / center / lower), then push it back inside the safe zone if needed.
    4. Draw each line, horizontally centred on the screen:
         white-outline  -> white letters with a black outline
         black-on-white -> ONE white rounded block behind all the lines
                           (see label_shape_alpha), black letters on top
    """
    z = SAFE_ZONES[safe]
    max_w = W - z["left"] - z["right"]                  # widest the text may be
    max_h = min(760, H - z["top"] - z["bottom"])        # tallest the text block may be
    L = layout(text, style, font_path, max_w, max_h, max_size)

    # Vertical placement, clamped so the block stays inside the safe zone.
    cy = POSITION_CENTER_Y[position]
    top = cy - L["height"] // 2
    top = max(z["top"], min(top, H - z["bottom"] - L["height"]))

    cx = W // 2                                         # centred on screen like the reference videos
    font, lh = L["font"], L["line_h"]

    if style == "white-outline":
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))   # fully transparent canvas
        d = ImageDraw.Draw(img)
        y = top + L["block_pad_y"]
        for line in L["lines"]:
            d.text((cx, y + lh / 2), line, font=font, fill=(255, 255, 255, 255),
                   stroke_width=L["stroke"], stroke_fill=(0, 0, 0, 255), anchor="mm")
            y += lh
    else:
        # black-on-white: ONE white shape behind the whole block, then black text on top.
        probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        widths = [probe.textlength(line, font=font) + 2 * L["pad_x"] for line in L["lines"]]
        widest = max(widths)
        widths = [widest if w >= LABEL_MERGE * widest else w for w in widths]   # merge near-equal lines
        alpha = label_shape_alpha(widths, cx, top, lh, radius=L["size"] * 0.30)
        img = Image.new("RGBA", (W, H), (255, 255, 255, 0))      # white everywhere...
        img.putalpha(Image.fromarray(alpha))                     # ...visible only inside the shape
        d = ImageDraw.Draw(img)
        y = top
        for line in L["lines"]:
            d.text((cx, y + lh / 2), line, font=font, fill=(0, 0, 0, 255), anchor="mm")
            y += lh
    img.save(out_png)


def burn_text(clip, overlay_png, out_path):
    """Lay the text PNG over the stabilized clip and write the final video.

    The PNG is looped as a still image for the whole clip (`-loop 1`), laid on
    top at position 0,0 with ffmpeg's `overlay` filter, then the result is
    encoded as H.264 with NO audio, capped at exactly 153 frames (5.1 s).
    """
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-i", str(clip), "-loop", "1", "-framerate", str(FPS), "-i", str(overlay_png),
         "-filter_complex", "[0:v][1:v]overlay=0:0:format=auto,format=yuv420p[v]",
         "-map", "[v]", "-an", "-frames:v", str(N_FRAMES),
         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-movflags", "+faststart",
         str(out_path)])


# ============================================================================
# MAIN PROGRAM
# ============================================================================
def parse_text_size(value):
    """Turn the --text-size value into a maximum font size in pixels.

    Accepts a name from TEXT_SIZES (small / medium / large) or a plain number
    such as "70". Exits with a clear message for anything else.
    """
    if value in TEXT_SIZES:
        return TEXT_SIZES[value]
    try:
        return max(MIN_FONT_SIZE, int(value))
    except ValueError:
        sys.exit(f"ERROR: --text-size must be small, medium, large or a number (got '{value}')")


def collect_inputs(path, recursive):
    """Return the list of video files to process.

    `path` may be a single video file, or a folder (every file with an
    extension in VIDEO_EXTS is used; hidden files starting with "." are
    skipped; `recursive` also searches sub-folders). Exits if the path
    doesn't exist.
    """
    p = Path(path)
    if p.is_file():
        return [p]
    if p.is_dir():
        it = p.rglob("*") if recursive else p.glob("*")
        return sorted(f for f in it if f.suffix.lower() in VIDEO_EXTS and not f.name.startswith("."))
    sys.exit(f"ERROR: '{path}' is not a file or folder")


def process(src, args, font_path, use_vidstab):
    """Make all the output videos for ONE input clip.

    1. Read the clip's details and decide the on-screen text.
    2. Build (or reuse from the cache) the stabilized 5.1 s base clip.
    3. For every requested position and both styles, draw the overlay and
       burn it onto the base clip. Existing outputs are skipped unless --force.
    The cache lives in <out>/.cache so remaking with a new position is fast.
    """
    src = Path(src)
    info = probe(src)
    text = text_from_filename(src, args.text if args.single else None)
    if not text:
        print(f"  - skipped {src.name}: file name gives no text")
        return

    # Absolute paths: ffmpeg is sometimes run from a temp folder, so relative
    # paths would point to the wrong place.
    src = src.resolve()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = out_dir / ".cache"
    cache_dir.mkdir(exist_ok=True)

    # A safe base name for output files: drop punctuation, limit to 80 chars.
    base = re.sub(r"[^\w\- ]+", "", src.stem).strip()[:80] or "video"
    cache = cache_dir / f"{base}.stable.mp4"

    print(f"\n* {src.name}\n    text: \"{text}\"")
    if args.refresh or not cache.exists():
        start = best_window_start(src, info, args.start)
        print(f"    most stable {DURATION}s starts at {start:.2f}s -> trimming + stabilizing")
        prepare_clip(src, cache, start, info, use_vidstab, args.no_stabilize)
    else:
        print("    using cached stabilized clip (use --refresh to redo)")

    with tempfile.TemporaryDirectory() as tmp:
        for position in args.position:
            for style in STYLES:
                out = out_dir / f"{base}__{STYLES[style]}__{position}.mp4"
                if out.exists() and not args.force:
                    print(f"    exists, skipping: {out.name} (use --force to overwrite)")
                    continue
                png = Path(tmp) / f"{style}_{position}.png"
                render_overlay(text, style, position, args.safe_zone, font_path, png, args.max_font)
                burn_text(cache, png, out)
                print(f"    wrote {out.name}")


def main():
    """Command-line entry point: read the options, then process every video.

    In bulk mode one failing clip doesn't stop the rest; failures are listed at
    the end and the program exits with a non-zero status.
    """
    ap = argparse.ArgumentParser(description="Make TikTok text videos from b-roll clips.",
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("Pipeline overview")[0])
    ap.add_argument("input", help="a video file, or a folder of videos (bulk)")
    ap.add_argument("--out", default="tiktok_out", help="output folder (default: ./tiktok_out)")
    ap.add_argument("--position", nargs="+", default=["center"],
                    choices=["center", "top", "lower"],
                    help="where the text goes; give several to make each (default: center)")
    ap.add_argument("--safe-zone", default="strict", choices=list(SAFE_ZONES),
                    help="strict = TikTok ad-safe (default), organic = UI-only, off = none")
    ap.add_argument("--text-size", default="large", metavar="SIZE",
                    help="text size: small, medium or large (default), or a number of pixels "
                         "such as 70. It is the biggest the text may be; long text still shrinks to fit")
    ap.add_argument("--text", help="override the text (single-file mode only)")
    ap.add_argument("--start", type=float, help="skip auto-detection: start at this second")
    ap.add_argument("--no-stabilize", action="store_true", help="trim only, no stabilization")
    ap.add_argument("--force", action="store_true", help="overwrite existing outputs")
    ap.add_argument("--refresh", action="store_true",
                    help="redo stable-window detection + stabilization (ignore cache)")
    ap.add_argument("--recursive", action="store_true", help="look in sub-folders too")
    ap.add_argument("--font", help="path to a .ttf/.otf bold font")
    args = ap.parse_args()

    ensure_ffmpeg()
    need_tool("ffmpeg"); need_tool("ffprobe")
    args.max_font = parse_text_size(args.text_size)
    files = collect_inputs(args.input, args.recursive)
    if not files:
        sys.exit("No videos found.")
    # "single" = the user gave exactly one file (so --text makes sense).
    args.single = len(files) == 1 and Path(args.input).is_file()
    if args.text and not args.single:
        print("note: --text only applies to a single file; using file names instead.")

    font_path = find_font(args.font)
    use_vidstab = has_vidstab()
    print(f"{len(files)} video(s) | stabilizer: {'ffmpeg vidstab' if use_vidstab else 'OpenCV fallback'}"
          f" | safe zone: {args.safe_zone} | positions: {', '.join(args.position)}")

    failed = []
    for f in files:
        try:
            process(f, args, font_path, use_vidstab)
        except Exception as e:  # keep going in bulk mode
            print(f"  ! FAILED {f.name}: {e}")
            failed.append(f.name)
    print(f"\nDone. Output in: {Path(args.out).resolve()}")
    if failed:
        print("Failed:", ", ".join(failed))
        sys.exit(1)


if __name__ == "__main__":
    main()
