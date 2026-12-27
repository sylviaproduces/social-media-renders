# png2mp4

Turns a numbered PNG sequence into MP4 video.

## Requirements

| What | Version | Check with |
|---|---|---|
| Python | 3.8 or newer | `python3 --version` (Windows: `python --version`) |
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

This makes `frames_share.mp4` at 24 fps, saved **next to** the frames folder.

## Frame names

Every file must end in a number, with the same name before it:

```
shot_0001.png, shot_0002.png, shot_0003.png
```

- Numbering can start anywhere (0, 1, 1001...).
- No numbers may be missing.
- All frames must have the same size, bit depth and color type (RGB, RGBA...).
- Made for frames without transparency.

## Options

| Option | What it does | Default |
|---|---|---|
| `--fps` | Frame rate, such as `23.976`, `24`, `29.97`, `30`, `60` | `24` |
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
| `No frame number at the end of: ...` | Rename or move that file |
| `Two files have frame number ...` | Remove the duplicate |
| `Inconsistent number padding` | Use one numbering style, e.g. all `0001` |
| `differs from the first frame` | Re-export so all frames match |
| `looks truncated or still being written` | Wait for the export to finish, or re-export that frame |
| `Already exists` | Add `--overwrite`, or move the old video |
