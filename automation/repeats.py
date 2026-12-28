"""Keep every place on the channel once.

A queued script is skipped when a video on the channel already names its place, or when its
video is made and waits for the owner's approval (youtube/waiting_review.json).
youtube/on_channel.json lists the videos public on 28 Dec 2026, most of them older than this
pipeline; later ones come from uploads.json and the channel's own feed.
"""
import difflib
import json
import re

import requests

from common import ROOT, load_uploads

ON_CHANNEL = ROOT / "youtube" / "on_channel.json"
WAITING = ROOT / "youtube" / "waiting_review.json"
FEED = "https://www.youtube.com/feeds/videos.xml?channel_id=UC7p4xSf-jGEFBh7QfZqrtSQ"


def waiting():
    return set(json.loads(WAITING.read_text(encoding="utf-8"))) if WAITING.exists() else set()


def newest_titles():
    """Titles of the channel's latest videos, also ones uploaded by hand. Empty when YouTube refuses."""
    try:
        r = requests.get(FEED, timeout=20)
        r.raise_for_status()
        return re.findall(r"<media:title>(.*?)</media:title>", r.text)
    except requests.RequestException as e:
        print(f"::warning::could not read the channel's newest videos: {type(e).__name__}")
        return []


def channel_titles():
    listed = json.loads(ON_CHANNEL.read_text(encoding="utf-8")) if ON_CHANNEL.exists() else []
    return [v["title"] for v in listed] + [u["title"] for u in load_uploads()] + newest_titles()


def names(script):
    """Names that mean this place: its place_tags, or the first word of its topic ("ranakpur-jain-temple")."""
    return [n.lower() for n in script.get("place_tags") or script.get("topic", "").split("-")[:1] if n]


def on_channel(script, titles):
    """The title of a video that already shows this script's place, or None. Allows for spelling:
    Rameswaram is Rameshwaram."""
    for title in titles:
        text = " ".join(re.findall(r"[a-z0-9]+", title.lower()))
        for name in names(script):
            if re.search(rf"\b{re.escape(name)}\b", text):
                return title
            if " " not in name and len(name) >= 8 and difflib.get_close_matches(name, text.split(), n=1, cutoff=0.93):
                return title
    return None
