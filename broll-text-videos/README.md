# B-roll Text Videos

Turn b-roll clips into TikTok-style text videos. For each clip the script:

1. finds the **most stable 5.1 seconds** (steadiest camera, no scene cuts)
2. crops it to vertical **1080×1920** at 30 fps
3. **auto-stabilizes** it
4. **removes the audio**
5. burns in text taken from the **file name**, centered, in two styles:
   - **white text with a black outline** (`white-outline`)
   - **black text on a white box** (`black-on-white`)

You can also remake any video with the text in the **top third** or **lower third**, and process a whole **folder in bulk**.

```
Input:   This is your sign to stop doing the most.mp4

Output:  This is your sign to stop doing the most__white-outline__center.mp4
         This is your sign to stop doing the most__black-on-white__center.mp4
```

---

## Files in this folder

| File | What it is |
|---|---|
| `tiktok_text_videos.py` | The main script. Every function is commented. |
| `make_test_clip.py` | Makes a 12 s test clip (shaky → steady → cut) so you can try the script without your own footage. |
| `requirements.txt` | Python packages to install. |
| `README.md` | This file. |

---

## Requirements

| What | Version | Notes |
|---|---|---|
| **Python** | 3.9 or newer | Check with `python3 --version` |
| **ffmpeg** (includes `ffprobe`) | a recent release (tested with 5.0) | Must be on your PATH and built with H.264 (`libx264`), which is the default in all common builds |
| **opencv-python** | 4.5+ | Installed from `requirements.txt` |
| **numpy** | 1.21+ | Installed from `requirements.txt` |
| **Pillow** | 9.2+ | Installed from `requirements.txt` |
| A bold font | any | Arial Bold is found automatically on Mac and Windows. Otherwise pass `--font` |

**Optional:** an ffmpeg build with **vidstab** gives better stabilization. The script checks automatically and prints which stabilizer it is using (`ffmpeg vidstab` or `OpenCV fallback`). The Homebrew ffmpeg on Mac normally includes it. If yours doesn't, the OpenCV fallback still works.

Built for macOS, Windows and Linux (tested on Linux; Mac and Windows install steps below are standard but untested). No GPU needed. Speed depends on your computer: on a small 2-core machine one clip took about 30 seconds to make all 6 outputs (2 styles × 3 positions), and remakes with a new position take only a few seconds.

---

## Install

### 1. Get the code

```bash
git clone https://github.com/sylviaproduces/social-media-renders.git
cd social-media-renders
git checkout add-broll-text-videos   # only until this branch is merged into main
cd broll-text-videos
```

Already cloned on another computer? Run `git pull` (and the `git checkout` line above) instead.

### 2. Install ffmpeg

- **Mac, with Homebrew:** `brew install ffmpeg` (install Homebrew first from https://brew.sh if you don't have it)
- **Mac, without Homebrew (or any OS, no admin rights needed):** skip this step and do step 3 first, then run `pip install static-ffmpeg`. The scripts find it automatically: if ffmpeg isn't already on your PATH, they use the copy from `static-ffmpeg`. The first run downloads about 40 MB, so you need an internet connection that one time. (No separate PATH setup is needed. You don't have to run anything else for it.)
- **Windows:** `winget install Gyan.FFmpeg` (or download from https://www.gyan.dev/ffmpeg/builds/ and add its `bin` folder to PATH)
- **Linux (Debian/Ubuntu):** `sudo apt install ffmpeg`

Check it worked (both commands should print a version):

```bash
ffmpeg -version
ffprobe -version
```

### 3. Install the Python packages (in a virtual environment)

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

---

## Test it (2 minutes)

```bash
python make_test_clip.py
python tiktok_text_videos.py test_input --out test_output --position center top lower
```

You should now have 6 videos in `test_output/` (2 styles × 3 positions). Open them and check:

- the text reads **"This is your sign to stop doing the most"** in both styles
- the picture is steady (the test clip's shaky first 4 seconds were skipped)
- there is no sound
- the console said the stable window starts at about **4.0–4.4 s**

---

## Use it

### Make videos

Name each clip after the text you want on screen, then run:

```bash
# one clip
python tiktok_text_videos.py "This is your sign to stop doing the most.mp4"

# a whole folder (bulk): every video in the folder gets made
python tiktok_text_videos.py ./broll --out ./finished
```

Bulk mode works from the file names, so put all your clips in one folder first. If one clip fails, the rest still get made, and failures are listed at the end.

### Remake with the text in a different position

```bash
python tiktok_text_videos.py ./broll --out ./finished --position top
python tiktok_text_videos.py ./broll --out ./finished --position lower

# or make all three placements in one go
python tiktok_text_videos.py ./broll --out ./finished --position center top lower
```

Remakes are fast (seconds) because the trimmed, stabilized clip is saved in `<out>/.cache/` the first time. Output names include the position, so nothing gets overwritten.

### Other examples

```bash
# smaller text (small / medium / large, or an exact pixel size like 70)
python tiktok_text_videos.py ./broll --out ./finished --text-size small

# set the text yourself instead of using the file name (single clip only)
python tiktok_text_videos.py clip.mp4 --text "POV: you finally stopped overthinking?"

# choose the start time yourself (skip auto-detection)
python tiktok_text_videos.py clip.mp4 --start 3.5

# include clips in sub-folders
python tiktok_text_videos.py ./broll --recursive

# use your own font
python tiktok_text_videos.py ./broll --font "/path/to/ProximaNova-Bold.ttf"
```

### All options

| Option | Default | What it does |
|---|---|---|
| `input` | required | A video file, or a folder of videos |
| `--out FOLDER` | `tiktok_out` | Where finished videos (and the `.cache` folder) go |
| `--position` | `center` | `center`, `top`, `lower`. Give several to make each, e.g. `--position top lower` |
| `--safe-zone` | `strict` | `strict` = clear of TikTok's UI *and* ad areas. `organic` = only normal-post UI (more room). `off` = no limits |
| `--text-size` | `large` | `small`, `medium` or `large`, or a number of pixels such as `70`. This is the **biggest** the text may be. Long text still shrinks to fit the safe zone, so the difference is clearest on short phrases |
| `--text "..."` | file name | Replace the on-screen text (single file only) |
| `--start SECONDS` | auto | Start the 5.1 s clip at this second instead of auto-detecting |
| `--no-stabilize` | off | Trim and add text only |
| `--force` | off | Overwrite existing output files (otherwise they're skipped) |
| `--refresh` | off | Redo stable-window detection and stabilization instead of using the cache. Use if you replaced a source clip |
| `--recursive` | off | Also look inside sub-folders |
| `--font PATH` | auto | A bold `.ttf`/`.otf` font file |

---

## How the text is chosen and placed

**Text from the file name.** The name without `.mp4` becomes the text. A trailing ` (1)` added by your computer is dropped. A name with underscores and no spaces (`My_text_here.mp4`) has the underscores turned into spaces. Characters like `? : /` can't be used in file names on most systems, so for exact punctuation use `--text`.

**Safe zone.** On the 1080×1920 canvas, the default `strict` zone keeps text **240 px** from the top, **660 px** from the bottom and **120 px** from each side. These values come from the project's `vertical-safe-zone-specs` doc (TikTok "CAUTION" tier). The text is sized automatically to be as large as fits, with balanced line lengths.

**Positions.**

| Position | Aimed at | In practice (strict zone) |
|---|---|---|
| `top` | middle of the top third | pushed down if needed so it starts at y = 240 |
| `center` | middle of the screen | exactly centered |
| `lower` | middle of the bottom third | pushed up so it ends at y = 1260 (660 px from the bottom) |

**Known limitation.** Centered text can sit under TikTok's right-hand button column (x 780+ below y 840). That's the same as your reference videos, so it is not avoided.

---

## How it works (for the curious)

Open `tiktok_text_videos.py`. The top of the file lists which function calls which, and each function has a plain-English description.

- **Stable window** (`motion_scores`, `best_window_start`): every frame is compared with the one before. The script follows corner points between the two frames and works out how much the camera moved, how jerky the movement was, and whether the picture cut to a new shot. It slides a 5.1 s window along the clip and picks the position with the lowest average score.
- **Stabilize** (`stabilize_vidstab` / `stabilize_opencv`): the camera path is measured, smoothed, and each frame is nudged to follow the smooth path, then zoomed slightly to hide the edges.
- **Text** (`layout`, `render_overlay`, `burn_text`): the text is drawn once on a transparent PNG, then ffmpeg lays that PNG over the clip for the full 5.1 s.

Settings you may want to change are at the top of the script: `DURATION`, `FPS`, `SAFE_ZONES`, `POSITION_CENTER_Y`, `FONT_CANDIDATES`, `LABEL_MERGE` (how aggressively the white block smooths out uneven line lengths: 1.0 = every line keeps its own width, 0.0 = a plain rectangle).

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `No such file or directory: 'ffmpeg'` or `'ffmpeg' not found` | ffmpeg isn't installed where the scripts can see it. Install it (see above). If you used `pip install static-ffmpeg`, make sure you have pulled the latest code (`git pull`), since older versions of the scripts didn't use it automatically |
| `static-ffmpeg could not download ffmpeg` | Check your internet connection (the first run downloads ffmpeg) and run the command again |
| `no bold font found` | Pass a font: `--font "/path/to/font.ttf"` |
| `ModuleNotFoundError: cv2` (or `PIL`, `numpy`) | Activate the virtual environment (`source .venv/bin/activate`), then `pip install -r requirements.txt` |
| Output looks the same after I replaced a clip | Add `--refresh` (the old stabilized clip was cached) and `--force` |
| It says "exists, skipping" | Add `--force` to overwrite |
| Clip is shorter than 5.1 s | The last frame is held to reach 5.1 s, and a warning is printed. Use a longer clip for a fully moving result |
| Stabilization crops in too much | That's the zoom that hides the shifted edges. Start from steadier footage, or use `--no-stabilize` |
| The wrong 5.1 s was chosen | Choose it yourself with `--start SECONDS` |
| Text overlaps something | Try another `--position`, or edit the file name / use `--text` to shorten it |

---

## Notes

- Output is H.264 MP4, yuv420p, 1080×1920, 30 fps, exactly 153 frames (5.1 s), no audio track. Ready to upload to TikTok.
- Source clips are never changed.
- Generated videos are ignored by git (`.gitignore`), so they won't be committed by accident.
