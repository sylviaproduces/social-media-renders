# frames_videos.py

Builds 9:16 (1080x1920) comparison videos from any set of 16:9 videos. The final is shown with one or two other versions (original, track, viewport, clay, passes, AE stages, anything). Each frame has a bold label, and every label is checked against the YouTube Shorts, TikTok and Instagram Reels safe zones.

No project folder structure is assumed. You give it either a list of files or one directory.

## What's in this folder
Keep these files together; the script finds the other two next to itself.

| File | Purpose |
|---|---|
| `frames_videos.py` | the tool |
| `update_labels.py` | adds every video in a directory to `labels.json` (see below) |
| `labels.json` | label overrides, read automatically (see below) |
| `Montserrat-Bold.ttf` | label font, so labels look identical on every machine |
| `OFL-Montserrat.txt` | the font's license |
| `requirements.txt` | Python packages to install |
| `README.md` | this file |

## Requirements
- Python 3.9+
- Install the Python packages: `pip3 install -r requirements.txt` (Pillow and static-ffmpeg)
- ffmpeg: if `ffmpeg`/`ffprobe` are already on your PATH (macOS: `brew install ffmpeg`) they are used. Otherwise the script falls back to the copy from `static-ffmpeg`, which downloads about 40 MB the first time you run it.

## Giving it videos

**A) Files: the FIRST file is the final, the rest are compared against it**
```
python3 frames_videos.py final.mp4 beauty.mp4 clay.mp4 ao.mov
```

**B) One directory: the final goes in a subfolder named `final`**
```
python3 frames_videos.py /path/to/DIR
```
```
DIR/
  final/            <- the final video (a folder whose name starts with "final")
  anything.mp4      <- every other video under DIR, in any subfolder, joins the pool
  passes/ao.mp4
  clay/clay_v002.mp4
```
- Hidden files and folders (including the `._` copies macOS makes on external drives) are skipped, and so is the output folder.
- If `final/` holds more than one video, the newest is used and a warning prints.
- Non-16:9 videos still render, letterboxed into their 16:9 slot, with a warning.

## Labels (`labels.json`)
Each video's label comes from `labels.json` if it has an entry, otherwise from its filename (leading numbers and a trailing `_v002` are dropped, `_` and `-` become spaces). The final is labeled "Final" unless you say otherwise.

`labels.json` is read from the same folder as the script. To use a different file for one run: `--labels /path/to/other.json`.

```json
{
  "SHOT001_passes_preview-ao_v002": "Ambient Occ.",
  "SHOT001_passes_preview-beauty_v002": "Blender Render",
  "SHOT001_DuneStorm_4K_v002": "Final Render",
  "plate_v001": "Original"
}
```
- Keys are filenames without the extension. Matching ignores capitalization, treats `_`, `-` and spaces as the same, ignores a different `_v###` version number, and also accepts a key that appears inside exactly one filename (e.g. `preview-ao`).
- Because this one file is shared between shots, entries for other shots are normal. Each run prints how many entries it used (`--verbose` lists the unused ones). The plan also prints `filename -> 'label'` for every video, so check that list.
- Keep labels under about 15 characters. A 2-up label that reaches a platform's side buttons fails the safe-zone check and that video is skipped.

### Filling labels.json automatically (`update_labels.py`)
Instead of typing every filename into `labels.json`, point `update_labels.py` at the same directory you give `frames_videos.py`:
```
python3 update_labels.py /path/to/DIR            # PREVIEW: prints what would be added, changes nothing
python3 update_labels.py /path/to/DIR --write    # saves the additions
```
- It finds videos the same way `frames_videos.py` does (recursive; hidden files, `._` copies and `frames_out` skipped), and it includes the `final/` subfolder, whose video gets the label "Final".
- A video already covered by an existing entry is skipped, using the same matching as `frames_videos.py` (capitalization, `_` vs `-`, a different `_v###` version, or a unique partial key). A new version of a file you already labeled does not get a new line.
- Each new entry's key is the filename without extension and its value is the default label (leading number and trailing `_v###` dropped, separators turned into spaces). Edit the values afterward.
- Existing entries are never changed, reordered or removed, and entries for other shots are left alone. New entries are appended in filename order.
- New labels too wide for the 2-up safe zones are flagged with `!!`, because `frames_videos.py` would skip those videos. Shorten them before rendering.
- `--write` first saves a timestamped backup next to the file (`labels.json.bak-YYYYMMDD-HHMMSS`). The script stops without writing anything if `labels.json` is not valid JSON.
- Running it twice is safe: the second run finds nothing to add.
- `--labels PATH` updates a different file (created by `--write` if it doesn't exist yet). `--verbose` lists existing entries that matched no video in the directory.

## Running it
```
python3 frames_videos.py DIR --dry-run            # show the plan + checks, render nothing
python3 frames_videos.py DIR                      # render everything to DIR/frames_out/
python3 frames_videos.py a.mp4 b.mp4 -o ~/Desktop/out --only 2up
python3 frames_videos.py DIR --match Blender-Render
python3 frames_videos.py DIR --draft              # fast preview encode
```

| Option | What it does |
|---|---|
| `-o, --out DIR` | Output folder (default: `frames_out/` inside the directory, or next to the final file) |
| `--labels PATH` | Use this labels file instead of the one next to the script |
| `--only 3up\|2up` | Render just one type |
| `--match TEXT` | Only videos whose output filename contains TEXT (names are built from the labels, e.g. `2up__FINAL-top__Blender-Render`) |
| `--dry-run` / `--check-only` | List jobs and run the checks without rendering |
| `--overwrite` | Re-render files that already exist (default skips them) |
| `--force` | Render 2-up videos even if a label fails the safe-zone check |
| `--draft` | Fast preview (CRF 18, veryfast) instead of the CRF 14 slow master |
| `--fps N` | Force an output frame rate (default: the final's own rate) |
| `--jobs N` | Render N videos at once (default 1) |
| `--font PATH` | Use a different bold font instead of the bundled Montserrat |
| `--verbose` | Also list unused labels.json entries |

## What gets made
**3-up (`3up/`)**: the final is always in the middle. Every ordered pair of other videos goes top and bottom, so `Clay / Final / Track` and `Track / Final / Clay` are both made. Files are named `3up__Clay__FINAL__Track.mp4`.

**2-up (`2up/`)**: for each other video, one with the final on top and one with the final on the bottom: `2up__FINAL-top__Clay.mp4`, `2up__FINAL-bottom__Clay.mp4`.

With N videos besides the final, that is N x (N-1) three-up videos and 2N two-up videos. 3-up needs at least 2 other videos.

## Timing and quality
- **Frame rate and length come from the final.** The output frame rate is the final's exact rate (24, 29.97, 30, 60...). Other clips are converted by dropping or repeating frames with no blending. A shorter clip holds its last frame, and a longer one is trimmed. The plan lists every clip that needs either.
- **Audio** comes from the final.
- **Encode:** H.264 High profile, CRF 14, preset slow, yuv420p, Rec.709 tags, fast-start. It is slower than a preview encode, so use `--draft` to check a layout first.

## Layout and safe zones
The zone table in the script is ported from `SafeZone_MultiPlatform.jsx` (YouTube Shorts, TikTok, Reels; blocked and caution zones). The strictest vertical band across all three is **y = 288 to 1248** (960px).

**3-up (full width):** three 1080x608 frames are stacked (1824px) and centered, so the top frame starts at y=48. Nothing is cropped. Each label sits on its frame at the top center, in a rounded black pill (70% opaque). Three labels 608px apart cannot all fit in the band, so the script prints a NOTE for each position on every run:
- top label (y 68-140): overlaps the top bars of all three platforms
- middle label (y 676-748): inside every safe zone
- bottom label (y 1284-1356): overlaps only CAUTION zones (long captions, ad CTA), not BLOCKED ones

3-up videos always render.

**2-up:** each frame is 1080x608 with a 72px label strip directly above it, inside the band. Each 2-up label's text box (plus 6px) is tested against all zones on all three platforms, horizontal rails included. A label that hits one is reported and its video is skipped (`--force` renders anyway).

To update the zones, edit the `PLATFORMS` table near the top of the script (`(level, (x1, y1, x2, y2), name)` on a 1080x1920 frame).

## Label readability
Labels are 52px bold white Montserrat. On a 390px-wide phone that is about 18.8 CSS px, above the WCAG 18.66px threshold for bold large text. 2-up labels sit on black (21:1). 3-up labels sit in a 70% black pill, which gives at least 8.5:1 even over pure white footage (WCAG AA needs 4.5:1). The script prints this check on every run.

## Troubleshooting
- **"No 'final' subfolder"**: in directory mode, put the final in `DIR/final/`, or pass the files directly.
- **"No bold font"**: keep `Montserrat-Bold.ttf` next to the script, or pass `--font`.
- **Wrong label text**: check the `filename -> 'label'` list in the output and the key spelling in `labels.json`.
- **A label fails the check**: shorten it in `labels.json`.
