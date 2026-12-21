#!/usr/bin/env python3
"""
make_test_clip.py
=================
Creates a small test video so you can try tiktok_text_videos.py without
hunting for footage. The file is saved as
    test_input/This is your sign to stop doing the most.mp4
(the FILE NAME becomes the on-screen text, so you can rename it).

What the 12-second test clip contains:
    0.0 - 4.0 s   shaky camera       (should be SKIPPED by the script)
    4.0 - 9.5 s   steady, gentle pan (the script should pick a start of ~4.0-4.4 s)
    9.5 - 12 s    hard cut to another scene (a window must not include this)

Run:  python make_test_clip.py
Needs: opencv-python, numpy and ffmpeg (same as the main script).
"""

import subprocess
from pathlib import Path

import cv2
import numpy as np

from tiktok_text_videos import ensure_ffmpeg, need_tool   # shared ffmpeg lookup

W, H, FPS, SECONDS = 1280, 720, 30, 12
OUT = Path("test_input") / "This is your sign to stop doing the most.mp4"


def make_texture(seed):
    """Return a large colourful 'cloudy' image to film as if it were a scene.

    Random noise is blurred at three different sizes and layered, giving
    detail at small, medium and large scales. Good texture is what lets the
    motion tracker (and your eyes) see camera movement.
    """
    rng = np.random.default_rng(seed)
    img = np.zeros((1600, 2600, 3), np.float32)
    for blur, weight in ((6, 1.0), (18, 0.8), (50, 0.6)):
        noise = rng.random((1600, 2600, 3)).astype(np.float32)
        img += weight * cv2.GaussianBlur(noise, (0, 0), blur) * blur ** 0.5
    img = (img - img.min()) / (img.max() - img.min())     # scale to 0..1
    return (img * 255).astype(np.uint8)


def main():
    # Find ffmpeg (falls back to the static-ffmpeg package if Homebrew's isn't installed).
    ensure_ffmpeg()
    need_tool("ffmpeg")
    OUT.parent.mkdir(exist_ok=True)
    scene_a, scene_b = make_texture(1), make_texture(2)

    # Send raw frames straight into ffmpeg, which encodes them as an mp4.
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo",
         "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(OUT)],
        stdin=subprocess.PIPE)

    for i in range(FPS * SECONDS):
        t = i / FPS
        if t < 4:        # handheld shake: a few pixels of wobble at two speeds
            ox = 14 * np.sin(9 * t) + 9 * np.sin(17 * t)
            oy = 10 * np.sin(11 * t) + 6 * np.sin(23 * t)
        else:            # steady
            ox = oy = 0.0
        scene = scene_a if t < 9.5 else scene_b                     # hard cut at 9.5 s
        pan = t * 3 if 4 <= t < 9.5 else 0                           # slow, smooth pan
        x, y = int(600 + ox + pan), int(400 + oy)
        # "Filming" = cutting a 1280x720 window out of the big texture.
        enc.stdin.write(np.ascontiguousarray(scene[y:y + H, x:x + W]).tobytes())

    enc.stdin.close()
    enc.wait()
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
