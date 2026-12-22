# InShot-style Vertical Videos

Turn a normal horizontal (16:9) video into a vertical **1080×1920** video like the ones InShot makes. Your original video sits **full width in the middle**, sharp and untouched. The empty space above and below is filled with a **zoomed-in, blurred, darkened copy of the same video**, so your main shot stays the focus.

```
┌──────────────────────┐
│  blurred, dimmed,    │   ← zoomed copy of your video
│  zoomed background   │
├──────────────────────┤   ← thin light line + soft shadow
│                      │
│    YOUR ORIGINAL     │   ← sharp, full width (1080 px)
│        VIDEO         │
│                      │
├──────────────────────┤   ← thin light line + soft shadow
│  blurred, dimmed,    │
│  zoomed background   │
└──────────────────────┘
```

```
Input:   my_clip.mp4              (horizontal, e.g. 1920×1080)
Output:  my_clip_vertical.mp4     (vertical, 1080×1920, saved next to the input)
```

The script:

1. keeps your **original sound** (no quality loss if it is already AAC)
2. keeps your **original frame rate** (24, 25, 30, 60 fps, etc.)
3. handles **odd shapes** automatically: ultrawide, 4:3, square, and even already-vertical clips
4. works with **one command**, no editing software needed

---

## Files in this folder

| File | What it is |
|---|---|
| `vertical_blur.py` | The script. Every function is commented. |
| `requirements.txt` | The one optional Python package (`static-ffmpeg`, a no-admin way to get ffmpeg). |
| `.gitignore` | Stops generated videos from being committed to git by accident. |
| `README.md` | This file. |

---

## Requirements

| What | Version | Notes |
|---|---|---|
| **Python** | 3.8 or newer | Check with `python3 --version` (Mac/Linux) or `py --version` (Windows). Tested with 3.13 |
| **ffmpeg** (includes `ffprobe`) | a recent release (tested with 6.1) | Must be on your PATH and include H.264 (`libx264`), which is the default in all common builds. **Or** let `static-ffmpeg` provide it (see step 2) |

There are **no other Python packages to install**. The script only uses Python's built-in tools and calls ffmpeg to do the video work. No GPU is needed.

Built for macOS, Windows and Linux. It was tested on Linux; the Mac and Windows install steps below are standard but untested.

**How long it takes:** on a small 2-core cloud machine, a 5 second 1080p clip took about 6 seconds with the default (best quality) settings. Your computer will differ. For faster test renders use `--preview` or `--preset veryfast` (see [Options](#all-options)).

---

## Install

### 1. Get the code

```bash
git clone https://github.com/sylviaproduces/social-media-renders.git
cd social-media-renders
git checkout add-inshot-videos   # only until this branch is merged into main
cd inshot-videos
```

Already cloned on another computer? Run `git pull` (and the `git checkout` line above) instead.

### 2. Get ffmpeg

Pick **one** of these. Not sure which? Use the first one that matches your computer.

- **Mac, with Homebrew:** `brew install ffmpeg` (install Homebrew first from https://brew.sh if you don't have it)
- **Windows:** `winget install Gyan.FFmpeg`, then **close and reopen** your terminal. (Or download from https://www.gyan.dev/ffmpeg/builds/ and add its `bin` folder to PATH.)
- **Linux (Debian/Ubuntu):** `sudo apt install ffmpeg`
- **Any computer, no admin rights, no Homebrew:** skip this step, do step 3, and then run `pip install -r requirements.txt` inside the virtual environment. That installs `static-ffmpeg`. The script finds it automatically: if ffmpeg isn't already on your PATH, it uses the copy from `static-ffmpeg`. The first run downloads about 40 MB, so you need an internet connection that one time. Nothing else needs setting up.

If you installed ffmpeg with one of the first three options, check it worked (both commands should print a version):

```bash
ffmpeg -version
ffprobe -version
```

### 3. (Recommended) Make a virtual environment

A virtual environment keeps this project's Python packages separate from the rest of your computer. It is only *required* if you use the `static-ffmpeg` option above, but it is a good habit either way.

**Mac / Linux**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Windows (PowerShell)**
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

You'll see `(.venv)` at the start of your prompt while it's active. Each time you open a new terminal, activate it again before running the script.

> **Windows tip:** if PowerShell says running scripts is disabled, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then activate again.

> **Command name tip:** once the virtual environment is active, `python` works on every system. If you skip the virtual environment, use `python3` on Mac/Linux and `py` on Windows in every command below.

---

## Test it (2 minutes)

This makes a 5 second horizontal test video with sound, then converts it. You don't need your own footage.

**Mac / Linux**
```bash
mkdir -p test_input
ffmpeg -y -f lavfi -i testsrc2=size=1920x1080:rate=30:duration=5 \
       -f lavfi -i sine=frequency=440:duration=5 \
       -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest test_input/test_16x9.mp4
python vertical_blur.py test_input/test_16x9.mp4
```

**Windows (PowerShell)**
```powershell
mkdir test_input
ffmpeg -y -f lavfi -i testsrc2=size=1920x1080:rate=30:duration=5 -f lavfi -i sine=frequency=440:duration=5 -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest test_input/test_16x9.mp4
python vertical_blur.py test_input/test_16x9.mp4
```

(If you used the `static-ffmpeg` option and `ffmpeg` isn't found for the first command, make the test clip with any horizontal video of your own instead and skip straight to the second command.)

You should now have `test_input/test_16x9_vertical.mp4`. Open it and check:

- it is **tall** (9:16), with the colorful test pattern **full width in the middle**
- the top and bottom are a **dark, soft blur** of the same pattern
- there is a faint thin line at the top and bottom edge of the middle video
- the sound (a steady beep) is still there
- the console said `output 1080x1920, sharp middle video 1080x608`

---

## Use it

### Make a video

```bash
# simplest: output is saved next to the input as <name>_vertical.mp4
python vertical_blur.py my_clip.mp4

# choose where the output goes and what it's called
python vertical_blur.py my_clip.mp4 finished/my_clip_for_reels.mp4
```

Tips for file paths:

- If the path has **spaces**, put it in quotes: `python vertical_blur.py "My Holiday Clip.mp4"`
- You can **drag a file into the terminal window** to paste its full path
- The script **never changes your original**. It refuses to run if the output would overwrite the input.
- The output folder must already exist.
- If the output file already exists, it is replaced.

### Try your settings fast with a preview

Render only the first 5 seconds, quickly, to check the look before doing the whole video:

```bash
python vertical_blur.py my_clip.mp4 --preview --preset veryfast
```

### Adjust the look

```bash
# darker, blurrier background (good for bright or busy footage)
python vertical_blur.py my_clip.mp4 --dim 0.55 --blur 60

# lighter, more colorful background
python vertical_blur.py my_clip.mp4 --dim 0.2 --saturation 1.0

# no shadow and no light edge line: a clean hard edge
python vertical_blur.py my_clip.mp4 --shadow 0 --border 0

# make a whole folder (Mac/Linux)
for f in ./clips/*.mp4; do python vertical_blur.py "$f"; done
```

```powershell
# make a whole folder (Windows PowerShell)
Get-ChildItem .\clips\*.mp4 | ForEach-Object { python vertical_blur.py $_.FullName }
```

### All options

| Option | Default | What it does |
|---|---|---|
| `input` | required | The video to convert |
| `output` | `<input name>_vertical.mp4` | Where to save the result |
| `--blur` | `40` | How blurry the background is (in output pixels). Higher = softer and more abstract |
| `--dim` | `0.40` | How much to darken the background, from `0` (not at all) to `0.9` (almost black). `0.40` = 40% darker |
| `--saturation` | `0.85` | Background color strength. `1` = unchanged, `0` = black and white |
| `--shadow` | `0.55` | Strength of the soft shadow around the middle video, `0` to `1`. `0` = none |
| `--border` | `2` | Thickness (pixels) of the thin light line on the middle video's edges. `0` = none |
| `--border-opacity` | `0.28` | How visible that line is, `0` to `1` |
| `--crf` | `16` | Video quality. **Lower = better quality and a bigger file.** 16 is very high quality; 18 is great; 23 is smaller and fine for most uses |
| `--preset` | `slow` | Encoding speed vs. file size. Options from fastest to best: `ultrafast`, `veryfast`, `fast`, `medium`, `slow`, `slower`. Speed changes the file size and encode time, with very little visible difference |
| `--preview` | off | Render only the first 5 seconds |

See all options any time with `python vertical_blur.py -h`.

---

## What you get (output details)

| Property | Value |
|---|---|
| Size | **1080 × 1920** (9:16) |
| Video | H.264 (`libx264`), High profile, `yuv420p`, Rec.709 color |
| Frame rate | Same as your input (e.g. 25, 30 or 60 fps). Phone-style 29.97 / 59.94 are cleaned up to standard values |
| Audio | AAC. If your input is already AAC it is copied unchanged. Other formats are converted to AAC 192 kbps. No audio in = no audio out |
| Container | `.mp4`, set up so it starts playing immediately (`faststart`) |
| Ready for | TikTok, Instagram Reels, YouTube Shorts |

Your sharp middle video is **1080 px wide**. A 16:9 input becomes 1080 × 608, a 21:9 input 1080 × 464, and a 4:3 input 1080 × 810. Inputs larger than 1080 px wide (like 4K) are scaled **down** with high-quality resizing; smaller ones are scaled **up**.

**What happens with other shapes of video**

| Input | What the script does |
|---|---|
| Anything at least as wide as 9:16 (16:9, 21:9, 4:3, 1:1, ...) | Full width in the middle, blurred background above and below |
| Narrower than 9:16 (very tall videos) | Fits to the full **height** instead; the blurred background shows on the left and right. A thin light line is drawn on all four sides |
| Phone video with rotation metadata | Rotation is detected and handled automatically |

Social apps re-compress everything you upload, so a high-quality file (the default) gives them the best material to work with.

---

## How it works (for the curious)

Open `vertical_blur.py`. The top of the file lists which function calls which, and each function has a plain-English description.

- **`probe()`** asks `ffprobe` for the video's size, frame rate and audio type, and notices phone rotation.
- **`foreground_size()`** decides how big the sharp middle video is (full width, or full height for very tall videos).
- **`build_filter()`** writes the ffmpeg "recipe" that makes the picture:
  - **Background:** zoom the video until it covers the frame, draw a dark band where the middle video will go, blur it heavily, lower the color and brightness, enlarge it, and add a touch of noise (this hides the "banding" steps that dark gradients get after compression). The blur is done at one quarter of the final size, which is much faster and looks smoother.
  - **Middle video:** resize to full width and draw the thin light edge lines.
  - **Combine:** place the middle video on top of the background, centered.
- **`main()`** reads your options, builds one ffmpeg command, and runs it.

**Why the shadow is dark band + blur:** the dark band drawn behind the middle video gets blurred along with the background, so it spreads outward into a soft shadow. No extra layer is needed.

Settings you may want to change are at the top of the script: `OUT_W` / `OUT_H` (the canvas size) and `BG_DOWNSCALE` (higher = faster but blockier blur). Most things you'd want to tweak are command-line options instead (see above).

### Want a 4K (2160 × 3840) vertical video instead?

Change `OUT_W, OUT_H = 1080, 1920` at the top of the script to `2160, 3840`. The layout adjusts automatically (a 16:9 input becomes a 2160 × 1216 middle video). Because `--blur` and `--border` are measured in output pixels, double them (for example `--blur 80 --border 4`) to keep the same look. Encoding will be slower and files much bigger, and social apps will re-compress it anyway, so 1080 × 1920 is usually the better choice.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `error: ffmpeg/ffprobe not found` | ffmpeg isn't installed where the script can see it. Install it (see step 2), or run `pip install -r requirements.txt` inside the virtual environment to use `static-ffmpeg`. On Windows, close and reopen the terminal after installing |
| `static-ffmpeg could not download ffmpeg` | Check your internet connection (the first run downloads ffmpeg) and run the command again |
| `'python' is not recognized` / `command not found: python` | Use `python3` (Mac/Linux) or `py` (Windows), or activate the virtual environment so `python` works |
| `error: input not found` | Check the file name and folder. Use quotes if the path has spaces, or drag the file into the terminal |
| `error: ffprobe could not read ...` | The file is damaged or isn't a video. Try opening it in a video player; re-export it if needed |
| `error: ffmpeg failed` | Read the ffmpeg message just above it. The usual causes are a missing output folder or no write permission |
| Output looks washed out or grey | The input is probably **HDR** (the script prints a warning). Export an SDR/standard version of the clip from your camera or editor first |
| The background is too dark or too bright | Change `--dim` (higher = darker). Try `0.25` to `0.6` |
| The background is too busy or too colorful | Raise `--blur` and lower `--saturation`, for example `--blur 60 --saturation 0.6` |
| I can see faint "steps" in the dark background | Lower `--crf` (such as `14`) so the compression keeps more detail. The built-in noise already reduces this |
| It's too slow | Use `--preset veryfast`, or `--preview` while testing. Close other heavy programs |
| The file is too big | Raise `--crf` (such as `20` or `23`) |
| Sound is missing | Your input has no audio, or the audio is in a format that can't be converted. Check the source with a video player |

---

## Notes

- The script uses **one ffmpeg command** and no temporary files.
- Source clips are never changed.
- Generated videos are ignored by git (`.gitignore`), so they won't be committed by accident.
- Tested on Linux with Python 3.13 and ffmpeg 6.1. Verified with 16:9, 21:9, tall (864 × 1920) and phone-rotated inputs, and with AAC audio, MP3 audio and no audio.
