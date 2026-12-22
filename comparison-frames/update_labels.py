#!/usr/bin/env python3
"""
update_labels.py - add every video in a directory to labels.json (the file frames_videos.py reads).

Usage
  python3 update_labels.py /path/to/DIR                 # PREVIEW: shows what would be added, changes nothing
  python3 update_labels.py /path/to/DIR --write         # save the additions (a timestamped labels.json.bak is made first)
  python3 update_labels.py DIR --labels other.json      # use a different labels file (default: labels.json next to this script)
  python3 update_labels.py DIR --verbose                # also list entries that matched no video in DIR

Rules (they mirror frames_videos.py exactly, so what is skipped here is what frames_videos.py would match)
  * Videos are found recursively under DIR. Hidden files/folders (including macOS '._' copies) and any frames_out
    folder are skipped. The final/ subfolder is INCLUDED; its video (the newest one) gets the label "Final".
  * A video already covered by an existing entry is skipped. "Covered" uses the same fuzzy matching as
    frames_videos.py: case, '_' vs '-', a different _v### version, or a unique partial key all count.
  * Existing entries are never changed, reordered or removed. Entries for videos that are not in DIR (other shots)
    are left alone. New entries are appended in filename order.
  * A new entry's key is the filename without extension; its value is the default label frames_videos.py would
    use (leading number and trailing _v### dropped, separators turned into spaces).
  * New labels that are too wide for the 2-up safe zones are flagged, since frames_videos.py would skip those videos.
"""
import argparse, json, os, shutil, sys, time
from pathlib import Path

import frames_videos as fv          # same folder: reuse its label matching, defaults, video rules and safe-zone check

def collect_videos(root):
    """Return (videos, final_path) for a directory, using the same rules as frames_videos.py.
    videos = every visible video under root (recursive, skipping hidden paths and frames_out), natural-sorted.
    final_path = the newest video inside the 'final' subfolder (folder name starting with 'final'), or None."""
    root = Path(root).expanduser()
    if not root.is_dir(): sys.exit(f"Not a directory: {root}")
    videos = []
    for f in sorted(root.rglob("*"), key=fv.natural):
        if not fv.is_video(f): continue
        parts = f.relative_to(root).parts
        if any(p.startswith(".") or p == fv.OUT_DIR_NAME for p in parts): continue
        videos.append(f)
    fdirs = sorted((d for d in root.iterdir() if d.is_dir() and d.name.lower().startswith("final") and not d.name.startswith(".")), key=fv.natural)
    final = None
    if fdirs:
        fdir = next((d for d in fdirs if d.name.lower() == "final"), fdirs[0])
        inside = [f for f in videos if fdir in f.parents]
        if inside: final = max(inside, key=lambda f: f.stat().st_mtime)
    return videos, final

def load_labels(path, must_exist):
    """Load labels.json as an ordered dict of {filename stem: label}. Exits with a clear message if it is not valid.
    A missing file is fine for --write (it will be created) and gives an empty dict."""
    if not path.exists():
        if must_exist: sys.exit(f"Labels file not found: {path}")
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        sys.exit(f"{path} is not valid JSON ({e}). Fix it first; nothing was changed.")
    if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
        sys.exit(f'{path} must be a JSON object of "filename": "label" pairs. Nothing was changed.')
    return data

def label_problem(text, font):
    """Return a short reason if `text` would hit a platform safe zone in either 2-up label position, else None.
    Uses the same centered text box and zone check as frames_videos.py."""
    from PIL import Image, ImageDraw
    dr = ImageDraw.Draw(Image.new("RGB", (fv.W, fv.H)))
    for slot in fv.layout("2up", None, fv.strict_vertical_band()):
        cx, cy = fv.W // 2, slot["strip_y"] + fv.STRIP_H // 2
        l, t, r, b = dr.textbbox((cx, cy), text, font=font, anchor="mm")
        hits = fv.zone_hits((l - fv.INK_PAD, t - fv.INK_PAD, r + fv.INK_PAD, b + fv.INK_PAD), fv.all_zones())
        if hits: return f"too wide for 2-up safe zones ({hits[0]['short']} {hits[0]['name']})"
    return None

def plan_additions(videos, final, labels):
    """Decide what to add. Returns (added, covered, notes):
      added   = ordered dict {stem: new label} for videos no existing entry covers
      covered = list of (filename, existing key) for videos an entry already covers
      notes   = list of warning strings (duplicate stems in different folders)
    Existing entries are checked with frames_videos.LabelMap against the ORIGINAL labels only, so new entries
    cannot change which files count as covered."""
    lm = fv.LabelMap(labels)
    added, covered, notes, seen = {}, [], [], {}
    for f in videos:
        stem = f.stem
        if stem in seen:
            notes.append(f"duplicate filename '{f.name}' in {f.parent} and {seen[stem].parent}: one entry covers both")
            continue
        seen[stem] = f
        key = lm.find_key(stem)
        if key is not None:
            covered.append((f.name, key))
            continue
        added[stem] = "Final" if final is not None and f == final else fv.prettify(stem)
    return added, covered, notes, lm

def verify(videos, merged):
    """Simulate frames_videos.py on the merged labels: every video must resolve to a label. Returns a list of problems."""
    lm, bad = fv.LabelMap(merged), []
    for f in videos:
        if lm.get(f.stem) is None: bad.append(f"{f.name} would not match any entry")
    return bad

def write_labels(path, merged):
    """Back up the existing labels file (timestamped .bak), then write the new one atomically (temp file + rename).
    Existing order is preserved; formatting is 2-space-indented JSON with a trailing newline."""
    backup = None
    if path.exists():
        backup = path.with_name(f"{path.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(path, backup)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return backup

def main():
    """CLI entry: collect videos, work out the additions, print the preview, and (with --write) save them."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("directory", help="directory to scan for videos")
    ap.add_argument("--labels", default=None, help="labels file to update (default: labels.json next to this script)")
    ap.add_argument("--write", action="store_true", help="save the changes (default is a preview that changes nothing)")
    ap.add_argument("--verbose", action="store_true", help="also list existing entries that matched no video here")
    a = ap.parse_args()
    path = Path(a.labels).expanduser() if a.labels else fv.SCRIPT_DIR / "labels.json"
    labels = load_labels(path, must_exist=bool(a.labels) and not a.write)
    videos, final = collect_videos(a.directory)
    if not videos: sys.exit(f"No videos found under {a.directory}")
    added, covered, notes, lm = plan_additions(videos, final, labels)
    font = fv.load_font(fv.FONT_PX)

    print(f"Labels file: {path}{'' if path.exists() else '  (does not exist yet; --write will create it)'}")
    print(f"Found {len(videos)} video(s); {len(covered)} already covered, {len(added)} new")
    if final is None: print("NOTE: no final/ subfolder found, so no entry is labeled \"Final\" (frames_videos.py labels the final \"Final\" anyway)")
    for name, key in covered:
        print(f"  covered   {name}  <- '{key}' -> '{labels.get(key, '')}'")
    flagged = 0
    for stem, text in added.items():
        prob = label_problem(text, font)
        flagged += bool(prob)
        print(f"  + add     {stem} -> '{text}'" + (f"   !! {prob}: shorten it" if prob else ""))
    for n in notes: print("WARN:", n)
    unused = [k for k in labels if k not in lm.used]
    print(f"{len(unused)} existing entr{'y' if len(unused) == 1 else 'ies'} not used by this directory (left untouched)")
    if a.verbose:
        for k in unused: print(f"    unused: {k}")

    merged = dict(labels); merged.update(added)       # existing order first, new entries appended
    bad = verify(videos, merged)
    for b in bad: print("ERROR:", b)
    if bad: sys.exit("Verification failed; nothing was written.")
    if not added:
        print("Nothing to add.")
        return
    if not a.write:
        print("\nPreview only. Re-run with --write to save these additions.")
        return
    backup = write_labels(path, merged)
    print(f"\nWrote {len(added)} new entr{'y' if len(added) == 1 else 'ies'} to {path}" + (f" (backup: {backup.name})" if backup else ""))
    if flagged: print(f"{flagged} new label(s) are flagged as too wide: edit them in {path.name} before rendering.")

if __name__ == "__main__":
    main()
