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
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from common import SCRIPTS, load_script, ready_scripts  # noqa: E402
from render import pixabay_search  # noqa: E402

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
    key, cache, report = os.environ["PIXABAY_API_KEY"], {}, {}
    for p in paths:
        s = load_script(p)
        country = s.get("country") or "Australia"
        queries = list(dict.fromkeys(q for x in s["sections"] for q in x.get("footage_query", [])))
        queries += [f"{q} {country}" for q in queries if country.lower() not in q.lower()]
        found = {}
        for q in queries:
            if (q, country) not in cache:
                cache[q, country] = pixabay_search(q, key, country)
                time.sleep(0.7)  # Pixabay allows 100 requests a minute
            for h in cache[q, country]:
                found.setdefault(h["id"], {**h, "query": q})
        hits = list(found.values())[:PER_SCRIPT]
        report[s["id"]] = [{k: h[k] for k in ("id", "tags", "query", "portrait")} for h in hits]
        print(f"{s['id']}: {len(found)} clips")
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
            draw.text((x + 4, y + CELL[1] - 16), f"{h['id']}  {h['query']}"[:46], fill="white")
        sheet.save(out / f"{s['id']}.jpg", quality=80)
    (out / "clips.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
