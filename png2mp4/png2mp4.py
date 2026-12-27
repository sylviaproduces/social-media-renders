#!/usr/bin/env python3
"""Turn a numbered PNG sequence into one or more MP4 files (needs FFmpeg).

Examples:
  python png2mp4.py path/to/frames
  python png2mp4.py path/to/frames --fps 23.976 --make share edit
  python png2mp4.py path/to/frames --fps 60 --make all --overwrite
"""

import argparse
import re
import shutil
import struct
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

DEFAULT_FPS = "24"

# NTSC rates are fractions; typing the rounded number should give the exact one.
NTSC_RATES = {"23.976": "24000/1001", "29.97": "30000/1001", "59.94": "60000/1001"}

PRESETS = {
    "share": {  # plays almost everywhere
        "pix_fmt": "yuv420p",
        "args": ["-profile:v", "high", "-preset", "slow", "-crf", "18"],
    },
    "master": {  # near-lossless, 10-bit 4:4:4, large, limited player support
        "pix_fmt": "yuv444p10le",
        "args": ["-profile:v", "high444", "-preset", "slow", "-crf", "8"],
    },
    "edit": {  # every frame is a keyframe, so timeline scrubbing is smooth
        "pix_fmt": "yuv420p",
        "args": ["-profile:v", "high", "-preset", "medium", "-crf", "12",
                 "-g", "1", "-bf", "0"],
    },
}


class SequenceError(Exception):
    """A problem with the frames or output that stops the run with a readable message."""
    pass


def parse_fps(text):
    """Turn the --fps text into an exact fraction.

    "23.976", "29.97" and "59.94" become their true NTSC fractions
    (e.g. 24000/1001). Rejects anything that isn't a number from above 0 to 240."""
    try:
        rate = Fraction(NTSC_RATES.get(text, text))
    except (ValueError, ZeroDivisionError):
        raise argparse.ArgumentTypeError(f"invalid frame rate: {text!r}")
    if not 0 < rate <= 240:
        raise argparse.ArgumentTypeError("frame rate must be between 0 and 240")
    return rate


def png_info(path):
    """Read a PNG's basic details without any image library.

    Returns (width, height, bit_depth, color_type) from the file header.
    Raises SequenceError if the file isn't a PNG or is cut off at the end."""
    with path.open("rb") as f:
        head = f.read(26)
        size = f.seek(0, 2)
        f.seek(max(size - 12, 0))
        tail = f.read()
    if len(head) < 26 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise SequenceError(f"Not a valid PNG: {path.name}")
    if tail[4:8] != b"IEND":
        raise SequenceError(f"PNG looks truncated or still being written: {path.name}")
    return struct.unpack(">IIBB", head[16:26])


def format_ranges(numbers):
    """Shorten a sorted list of frame numbers for error messages.

    For example, [3, 4, 5, 9] becomes "3-5, 9"."""
    ranges = []
    for n in numbers:
        if ranges and n == ranges[-1][1] + 1:
            ranges[-1][1] = n
        else:
            ranges.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in ranges)


def find_sequence(folder):
    """Find the frames in a folder and check they are safe to encode.

    Stops with SequenceError if there are no PNGs, a name has no number at the
    end, there is more than one sequence, numbers are duplicated or missing,
    padding is inconsistent, a file is damaged, or any frame differs from the
    first in size, bit depth or color type.

    Returns (ffmpeg_pattern, first_number, frame_count, width, height)."""
    # Hidden files are skipped (macOS creates "._name.png" files on some drives).
    files = [p for p in folder.iterdir()
             if p.is_file() and p.suffix.lower() == ".png" and not p.name.startswith(".")]
    if not files:
        raise SequenceError(f"No PNG files in {folder}")

    frames, names = {}, set()
    for path in sorted(files):
        match = re.fullmatch(r"(.*?)([0-9]+)(\.png)", path.name, re.IGNORECASE)
        if not match:
            raise SequenceError(f"No frame number at the end of: {path.name}")
        prefix, digits, ext = match.groups()
        names.add((prefix, ext))
        number = int(digits)
        if number in frames:
            raise SequenceError(f"Two files have frame number {number}: "
                                f"{frames[number][0].name} and {path.name}")
        frames[number] = (path, digits)

    if len(names) > 1:
        found = ", ".join(sorted(f"{p}#{e}" for p, e in names)[:5])
        raise SequenceError(f"More than one sequence in the folder: {found}")

    start, end = min(frames), max(frames)
    if end - start + 1 != len(frames):
        missing = []
        previous = None
        for n in sorted(frames):
            if previous is not None:
                missing.extend(range(previous + 1, min(n, previous + 1001)))
            previous = n
        total = end - start + 1 - len(frames)
        raise SequenceError(f"{total} missing frame(s): {format_ranges(missing[:1000])}")

    padded = {len(d) for _, d in frames.values() if len(d) > 1 and d[0] == "0"}
    width_digits = padded.pop() if padded else 0
    prefix, ext = names.pop()
    for number, (path, digits) in frames.items():
        if digits != str(number).zfill(width_digits):
            raise SequenceError(f"Inconsistent number padding: {path.name}")

    first = png_info(frames[start][0])
    for number in sorted(frames):
        info = png_info(frames[number][0])
        if info != first:
            raise SequenceError(
                f"{frames[number][0].name} differs from the first frame "
                f"(size, bit depth or color type: {info} vs {first})")

    number_format = f"%0{width_digits}d" if width_digits else "%d"
    # A literal % in a folder or file name must be doubled for FFmpeg.
    pattern = (str(folder).replace("%", "%%") + "/" + prefix.replace("%", "%%")
               + number_format + ext)
    return pattern, start, len(frames), first[0], first[1]


def encode(pattern, start, count, fps, preset, output):
    """Run FFmpeg to make one MP4 version of the sequence.

    preset is a key of PRESETS ("share", "master" or "edit"). The video is
    written to a temporary ".partial.mp4" file, its frame count is checked,
    and only then is it renamed to the final output name."""
    settings = PRESETS[preset]
    filters = ",".join([
        # 4:2:0 needs even dimensions: add one black row/column instead of rescaling.
        *(["pad=ceil(iw/2)*2:ceil(ih/2)*2"] if settings["pix_fmt"] == "yuv420p" else []),
        # Convert RGB to YUV with the HD (BT.709) matrix and label it to match.
        "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int",
        f"format={settings['pix_fmt']}",
        "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
    ])
    # Encode to a temporary name so a failed run never leaves a broken final file.
    temp = output.with_name(output.stem + ".partial.mp4")
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-stats", "-y", "-xerror",
        "-f", "image2", "-framerate", str(fps), "-start_number", str(start),
        "-i", pattern,
        "-frames:v", str(count), "-vf", filters,
        "-c:v", "libx264", *settings["args"],
        "-movflags", "+faststart", "-an", str(temp),
    ]
    try:
        subprocess.run(command, check=True)
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
             "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(temp)],
            check=True, capture_output=True, text=True)
        written = int(probe.stdout.strip().rstrip(","))
        if written != count:
            raise SequenceError(f"Expected {count} frames but the video has {written}")
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)


def main():
    """Read the command-line options, check the frames, then make each version.

    This is where the script starts. Errors are shown as short messages."""
    parser = argparse.ArgumentParser(
        description="Turn a numbered PNG sequence into MP4.",
        epilog=__doc__.split("\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="folder containing the PNG frames")
    parser.add_argument("--fps", type=parse_fps, default=parse_fps(DEFAULT_FPS),
                        help=f"frame rate, e.g. 23.976, 30, 60 (default {DEFAULT_FPS})")
    parser.add_argument("--make", nargs="+", choices=[*PRESETS, "all"], default=["share"],
                        help="which version(s) to make (default: share)")
    parser.add_argument("--output-dir", type=Path,
                        help="where to save (default: next to the frames folder)")
    parser.add_argument("--overwrite", action="store_true",
                        help="replace existing MP4 files")
    args = parser.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"Error: {tool} not found. Install FFmpeg and add it to your PATH.")

    folder = args.folder.expanduser().resolve()
    if not folder.is_dir():
        sys.exit(f"Error: not a folder: {folder}")

    presets = list(PRESETS) if "all" in args.make else list(dict.fromkeys(args.make))
    output_dir = (args.output_dir or folder.parent).expanduser().resolve()
    outputs = {p: output_dir / f"{folder.name or 'video'}_{p}.mp4" for p in presets}

    try:
        existing = [o.name for o in outputs.values() if o.exists()]
        if existing and not args.overwrite:
            raise SequenceError(f"Already exists: {', '.join(existing)} "
                                "(use --overwrite to replace)")
        pattern, start, count, width, height = find_sequence(folder)
        output_dir.mkdir(parents=True, exist_ok=True)
        print(f"{count} frames, {width}x{height}, {float(args.fps):.3f} fps, "
              f"{float(count / args.fps):.2f} s")
        for preset, output in outputs.items():
            print(f"\nMaking '{preset}' version...")
            encode(pattern, start, count, args.fps, preset, output)
            print(f"Saved: {output}")
    except (SequenceError, OSError) as error:
        sys.exit(f"Error: {error}")
    except subprocess.CalledProcessError as error:
        sys.exit(f"Error: {error.cmd[0]} failed (see the message above).")
    except KeyboardInterrupt:
        sys.exit("\nCancelled.")


if __name__ == "__main__":
    main()
