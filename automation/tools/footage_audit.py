"""Contact sheets of the clips each script would be allowed to use, to spot wrong ones by eye.

Usage: python tools/footage_audit.py --out ../audit [--ids id1 id2]   (default: every ready script)
Writes <id>.jpg (portrait clips first, clip id on each) and clips.json with the tags.
Put the ids of wrong clips in youtube/blocked_clips.json.
"""
import argparse
import io
import json
import os
import pathlib
import sys
from concurrent.futures import ThreadPoolExecutor

import requests
from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from common import SCRIPTS, load_script, ready_scripts  # noqa: E402
from render import find_clips  # noqa: E402

CELL, COLS, PER_SCRIPT = (300, 220), 6, 30


def picture(h):
    try:
        im = Image.open(io.BytesIO(requests.get(h["thumb"], timeout=30).content)).convert("RGB")
        im.thumbnail((CELL[0], CELL[1] - 20))
        return im
    except Exception as e:  # noqa: BLE001
        print(f"  no picture for {h['id']}: {type(e).__name__}")
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--ids", nargs="*")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    paths = [SCRIPTS / f"{i}.json" for i in a.ids] if a.ids else ready_scripts()
    key, report = os.environ["PIXABAY_API_KEY"], {}
    used = set(json.loads((SCRIPTS.parent / "used_clips.json").read_text()))
    for p in paths:
        s = load_script(p)
        found = list(find_clips(s, key, portrait=True))
        fresh = [h for h in found if h["id"] not in used]
        print(f"{s['id']}: {len(found)} clips, {len(fresh)} not used yet, {sum(h['duration'] for h in fresh)} s")
        hits = found[:PER_SCRIPT]
        report[s["id"]] = [{k: h[k] for k in ("id", "tags", "portrait", "duration")} for h in hits]
        if not hits:
            continue
        sheet = Image.new("RGB", (CELL[0] * COLS, CELL[1] * -(-len(hits) // COLS)))
        draw = ImageDraw.Draw(sheet)
        with ThreadPoolExecutor(8) as pool:
            pics = list(pool.map(picture, hits))
        for n, h in enumerate(hits):
            x, y = n % COLS * CELL[0], n // COLS * CELL[1]
            if pics[n]:
                sheet.paste(pics[n], (x, y))
            draw.text((x + 4, y + CELL[1] - 16), f"{h['id']}  {h['tags']}"[:46], fill="white")
        sheet.save(out / f"{s['id']}.jpg", quality=80)
    (out / "clips.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
