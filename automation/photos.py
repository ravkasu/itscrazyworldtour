"""Real photos of a place from Wikimedia Commons, for places without real video.

Only photos under CC0, public domain or CC BY are used: they allow commercial use
and changes, and CC BY needs a credit line (credit_lines). CC BY-SA is left out because its
share-alike terms could reach the whole video. A script lists the photos it uses,
each looked at by eye first, in "photos", one per section. tools/photo_store.py saves them in
youtube/photos, and videos are made only from those saved copies.
"""
import hashlib
import html
import json
import re
import time

import requests

from common import ROOT
from footage import NoFootage

STORE = ROOT / "youtube" / "photos"
DETAILS = STORE / "photos.json"  # title -> author, licence and page, for the credits
API = "https://commons.wikimedia.org/w/api.php"
HEADERS = {"User-Agent": "travel-video-photo-tool/1.0 (python-requests)"}  # Commons refuses requests without one
FREE = re.compile(r"^(cc0|public domain|pd\b|cc by \d)", re.I)  # "CC BY-SA 4.0" does not match


def get(url, **kw):
    """One polite request: a pause before each, and a wait as long as Commons asks when it is busy."""
    for _ in range(4):
        time.sleep(1.5)
        r = requests.get(url, headers=HEADERS, timeout=60, **kw)
        if r.status_code != 429:
            break
        after = r.headers.get("Retry-After", "")
        time.sleep(min(int(after) if after.isdigit() else 20, 90))
    r.raise_for_status()
    return r


def _text(meta, key):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", (meta.get(key) or {}).get("value", "")))).strip()


def _ask(**params):
    for wait in (10, 20, 30, 45, 60, 0):
        data = get(API, params={"action": "query", "format": "json", "formatversion": 2, **params}).json()
        if "error" not in data:
            return data
        time.sleep(wait)  # Commons answers 200 with an error when it is too busy
    raise RuntimeError(f"Commons: {data['error'].get('info')}")


def _photos(params, width):
    data = _ask(prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=width, **params)
    out = []
    for p in data.get("query", {}).get("pages", []):
        info = (p.get("imageinfo") or [None])[0]
        if not info or info.get("mime") != "image/jpeg":
            continue
        m = info.get("extmetadata", {})
        out.append({"title": p["title"], "w": info["width"], "h": info["height"],
                    "url": info["url"], "thumb": info.get("thumburl"), "page": info["descriptionurl"],
                    "licence": _text(m, "LicenseShortName"), "licence_url": _text(m, "LicenseUrl"),
                    "author": _text(m, "Artist") or "unknown author", "about": _text(m, "ImageDescription"),
                    "categories": _text(m, "Categories"), "restrictions": _text(m, "Restrictions")})
    return out


def allowed(photo):
    return bool(FREE.match(photo["licence"]))


def search(query, width=400):
    """Photos marked public domain / CC0 or CC BY that match the words."""
    return [p for lic in ("unrestricted", "attribution") for p in _photos({
        "generator": "search", "gsrsearch": f"{query} filetype:bitmap haslicense:{lic}",
        "gsrnamespace": 6, "gsrlimit": 50}, width)]


def in_categories(name, width=400, most=8):
    """Photos filed under Commons categories whose name starts with `name`. Works when search is down."""
    start = name[:1].upper() + name[1:]
    cats = {c["category"]: c.get("files", 0) for start in dict.fromkeys((start, name.title()))
            for c in _ask(list="allcategories", acprefix=start, acprop="size", aclimit=60)["query"]["allcategories"]}
    cats = {c: n for c, n in cats.items() if n}
    # temple categories first, then the fullest
    best = sorted(cats, key=lambda c: (not re.search("temple|mandir|kovil|gurdwara|memorial|rock", c, re.I), -cats[c]))[:most]
    print(f"  {name}: {best}")
    return [p for c in best for p in _photos({"generator": "categorymembers", "gcmtitle": f"Category:{c}",
                                              "gcmtype": "file", "gcmlimit": 50}, width)]


def stored_path(title):
    return STORE / (hashlib.sha1(title.replace("_", " ").encode()).hexdigest()[:16] + ".jpg")


def details():
    return json.loads(DETAILS.read_text(encoding="utf-8")) if DETAILS.exists() else {}


def remember(found):
    keep = ("title", "page", "licence", "licence_url", "author", "url", "w", "h")
    known = {**details(), **{p["title"]: {k: p[k] for k in keep} for p in found}}
    STORE.mkdir(exist_ok=True)
    DETAILS.write_text(json.dumps(known, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def stored(choices):
    """The saved photos, in order. Holds the video back if one is missing or its licence doesn't allow this use."""
    known, out = details(), []
    for c in choices:
        p, path = known.get(c["file"].replace("_", " ")), stored_path(c["file"])
        if not p or not path.exists() or not allowed(p):
            raise NoFootage(f"{c['file']} is not saved in youtube/photos")
        out.append({**p, "path": path})
    return out


def credit_lines(photos):
    lines = ["📷 Photos (cropped, with motion added):"]
    for p in photos:
        lines.append(f"{p['title'][5:].rsplit('.', 1)[0]} by {p['author']}, {p['licence']} {p['licence_url']} {p['page']}")
    return "\n".join(" ".join(x.split()) for x in lines)
