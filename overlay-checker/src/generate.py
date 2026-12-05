"""Generates the four After Effects scripts from template.jsx + one zone spec."""
import json, pathlib, sys

SRC = pathlib.Path(__file__).parent
OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else SRC.parent / "out")
OUT.mkdir(parents=True, exist_ok=True)

# All rects are [x1, y1, x2, y2] on a 1080x1920 frame.
# BLOCKED = measured from the user's guide PNGs (organic posts).
# CAUTION = platform-published ad safe zones (stricter), only where they add area beyond BLOCKED.
PLATFORMS = {
    "youtube": {
        "label": "YouTube Shorts", "short": "YT",
        "zones": [
            {"name": "Top bar (search / header)",            "level": "blocked", "r": [0, 0, 1080, 240]},
            {"name": "Bottom (title, channel, subscribe)",   "level": "blocked", "r": [0, 1540, 1080, 1920]},
            {"name": "Left edge",                            "level": "blocked", "r": [0, 0, 60, 1920]},
            {"name": "Right edge",                           "level": "blocked", "r": [960, 0, 1080, 1920]},
            {"name": "Button rail (like/dislike/comment/share)", "level": "blocked", "r": [880, 720, 960, 1920]},
            {"name": "Top - Google ad safe zone (288px)",    "level": "caution", "r": [0, 0, 1080, 288]},
            {"name": "Bottom - Google ad safe zone (672px)", "level": "caution", "r": [0, 1248, 1080, 1920]},
            {"name": "Right - Google ad safe zone (192px)",  "level": "caution", "r": [888, 0, 1080, 1920]},
        ],
    },
    "tiktok": {
        "label": "TikTok", "short": "TT",
        "zones": [
            {"name": "Top bar (Following / For You / search)", "level": "blocked", "r": [0, 0, 1080, 160]},
            {"name": "Bottom (username, caption, sound)",      "level": "blocked", "r": [0, 1440, 1080, 1920]},
            {"name": "Left edge",                              "level": "blocked", "r": [0, 0, 120, 1920]},
            {"name": "Right edge",                             "level": "blocked", "r": [960, 0, 1080, 1920]},
            {"name": "Button rail (profile/like/comment/save/share)", "level": "blocked", "r": [780, 840, 960, 1920]},
            {"name": "Top - TikTok In-Feed template (240px)",  "level": "caution", "r": [0, 0, 1080, 240]},
            {"name": "Bottom - long captions / ad CTA (660px)", "level": "caution", "r": [0, 1260, 1080, 1920]},
        ],
    },
    "instagram": {
        "label": "Instagram Reels", "short": "IG",
        "zones": [
            {"name": "Top bar (Reels header / camera)",      "level": "blocked", "r": [0, 0, 1080, 250]},
            {"name": "Bottom (username, caption, audio)",    "level": "blocked", "r": [0, 1600, 1080, 1920]},
            {"name": "Left edge",                            "level": "blocked", "r": [0, 0, 120, 1920]},
            {"name": "Right edge",                           "level": "blocked", "r": [960, 0, 1080, 1920]},
            {"name": "Button rail (like/comment/share/save)", "level": "blocked", "r": [845, 1152, 960, 1920]},
            {"name": "Top - Meta 14% (269px)",               "level": "caution", "r": [0, 0, 1080, 269]},
            {"name": "Bottom - Meta 35% (672px)",            "level": "caution", "r": [0, 1248, 1080, 1920]},
            {"name": "Rail - Meta 40% bottom-right",         "level": "caution", "r": [853, 1152, 1080, 1920]},
        ],
    },
}

VARIANTS = [
    ("SafeZone_YouTubeShorts", "Safe Zone Check - YouTube Shorts", "YT", ["youtube"], False),
    ("SafeZone_TikTok",        "Safe Zone Check - TikTok",         "TT", ["tiktok"], False),
    ("SafeZone_InstagramReels", "Safe Zone Check - Instagram Reels", "IG", ["instagram"], False),
    ("SafeZone_MultiPlatform", "Safe Zone Check - Multi-Platform", "MULTI", ["youtube", "tiktok", "instagram"], True),
]

template = (SRC / "template.jsx").read_text(encoding="utf-8")
for fname, title, ident, keys, multi in VARIANTS:
    data = {k: PLATFORMS[k] for k in keys}
    js = (template
          .replace("%%TITLE%%", title)
          .replace("%%FILE%%", fname + ".jsx")
          .replace("%%ID%%", ident)
          .replace("%%MULTI%%", "true" if multi else "false")
          .replace("%%MODE_PLATFORMS%%", json.dumps(keys))
          .replace("%%PLATFORM_DATA%%", json.dumps(data, indent=4).replace("\n", "\n    ")))
    assert "%%" not in js, fname
    js.encode("ascii")  # ExtendScript-safe: ASCII only
    (OUT / (fname + ".jsx")).write_text(js, encoding="utf-8")
    print("wrote", fname + ".jsx")

(OUT / "zones.json").write_text(json.dumps(PLATFORMS, indent=2))
