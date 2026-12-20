"""Shared helpers for the Itscrazyworldtour daily Shorts automation."""
import json
import os
import pathlib
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "youtube" / "scripts"
TOPICS = ROOT / "youtube" / "topics.txt"
MUSIC = ROOT / "youtube" / "music"
UPLOADS = ROOT / "youtube" / "uploads.json"
VIDEOS_TS = ROOT / "src" / "data" / "videos.ts"

IST = timezone(timedelta(hours=5, minutes=30))
PUBLISH_HOUR_IST = 9  # every day's Shorts go live at 9:00 AM IST


def load_script(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def save_script(path, data):
    pathlib.Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def ready_scripts():
    """Scripts waiting to be published, in file-name order (the queue order)."""
    out = []
    for p in sorted(SCRIPTS.glob("*.json")):
        d = load_script(p)
        if d.get("format", "short") == "short" and d.get("status") == "ready":
            out.append(p)
    return out


def next_publish_time(now=None):
    """Next 9:00 AM IST that is at least 20 minutes away, as an aware UTC datetime."""
    now = now or datetime.now(timezone.utc)
    t = now.astimezone(IST).replace(hour=PUBLISH_HOUR_IST, minute=0, second=0, microsecond=0)
    while t - now < timedelta(minutes=20):
        t += timedelta(days=1)
    return t.astimezone(timezone.utc)


def load_uploads():
    if UPLOADS.exists():
        return json.loads(UPLOADS.read_text(encoding="utf-8"))
    return []


def save_uploads(rows):
    UPLOADS.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def gh_output(key, value):
    f = os.environ.get("GITHUB_OUTPUT")
    if f:
        with open(f, "a", encoding="utf-8") as fh:
            fh.write(f"{key}={value}\n")
    print(f"{key}={value}")
