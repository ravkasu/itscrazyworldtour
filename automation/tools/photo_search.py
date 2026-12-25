"""Contact sheets of Wikimedia Commons photos a script could use, to choose from by eye.

Usage: python tools/photo_search.py --out ../audit --ids id1 id2
"""
import argparse
import collections
import io
import json
import pathlib
import sys
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import photos  # noqa: E402
from common import SCRIPTS, load_script  # noqa: E402
from footage import place_names  # noqa: E402

CELL, COLS, PER_SCRIPT, MIN_HEIGHT = 340, 6, 36, 1900


def picture(p):
    try:
        im = Image.open(io.BytesIO(photos.get(p["thumb"]).content)).convert("RGB")
        im.thumbnail((CELL, CELL - 20))
        return im
    except Exception as e:  # noqa: BLE001
        print(f"  no picture for {p['title']}: {type(e).__name__}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--ids", nargs="+", required=True)
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {}
    for sid in a.ids:
        found = {}
        for q in place_names(load_script(SCRIPTS / f"{sid}.json")):
            for p in photos.in_categories(q):
                found.setdefault(p["title"], p)
        ok = [p for p in found.values() if photos.allowed(p) and p["h"] >= MIN_HEIGHT]
        print(f"{sid} {place_names(load_script(SCRIPTS / f'{sid}.json'))}: {len(found)} photos, {len(ok)} free to use and large enough")
        print("  licences:", dict(collections.Counter(p["licence"] for p in found.values())))
        report[sid] = ok = ok[:PER_SCRIPT]
        if not ok:
            continue
        sheet = Image.new("RGB", (CELL * COLS, CELL * -(-len(ok) // COLS)))
        draw = ImageDraw.Draw(sheet)
        with ThreadPoolExecutor(2) as pool:
            for n, im in enumerate(pool.map(picture, ok)):
                x, y = n % COLS * CELL, n // COLS * CELL
                if im:
                    sheet.paste(im, (x, y))
                draw.text((x + 4, y + CELL - 16), f"{n} {ok[n]['title'][5:]}"[:52].encode("latin-1", "replace").decode("latin-1"), fill="white")
        sheet.save(out / f"{sid}.jpg", quality=82)
    (out / "photos.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
