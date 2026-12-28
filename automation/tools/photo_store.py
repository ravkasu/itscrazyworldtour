"""Save the photos that scripts list into youtube/photos, so making a video never downloads any.

Each photo is made a little smaller and kept whole, with its licence details in
youtube/photos/photos.json. Photos already saved are left alone. Wikimedia limits downloads, so
this asks for one file at a time, waits as long as it is told to, and can be run again to go on.

Usage: python tools/photo_store.py [--details photos.json ...] [--pause 20]
       (--details: photos.json files written by photo_search.py, to take new photos' details from)
"""
import argparse
import io
import json
import pathlib
import sys
import time

import requests
from PIL import Image, ImageCms, ImageOps

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import photos  # noqa: E402
from common import SCRIPTS, load_script  # noqa: E402

SHORT_SIDE = 2160  # enough for a 1080x1920 or 1920x1080 crop with the slow zoom


def address(p):
    """Wikimedia's ready-made size when that is large enough, else the original."""
    width = next((w for w in (1920, 3840) if w < p["w"] and p["h"] * w / p["w"] >= 1900), None)
    original = p["url"].split("?")[0]
    if not width:
        return original
    name = original.rsplit("/", 1)[1]
    return f"{original.replace('/commons/', '/commons/thumb/', 1)}/{width}px-{name}"


def smaller(raw):
    im = Image.open(io.BytesIO(raw))
    profile = im.info.get("icc_profile")
    im = ImageOps.exif_transpose(im)
    if profile:
        im = ImageCms.profileToProfile(im, io.BytesIO(profile), ImageCms.createProfile("sRGB"), outputMode="RGB")
    scale = min(1, SHORT_SIDE / min(im.size))
    return im.convert("RGB").resize([round(n * scale) for n in im.size], Image.LANCZOS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--details", nargs="+", default=[])
    ap.add_argument("--pause", type=float, default=20)
    a = ap.parse_args()
    new = {p["title"]: p for f in a.details for ps in json.loads(pathlib.Path(f).read_text(encoding="utf-8")).values() for p in ps}
    scripts = [s for s in map(load_script, sorted(SCRIPTS.glob("*.json"))) if s.get("status") in ("ready", "sample")]
    listed = {c["file"].replace("_", " ") for s in scripts for c in s.get("photos", [])}
    photos.remember([p for t, p in new.items() if t in listed])
    known, left = photos.details(), 0
    for script in scripts:
        for c in script.get("photos", []):
            title = c["file"].replace("_", " ")
            to = photos.stored_path(title)
            if to.exists():
                continue
            p = known.get(title)
            if not p or not photos.allowed(p):
                print(f"{script['id']}: {title} has no details, or its licence is not allowed")
                left += 1
                continue
            r = requests.get(address(p), headers=photos.HEADERS, timeout=60)
            if r.ok:
                smaller(r.content).save(to, quality=84)
                print(f"saved {to.name} {title}", flush=True)
            else:
                left += 1
                print(f"{r.status_code} {title}", flush=True)
            after = r.headers.get("Retry-After", "")
            time.sleep(max(a.pause, int(after) if after.isdigit() else 0))
    print(f"{left} photo(s) still to save")


if __name__ == "__main__":
    main()
