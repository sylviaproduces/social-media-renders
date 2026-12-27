# png2mp4

Turns a numbered PNG or EXR sequence into MP4 video.

## Requirements

| What | Version | Check with |
|---|---|---|
| Python | 3.9 or newer | `python3 --version` (Windows: `python --version`) |
| FFmpeg (includes `ffprobe`) | a recent release, with `libx264` | `ffmpeg -version` |

No Python packages to install.

**Installing FFmpeg**

- macOS (with [Homebrew](https://brew.sh)): `brew install ffmpeg`
- Windows: `winget install Gyan.FFmpeg`, then open a new terminal
- Ubuntu/Debian: `sudo apt install ffmpeg`

## Quick start

1. Put the frames for **one** video in their own folder.
2. Open a terminal in this `png2mp4` folder.
3. Run:

```
python3 png2mp4.py "path/to/frames"
```

On Windows, type `python` instead of `python3`. Keep the quotes if the path has spaces.

This makes `frames_share.mp4`, saved **next to** the frames folder.

## Frame names

Frame files must end in a number, with the same name before it:

```
shot_0001.png, shot_0002.png, shot_0003.png
shot_0001.exr, shot_0002.exr, shot_0003.exr
```

- PNG or EXR files without a number at the end are skipped, and the script lists them.
- Numbering can start anywhere (0, 1, 1001...).
- No numbers may be missing.
- All frames must have the same size, bit depth and channels.
- Made for frames without transparency.
- If a folder has both PNG and EXR files, choose with `--type png` or `--type exr`.

## Frame rate

The script uses the first of these that applies:

1. `--fps`, if you give it
2. The frame rate stored in the first frame
3. 24 fps

It prints which one it used. EXR has a standard `framesPerSecond` field, but not every app writes it. PNG has no standard field, so most PNG sequences need `--fps`.

## EXR files

- **Color:** EXRs are treated as linear with sRGB/Rec.709 primaries and converted with the sRGB curve. ACES (ACEScg, ACES2065-1) and view transforms such as AgX or Filmic are **not** applied, so those renders will look different from your viewport.
- **Already display-ready?** Use `--exr-transfer none`.
- **Brightness above 1.0** is clipped to white.
- **Layers:** if there are no plain R, G, B channels, pick a layer with `--layer NAME`.
- Multi-part and deep EXRs are not supported.
- DWAA/DWAB compression needs a recent FFmpeg (tested with 6.1).

## Options

| Option | What it does | Default |
|---|---|---|
| `--fps` | Frame rate, such as `23.976`, `24`, `29.97`, `30`, `60` | from the file, else `24` |
| `--type` | `png` or `exr`, for folders with both | detected |
| `--exr-transfer` | `srgb`, `rec709` or `none` | `srgb` |
| `--layer` | EXR layer to use | plain R, G, B |
| `--make` | One or more of `share`, `master`, `edit`, or `all` | `share` |
| `--output-dir` | Folder to save the videos in | next to the frames folder |
| `--overwrite` | Replace videos that already exist | off |
| `--help` | List the options | |

### Versions

| `--make` | For | Notes |
|---|---|---|
| `share` | Sending and web upload | H.264, plays almost everywhere |
| `master` | Keeping a high-quality copy | Near-lossless 10-bit 4:4:4, large. Many players, and possibly DaVinci Resolve, won't open it |
| `edit` | Editing | Every frame is a keyframe, so scrubbing is smooth |

For `share` and `edit`, an odd width or height gets a 1-pixel black edge. There is no audio.

## Examples

```
python3 png2mp4.py "path/to/frames" --fps 30
python3 png2mp4.py "path/to/frames" --fps 23.976 --make share edit
python3 png2mp4.py "path/to/frames" --fps 60 --make all --output-dir "path/to/videos" --overwrite
```

## Error messages

| Message | What to do |
|---|---|
| `ffmpeg not found` / `ffprobe not found` | Install FFmpeg, then open a new terminal |
| `missing frame(s): 5-6` | Re-export those frames |
| `More than one sequence in the folder` | Move each sequence into its own folder |
| `No numbered frames` | Rename your frames so each ends in a number |
| `Two files have frame number ...` | Remove the duplicate |
| `Inconsistent number padding` | Use one numbering style, e.g. all `0001` |
| `Multi-part and deep EXRs are not supported` | Export single-part, flat EXRs |
| `No R, G, B channels` | Add `--layer` with one of the listed names |
| `differs from the first frame` | Re-export so all frames match |
| `looks truncated or still being written` | Wait for the export to finish, or re-export that frame |
| `Already exists` | Add `--overwrite`, or move the old video |
