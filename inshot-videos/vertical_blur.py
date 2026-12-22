#!/usr/bin/env python3
"""
vertical_blur.py
================
Turn a horizontal (16:9) video into an InShot-style vertical 9:16 video.

The original video sits full-width in the middle of a 1080x1920 frame. The
empty space above and below it is filled with a zoomed-in, heavily blurred,
darkened copy of the same video, so the sharp middle shot stays the focus.

What the output looks like
--------------------------
    +----------------------+   <- blurred, dimmed, zoomed copy of the video
    |   (blurred video)    |
    +----------------------+   <- thin light line + soft shadow
    |                      |
    |   ORIGINAL VIDEO     |   <- sharp, full width (1080 px)
    |                      |
    +----------------------+   <- thin light line + soft shadow
    |   (blurred video)    |
    +----------------------+

Everything is done by ONE ffmpeg command. Python's job is to look at the input
(size, frame rate, audio), work out the layout, and build that command.

Pipeline overview (which function does what)
--------------------------------------------
    main()
      -> parse command-line options
      -> ensure_ffmpeg()          make sure ffmpeg/ffprobe can be found
      -> probe()                  read width/height/fps/audio with ffprobe
           -> even()              round sizes to even numbers (video needs it)
      -> foreground_size()        how big the sharp middle video should be
      -> build_filter()           write the ffmpeg "filter graph" (the recipe)
      -> run ffmpeg               encode the finished MP4

See README.md for installation and the full list of command-line options.
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


# ============================================================================
# SETTINGS  (constants you might want to change)
# ============================================================================

# Output canvas: the standard vertical format for TikTok, Reels and Shorts.
OUT_W, OUT_H = 1080, 1920

# The background is blurred at 1/4 of its final size and then enlarged.
# Blurring a small picture is much faster, and enlarging it afterwards makes
# the blur even smoother. Raise this number for faster (but blockier) results.
BG_DOWNSCALE = 4

# Real-world frame rates. Phone videos often report something like 29.97003 fps;
# we snap those to the nearest standard value so the output frame rate is clean.
STANDARD_FPS = [23.976, 24, 25, 29.97, 30, 48, 50, 59.94, 60]


# ============================================================================
# SMALL HELPERS
# ============================================================================

def die(msg):
    """Print an error message and stop the program with a failure code."""
    sys.exit(f"error: {msg}")


def even(n):
    """Round a number to the nearest EVEN whole number (minimum 2).

    H.264 video (yuv420p) needs even widths, heights and positions, otherwise
    ffmpeg refuses to encode or the colors land on the wrong pixels.
    """
    return max(2, int(round(n / 2)) * 2)


def ensure_ffmpeg():
    """Make sure `ffmpeg` and `ffprobe` can be found; use static-ffmpeg if needed.

    1. If both are already on your PATH (installed normally), do nothing.
    2. Otherwise, if the optional Python package `static-ffmpeg` is installed
       (`pip install static-ffmpeg`), ask it to download its own copies the
       first time and add them to PATH for this run only.
    3. Otherwise, stop with a clear message telling you how to install ffmpeg.
    """
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return  # already installed, nothing to do

    try:
        import static_ffmpeg  # optional dependency, see requirements.txt
    except ImportError:
        die("ffmpeg/ffprobe not found. Install ffmpeg (see README.md), or run "
            "`pip install static-ffmpeg` and try again.")

    print("ffmpeg not found on PATH; using the copy from static-ffmpeg "
          "(the first run downloads about 40 MB)...")
    try:
        static_ffmpeg.add_paths()  # downloads once, then adds to PATH
    except Exception as e:  # network problems, permissions, etc.
        die(f"static-ffmpeg could not download ffmpeg ({e}). "
            "Check your internet connection and try again.")

    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        die("ffmpeg still not found after using static-ffmpeg.")


# ============================================================================
# READING THE INPUT VIDEO
# ============================================================================

def probe(path):
    """Ask ffprobe about the input video and return the facts we need.

    Returns a dict with:
        w, h         picture size AFTER any phone-rotation is applied
        fps          frame rate, snapped to a standard value
        hdr          True if the video is HDR (needs special color handling)
        audio_codec  e.g. "aac", or None if the video has no sound
    """
    cmd = [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_streams", "-show_format", str(path),
    ]
    try:
        info = json.loads(subprocess.check_output(cmd))
    except subprocess.CalledProcessError:
        die(f"ffprobe could not read {path}")

    # Pick the first video stream and the first audio stream (if any).
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    if video is None:
        die("no video stream found in the input file")
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)

    w, h = int(video["width"]), int(video["height"])

    # Phones often store a vertical video as a sideways one plus a "rotate"
    # note. ffmpeg applies that rotation automatically, so we swap width and
    # height here to match what ffmpeg will actually see.
    rotation = 0
    for sd in video.get("side_data_list", []):
        if "rotation" in sd:
            rotation = int(sd["rotation"])
    rotation = rotation or int(video.get("tags", {}).get("rotate", 0))
    if abs(rotation) % 180 == 90:
        w, h = h, w

    # Frame rate is stored as a fraction such as "30000/1001".
    num, _, den = video.get("avg_frame_rate", "0/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 0.0
    if fps <= 0:  # some files only give the other field
        num, _, den = video.get("r_frame_rate", "30/1").partition("/")
        fps = float(num) / float(den or 1)

    # Snap to a standard frame rate if we're within 2% of one.
    nearest = min(STANDARD_FPS, key=lambda f: abs(f - fps))
    if abs(nearest - fps) / nearest < 0.02:
        fps = nearest

    # HDR videos use these "transfer" types; we warn about them in main().
    hdr = video.get("color_transfer") in ("smpte2084", "arib-std-b67")

    return {
        "w": w, "h": h, "fps": fps, "hdr": hdr,
        "audio_codec": audio["codec_name"] if audio else None,
    }


# ============================================================================
# WORKING OUT THE LAYOUT
# ============================================================================

def foreground_size(src_w, src_h):
    """Return (width, height) for the sharp video that sits in the middle.

    Normal case: scale the video so it is exactly 1080 px wide (full width).
    A 16:9 input becomes 1080x608.

    Unusual case: if the video is so tall that, at full width, it would be
    taller than the 1920 px frame (for example an already-vertical video), fit
    it by height instead so nothing is cut off. The blurred background then
    shows on the left and right instead of the top and bottom.
    """
    fw, fh = OUT_W, even(OUT_W * src_h / src_w)
    if fh > OUT_H:
        fh, fw = OUT_H, even(OUT_H * src_w / src_h)
    return fw, fh


def build_filter(fw, fh, a):
    """Build the ffmpeg "filter graph": the step-by-step recipe for the picture.

    Arguments:
        fw, fh   size of the sharp middle video (from foreground_size)
        a        the command-line options (blur, dim, shadow, border, ...)

    How the graph reads (each [name] is a video stream passed between steps):
        [0:v]            the input video
        split            make two copies: [a] for the background, [b] for the middle
        [a] -> [bg]      the blurred, darkened, enlarged background
        [b] -> [fg]      the sharp middle video with thin light edge lines
        overlay          place [fg] on top of [bg], centered
    """
    # Top-left corner of the middle video, so it is centered in the frame.
    # Subtracting "x % 2" keeps the numbers even (see even()).
    fx, fy = (OUT_W - fw) // 2, (OUT_H - fh) // 2
    fx, fy = fx - fx % 2, fy - fy % 2

    # Background is processed at a small size for speed (see BG_DOWNSCALE).
    s = BG_DOWNSCALE
    bw, bh = OUT_W // s, OUT_H // s
    sigma = max(0.5, a.blur / s)   # blur strength, converted to the small size
    keep = 1.0 - a.dim             # brightness kept, e.g. dim 0.4 -> keep 0.6

    # ---- BACKGROUND (small size) ---------------------------------------
    bg = (
        # 1. Zoom the video until it covers the whole small frame, then crop
        #    the overflow. This is the "expanded" look: a close-up of the middle.
        f"scale={bw}:{bh}:force_original_aspect_ratio=increase:flags=bicubic,"
        f"crop={bw}:{bh},"
        # 2. Draw a dark band exactly where the sharp video will sit. The blur
        #    in the next step spreads it outward, which becomes a soft drop
        #    shadow around the middle video.
        f"drawbox=x=0:y={fy // s}:w={bw}:h={fh // s}:color=black@{a.shadow}:t=fill,"
        # 3. Heavy gaussian blur.
        f"gblur=sigma={sigma:.2f}:steps=3,"
        # 4. Slightly reduce color so the background doesn't compete.
        f"eq=saturation={a.saturation},"
        # 5. Darken. Video brightness runs 16 (black) to 235 (white), so we
        #    scale the distance above black rather than the raw value.
        f"lutyuv=y='(val-16)*{keep:.3f}+16',"
        # 6. Enlarge to the full 1080x1920 frame.
        f"scale={OUT_W}:{OUT_H}:flags=bicubic,"
        # 7. Add a tiny amount of moving noise. Smooth dark gradients can show
        #    visible "banding" steps after compression; noise hides them.
        f"noise=alls=3:allf=t+u"
    )

    # ---- FOREGROUND (the sharp middle video) ---------------------------
    # High-quality resize to the final middle-video size.
    fg = f"scale={fw}:{fh}:flags=lanczos+accurate_rnd"
    if a.border > 0:
        t, op = a.border, a.border_opacity
        # Thin semi-transparent white lines along the top and bottom edges.
        edges = [
            f"drawbox=x=0:y=0:w=iw:h={t}:color=white@{op}:t=fill",
            f"drawbox=x=0:y=ih-{t}:w=iw:h={t}:color=white@{op}:t=fill",
        ]
        # Only draw left/right lines if those edges are inside the frame
        # (otherwise they'd just be a line on the very edge of the screen).
        if fw < OUT_W:
            edges += [
                f"drawbox=x=0:y=0:w={t}:h=ih:color=white@{op}:t=fill",
                f"drawbox=x=iw-{t}:y=0:w={t}:h=ih:color=white@{op}:t=fill",
            ]
        fg += "," + ",".join(edges)

    # ---- PUT IT TOGETHER -----------------------------------------------
    return (
        f"[0:v]split=2[a][b];"                          # two copies of the input
        f"[a]{bg}[bg];"                                 # copy 1 -> background
        f"[b]{fg}[fg];"                                 # copy 2 -> sharp middle
        f"[bg][fg]overlay=x={fx}:y={fy},format=yuv420p[v]"  # stack, then pick
        # yuv420p is the pixel format every phone, browser and app can play.
    )


# ============================================================================
# MAIN PROGRAM
# ============================================================================

def main():
    """Read the options, inspect the video, build the ffmpeg command, run it."""
    # ---- Command-line options ----------------------------------------
    p = argparse.ArgumentParser(
        description="Make an InShot-style 9:16 video with a blurred background.")
    p.add_argument("input", type=Path, help="the video to convert")
    p.add_argument("output", type=Path, nargs="?",
                   help="output file (default: <input name>_vertical.mp4)")
    p.add_argument("--blur", type=float, default=40,
                   help="background blur strength in output pixels (default 40)")
    p.add_argument("--dim", type=float, default=0.40,
                   help="how much to darken the background, 0 to 0.9 (default 0.40)")
    p.add_argument("--saturation", type=float, default=0.85,
                   help="background color strength, 1 = unchanged (default 0.85)")
    p.add_argument("--shadow", type=float, default=0.55,
                   help="shadow strength around the middle video, 0 to 1 (default 0.55)")
    p.add_argument("--border", type=int, default=2,
                   help="thin light edge thickness in pixels, 0 turns it off (default 2)")
    p.add_argument("--border-opacity", type=float, default=0.28,
                   help="light edge opacity, 0 to 1 (default 0.28)")
    p.add_argument("--crf", type=int, default=16,
                   help="video quality, lower = better and bigger (default 16)")
    p.add_argument("--preset", default="slow",
                   help="encoding speed vs. size, e.g. veryfast, medium, slow (default slow)")
    p.add_argument("--preview", action="store_true",
                   help="render only the first 5 seconds, to test your settings fast")
    a = p.parse_args()

    # ---- Checks before we start ---------------------------------------
    ensure_ffmpeg()
    if not a.input.is_file():
        die(f"input not found: {a.input}")
    if not 0 <= a.dim <= 0.9:
        die("--dim must be between 0 and 0.9")

    # Default output name: my_clip.mp4 -> my_clip_vertical.mp4 (next to the input).
    out = a.output or a.input.with_name(f"{a.input.stem}_vertical.mp4")
    if out.resolve() == a.input.resolve():
        die("the output file would overwrite the input file")

    # ---- Inspect the input and plan the layout -------------------------
    m = probe(a.input)
    fw, fh = foreground_size(m["w"], m["h"])
    print(f"input  {m['w']}x{m['h']} @ {m['fps']:g} fps")
    print(f"output {OUT_W}x{OUT_H}, sharp middle video {fw}x{fh}")
    if m["hdr"]:
        print("warning: this looks like an HDR video; colors may look washed out "
              "because this script does not tone-map HDR to standard color.")

    # ---- Build the ffmpeg command -------------------------------------
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-stats", "-y",
           "-i", str(a.input)]
    if a.preview:
        cmd += ["-t", "5"]                       # stop after 5 seconds
    cmd += [
        "-filter_complex", build_filter(fw, fh, a),   # the picture recipe
        "-map", "[v]", "-map", "0:a?",           # use our picture + any audio
        "-r", f"{m['fps']:.3f}",                 # keep the source frame rate
        "-c:v", "libx264", "-preset", a.preset, "-crf", str(a.crf),
        "-profile:v", "high", "-pix_fmt", "yuv420p",
        # Tag the video as standard (Rec.709) color so players show it correctly.
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        # A new keyframe about every 2 seconds, which social apps like.
        "-g", str(int(round(m["fps"] * 2))),
    ]
    # Audio: AAC sound is copied untouched (no quality loss). Any other format is
    # converted to AAC. If there's no audio at all, add nothing.
    if m["audio_codec"] == "aac":
        cmd += ["-c:a", "copy"]
    elif m["audio_codec"]:
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    # "faststart" moves the file's index to the front so it starts playing at once.
    cmd += ["-movflags", "+faststart", str(out)]

    # ---- Run it -------------------------------------------------------
    if subprocess.call(cmd) != 0:
        die("ffmpeg failed (see the message above)")
    print(f"done -> {out}")


if __name__ == "__main__":
    main()
