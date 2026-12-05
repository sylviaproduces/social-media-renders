# Safe Zone Check: After Effects scripts for Shorts, TikTok and Reels

Four scripts for After Effects 2024 or later (built for AE 2025 on Mac):

| File | Use it when the video goes to |
|---|---|
| `SafeZone_YouTubeShorts.jsx` | YouTube Shorts only |
| `SafeZone_TikTok.jsx` | TikTok only |
| `SafeZone_InstagramReels.jsx` | Instagram Reels only |
| `SafeZone_MultiPlatform.jsx` | Any mix. Tick the platforms, and every hit is labeled YT / TT / IG |

Each script opens the same small panel. It has two jobs:

1. **Toggle Overlay** adds clean shaded zones to the comp as a locked **guide layer**, so it never renders. Click again to remove it.
2. **Run Check** scans every visible text, shape, logo and media layer across the work area, including layers inside precomps. It lists each time something enters a zone and puts a marker on the layer at that spot.

## Install (one time)

1. Quit After Effects.
2. Copy the four `.jsx` files to:
   `/Applications/Adobe After Effects 2025/Scripts/ScriptUI Panels/`
3. Open After Effects. Go to **Settings > Scripting & Expressions** and turn on **Allow Scripts to Write Files and Access Network**.
4. Open the panel from **Window > SafeZone_TikTok.jsx** (or whichever you need). Dock it next to your Timeline. It stays there for every project.

*(To run once without installing: File > Scripts > Run Script File… opens it as a floating window.)*

## The pre-render routine

1. Open your finished 9:16 comp. The check uses the **work area**, so set it to your export range.
2. Click **Run Check**.
   - **ALL CLEAR**: you're ready to render.
   - **BLOCKED** (red): app UI covers this on a normal post. Fix it.
   - **CAUTION** (yellow): covered when the post runs as an ad, has a long caption, or falls outside the platform's own published safe zone. Fix it if the video might be boosted or has a long caption.
3. **Double-click a row** to jump to that frame with the layer selected. You'll also see red or yellow markers on the layer itself, spanning the whole problem stretch.
4. When it's clean, add the comp to the Render Queue yourself as usual. The script never queues or renders anything.
5. Optional: click **Clear Markers** before you archive the project. Every new check also clears the old markers first.

Works on any 9:16 size. The zones are drawn for 1080×1920 and scale automatically, for example to 2160×3840.

## Controlling what gets checked

- **Text and shape layers** are always checked.
- **Footage, solids, images and shapes that fill 90% or more of the frame** count as background and are skipped automatically. Smaller media is checked, for example a logo PNG, a picture-in-picture clip or a sticker.
- **Precomps** are opened up, up to 4 levels deep, and their contents are checked. Moves, scaling, time remapping and stretch on the precomp are all accounted for.
- **Layer name tags:**
  - add `#skip` to a layer name to ignore it (e.g. an intentional edge-to-edge frame or progress bar)
  - add `#check` to always check a layer as one box, even if it's full-frame or a precomp
- Hidden, guide, adjustment, null, audio-only and track-matte layers are ignored, as are layers at 0% opacity.

**Sample every:** 3 frames is the default. Use 1 frame for a final pass on fast-cut captions. Use 5 or 10 for a quick look at a long video.

## Things to know

- The check measures each layer's **bounding box**, so trim transparent padding from logo PNGs or they'll flag early. Effects that move pixels outside the layer aren't measured, such as Drop Shadow, Glow or the Transform *effect*. Masks and track mattes aren't measured either.
- Text that slides in from the edge will flag for the frames it crosses a zone. The time range shows how long it lasts, so a 4-frame entrance is easy to judge.
- Platforms change their layouts. Before a big campaign, upload a private or draft test and look at it on a phone.

## Zone specs (1080×1920)

| | Top | Bottom | Left | Right | Button rail |
|---|---|---|---|---|---|
| **YouTube Shorts**, BLOCKED (your guide) | 240 | 380 | 60 | 120 | x 880–960, from y 720 down |
| YouTube Shorts, CAUTION (Google vertical-ad safe zone) | 288 | 672 | 48 | 192 | inside right 192 |
| **TikTok**, BLOCKED (your guide) | 160 | 480 | 120 | 120 | x 780–960, from y 840 down |
| TikTok, CAUTION (TikTok In-Feed template) | 240 | 660 | 120 | 120 | same rail |
| **Instagram Reels**, BLOCKED (your guide) | 250 | 320 | 120 | 120 | x 845–960, from y 1152 down |
| Instagram Reels, CAUTION (Meta 14% / 35% / 6% / 40% bottom-right) | 269 | 672 | 65 | 65 | x 853–1080, from y 1152 down |

## Updating the zones later

The zones are written into the platform data near the top of each script. Edit the `r: [x1, y1, x2, y2]` numbers, measured on a 1080×1920 frame. Then re-open the panel.
