#!/usr/bin/env python3
"""Turn a numbered PNG or EXR sequence into MP4 files (needs FFmpeg).

Examples:
  python png2mp4.py path/to/frames
  python png2mp4.py path/to/frames --fps 23.976 --make share edit
  python png2mp4.py path/to/frames --make all --overwrite
"""

import argparse
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from fractions import Fraction
from pathlib import Path

DEFAULT_FPS = "24"

# NTSC rates are fractions; typing the rounded number should give the exact one.
NTSC_RATES = {"23.976": "24000/1001", "29.97": "30000/1001", "59.94": "60000/1001"}

# How EXR (linear light) pixels are converted for viewing: one formula per
# --exr-transfer choice, taking and returning values from 0 to 1.
EXR_TRANSFERS = {
    "srgb": lambda v: v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055,
    "rec709": lambda v: v * 4.5 if v < 0.018 else 1.099 * v ** 0.45 - 0.099,
    "none": None,
}

# Names (lowercase, punctuation removed) under which apps may store a frame rate.
FPS_KEYS = {"fps", "framerate", "framespersecond", "inputframerate",
            "nukeinputframerate"}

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


def to_rate(value):
    """Turn a frame rate stored in a file into a fraction, or None if unusable."""
    try:
        text = str(value).strip().lower().removesuffix("fps").strip()
        if "/" not in text:
            number = float(text)
            # Snap rounded or float-stored NTSC values (23.98, 29.970029...).
            for short, exact in NTSC_RATES.items():
                if abs(number - float(Fraction(exact))) < 0.005:
                    text = exact
        return parse_fps(text)
    except (ValueError, argparse.ArgumentTypeError):
        return None


def png_fps(path):
    """Look for a frame rate in a PNG's text metadata (most PNGs have none).

    Checks tEXt, zTXt and iTXt entries, including XMP. Returns None if not found.
    """
    with path.open("rb") as f:
        f.seek(8)
        while True:
            header = f.read(8)
            if len(header) < 8:
                return None
            length, kind = struct.unpack(">I4s", header)
            if kind == b"IEND":
                return None
            if kind not in (b"tEXt", b"zTXt", b"iTXt"):
                f.seek(length + 4, 1)  # skip the data and its checksum
                continue
            key, _, value = f.read(length).partition(b"\0")
            f.seek(4, 1)
            try:
                if kind == b"zTXt":
                    value = zlib.decompress(value[1:])
                elif kind == b"iTXt":
                    compressed = value[0]
                    value = value[2:].split(b"\0", 2)[2]
                    if compressed:
                        value = zlib.decompress(value)
            except (IndexError, zlib.error):
                continue  # unreadable metadata is not a reason to stop
            text = value.decode("utf-8", "replace")
            name = re.sub(r"[^a-z]", "", key.decode("latin-1").lower())
            xmp = re.search(r'videoFrameRate(?:="|>)\s*([0-9./]+)', text)
            rate = to_rate(xmp.group(1)) if xmp else None
            if name in FPS_KEYS:
                rate = to_rate(text)
            if rate:
                return rate


def exr_header(path):
    """Read an EXR header.

    Returns (info, attributes, header_size, tiled). info is (width, height,
    channels) and is used to check that all frames match. attributes maps names
    to (type, raw bytes).
    """
    def text(f):
        """Read one zero-terminated name."""
        out = bytearray()
        while (char := f.read(1)) not in (b"\0", b""):
            out += char
        return out.decode("latin-1")

    with path.open("rb") as f:
        start = f.read(8)
        if len(start) < 8 or start[:4] != b"\x76\x2f\x31\x01":
            raise SequenceError(f"Not a valid EXR: {path.name}")
        flags = struct.unpack("<I", start[4:])[0]
        if flags & 0x1800:
            raise SequenceError(f"Multi-part and deep EXRs are not supported: {path.name}. "
                                "Export a single-part, flat EXR.")
        attributes = {}
        while name := text(f):
            kind = text(f)
            raw_size = f.read(4)
            size = int.from_bytes(raw_size, "little")
            data = f.read(size)
            if len(raw_size) < 4 or len(data) < size:
                raise SequenceError(f"EXR looks truncated: {path.name}")
            attributes[name] = (kind, data)
        header_size = f.tell()

    try:
        x1, y1, x2, y2 = struct.unpack("<4i", attributes["displayWindow"][1])
        raw, channels, i = attributes["channels"][1], [], 0
        while raw[i]:
            end = raw.index(b"\0", i)
            pixel_type = struct.unpack_from("<i", raw, end + 1)[0]
            channels.append((raw[i:end].decode("latin-1"), pixel_type))
            i = end + 17  # name terminator + 16 bytes of channel settings
    except (KeyError, IndexError, ValueError, struct.error):
        raise SequenceError(f"Damaged EXR header: {path.name}")
    info = (x2 - x1 + 1, y2 - y1 + 1, tuple(channels))
    return info, attributes, header_size, bool(flags & 0x200)


def check_exr_complete(path):
    """Stop if an EXR is cut off (FFmpeg can accept such a file without an error).

    After the header, an EXR lists where each block of pixels starts. This
    checks that every listed block is fully inside the file. For tiled files
    with mipmaps, only the full-size tiles are checked.
    """
    _, attributes, header_size, tiled = exr_header(path)
    try:
        x1, y1, x2, y2 = struct.unpack("<4i", attributes["dataWindow"][1])
        width, height = x2 - x1 + 1, y2 - y1 + 1
        if tiled:
            tile_w, tile_h = struct.unpack_from("<II", attributes["tiles"][1])
            blocks = -(-width // tile_w) * -(-height // tile_h)
            prefix = 20  # tile position (16 bytes) + data size (4 bytes)
        else:
            # Scanlines per block for each EXR compression type, 0 to 9.
            lines = (1, 1, 1, 16, 32, 16, 32, 32, 32, 256)[attributes["compression"][1][0]]
            blocks = -(-height // lines)
            prefix = 8  # line number + data size
        with path.open("rb") as f:
            file_size = f.seek(0, 2)
            f.seek(header_size)
            offsets = struct.unpack(f"<{blocks}Q", f.read(blocks * 8))
            for offset in offsets:
                f.seek(offset + prefix - 4)
                size = struct.unpack("<i", f.read(4))[0]
                if offset < header_size or size < 0 or offset + prefix + size > file_size:
                    raise ValueError
    except (KeyError, IndexError, ValueError, ZeroDivisionError, OverflowError,
            OSError, struct.error):
        raise SequenceError(f"EXR looks truncated or still being written: {path.name}")


def exr_fps(path):
    """Return the frame rate stored in an EXR header, or None if there is none."""
    for name, (kind, data) in exr_header(path)[1].items():
        if re.sub(r"[^a-z]", "", name.lower()) not in FPS_KEYS:
            continue
        if kind == "rational" and len(data) == 8:
            top, bottom = struct.unpack("<iI", data)
            rate = to_rate(f"{top}/{bottom}")
        elif kind in ("float", "int") and len(data) == 4:
            rate = to_rate(struct.unpack("<f" if kind == "float" else "<i", data)[0])
        elif kind == "string":
            rate = to_rate(data.decode("latin-1"))
        else:
            rate = None
        if rate:
            return rate
    return None


def write_curve(path, curve):
    """Save a color curve as a .cube lookup table for FFmpeg's lut1d filter.

    The script builds its own table because newer FFmpeg versions no longer
    have a built-in EXR color option (apply_trc).
    """
    size = 65536
    with path.open("w") as f:
        f.write(f"LUT_1D_SIZE {size}\n")
        for i in range(size):
            value = curve(i / (size - 1))
            f.write(f"{value:.8f} {value:.8f} {value:.8f}\n")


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


def find_sequence(folder, file_type=None, layer=None):
    """Find the frames in a folder and check they are safe to encode.

    file_type is "png", "exr" or None (detect). layer is an optional EXR layer
    name. Files without a number at the end of the name are skipped and listed
    on screen. Stops with SequenceError if there are no numbered frames, there
    is more than one sequence, numbers are duplicated or missing, padding is
    inconsistent, a file is damaged, or any frame differs from the first in
    size, bit depth or channels.

    Returns (ffmpeg_pattern, first_number, frame_count, width, height,
    first_frame_path)."""
    # Hidden files are skipped (macOS creates "._name.png" files on some drives).
    wanted = [f".{file_type}"] if file_type else [".png", ".exr"]
    files = [p for p in folder.iterdir()
             if p.is_file() and p.suffix.lower() in wanted and not p.name.startswith(".")]
    if not files:
        raise SequenceError(f"No {' or '.join(w[1:].upper() for w in wanted)} "
                            f"files in {folder}")
    pattern_end = re.compile(r"[0-9]+\.(?:png|exr)$", re.IGNORECASE)
    skipped = sorted(p.name for p in files if not pattern_end.search(p.name))
    files = [p for p in files if pattern_end.search(p.name)]
    if skipped:
        print(f"Skipped {len(skipped)} file(s) with no frame number: {', '.join(skipped)}")
    if not files:
        raise SequenceError(f"No numbered frames (like shot_0001) in {folder}")
    types = {p.suffix.lower()[1:] for p in files}
    if len(types) > 1:
        raise SequenceError("The folder has both PNG and EXR files. "
                            "Choose one with --type png or --type exr.")
    is_exr = types == {"exr"}
    if layer and not is_exr:
        raise SequenceError("--layer only works with EXR files")

    frames, names = {}, set()
    for path in sorted(files):
        match = re.fullmatch(r"(.*?)([0-9]+)(\.(?:png|exr))", path.name, re.IGNORECASE)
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

    read_info = (lambda p: exr_header(p)[0]) if is_exr else png_info
    first = read_info(frames[start][0])
    if is_exr:
        channels = {name for name, _ in first[2]}
        wanted_channels = {f"{layer}.{c}" if layer else c for c in "RGB"}
        if not wanted_channels <= channels:
            layers = sorted({n.rsplit(".", 1)[0] for n in channels if "." in n})
            raise SequenceError(
                f"No R, G, B channels {'in layer ' + layer if layer else 'without a layer name'}. "
                + (f"Use --layer with one of: {', '.join(layers)}" if layers
                   else f"Channels found: {', '.join(sorted(channels))}"))
    for number in sorted(frames):
        info = read_info(frames[number][0])
        if is_exr:
            check_exr_complete(frames[number][0])
        if info != first:
            raise SequenceError(
                f"{frames[number][0].name} differs from the first frame "
                f"(size, bit depth or channels: {info} vs {first})")

    number_format = f"%0{width_digits}d" if width_digits else "%d"
    # A literal % in a folder or file name must be doubled for FFmpeg.
    pattern = (str(folder).replace("%", "%%") + "/" + prefix.replace("%", "%%")
               + number_format + ext)
    return pattern, start, len(frames), first[0], first[1], frames[start][0]


def encode(pattern, start, count, fps, preset, output, input_options=(), curve=None):
    """Run FFmpeg to make one MP4 version of the sequence.

    preset is a key of PRESETS ("share", "master" or "edit"). The video is
    input_options are extra FFmpeg settings for reading the frames (used for
    EXR layers). curve is an EXR_TRANSFERS formula, or None to leave colors as
    they are. The video is
    written to a temporary ".partial.mp4" file, its frame count is checked,
    and only then is it renamed to the final output name."""
    settings = PRESETS[preset]
    filters = ",".join([
        # FFmpeg runs inside the folder holding curve.cube, so no path is needed.
        *(["format=gbrpf32le", "lut1d=file=curve.cube"] if curve else []),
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
        *input_options,
        "-f", "image2", "-framerate", str(fps), "-start_number", str(start),
        "-i", pattern,
        "-frames:v", str(count), "-vf", filters,
        "-c:v", "libx264", *settings["args"],
        "-movflags", "+faststart", "-an", str(temp),
    ]
    try:
        with tempfile.TemporaryDirectory() as work:
            if curve:
                write_curve(Path(work) / "curve.cube", curve)
            subprocess.run(command, check=True, cwd=work)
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
        description="Turn a numbered PNG or EXR sequence into MP4.",
        epilog=__doc__.split("\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="folder containing the PNG or EXR frames")
    parser.add_argument("--fps", type=parse_fps,
                        help="frame rate, e.g. 23.976, 30, 60 (default: read from the "
                             f"first frame, otherwise {DEFAULT_FPS})")
    parser.add_argument("--type", choices=["png", "exr"],
                        help="which files to use if the folder has both")
    parser.add_argument("--exr-transfer", choices=EXR_TRANSFERS, default="srgb",
                        help="color conversion for linear EXRs (default: srgb); "
                             "'none' if the EXRs are already display-ready")
    parser.add_argument("--layer", help="EXR layer to use, e.g. beauty")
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
        pattern, start, count, width, height, first = find_sequence(
            folder, args.type, args.layer)
        is_exr = first.suffix.lower() == ".exr"
        fps, source = args.fps, "from --fps"
        if fps is None:
            fps, source = (exr_fps if is_exr else png_fps)(first), f"read from {first.name}"
        if fps is None:
            fps = parse_fps(DEFAULT_FPS)
            source = "default: no frame rate in the file, use --fps to change it"
        input_options, curve = [], None
        if is_exr:
            curve = EXR_TRANSFERS[args.exr_transfer]
            if args.layer:
                input_options += ["-layer", args.layer]
        output_dir.mkdir(parents=True, exist_ok=True)
        print(f"{count} {'EXR' if is_exr else 'PNG'} frames, {width}x{height}, "
              f"{float(count / fps):.2f} s")
        print(f"Frame rate: {float(fps):.3f} fps ({source})")
        for preset, output in outputs.items():
            print(f"\nMaking '{preset}' version...")
            encode(pattern, start, count, fps, preset, output, input_options, curve)
            print(f"Saved: {output}")
    except (SequenceError, OSError) as error:
        sys.exit(f"Error: {error}")
    except subprocess.CalledProcessError as error:
        sys.exit(f"Error: {error.cmd[0]} failed (see the message above).")
    except KeyboardInterrupt:
        sys.exit("\nCancelled.")


if __name__ == "__main__":
    main()
