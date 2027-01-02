"""Post Shorts that are already live on YouTube to the Facebook Page and Instagram as Reels.

Needs the secret META_ACCESS_TOKEN: a Page access token (or a system user token)
that can publish to the Page and its linked Instagram professional account.
youtube/social.json names the one Page and Instagram account allowed; if the
token belongs to any other account, nothing is posted.

Only Shorts with a recorded music licence are posted, and the credit goes in the
caption. A Short already on the account (for example posted by hand) is skipped.
Posts are recorded in youtube/social_posts.json.

Usage: python social.py [--check] [--dry-run]
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone

import requests

import music
from common import ROOT, SCRIPTS, load_script, load_uploads
from upload import described

API = "https://graph.facebook.com/v25.0"
CONFIG = ROOT / "youtube" / "social.json"
POSTS = ROOT / "youtube" / "social_posts.json"
REPO = os.environ.get("GITHUB_REPOSITORY", "ravkasu/itscrazyworldtour")
BACKLOG = ROOT / "youtube" / "social_backlog.json"  # older Shorts to post too, with their new music
PER_RUN = int(os.environ.get("PER_RUN", "5"))  # videos per run, so a backlog goes out over a day or two and not all at once
CAPTION_LIMIT = 2200  # Instagram
HASHTAG_LIMIT = 5  # Instagram, per post or reel since December 2025
YOUTUBE_ONLY = {"#shorts", "#monetization"}
# From the owner's list of popular hashtags (2 Jan 2027), only those that are true for a travel video.
POPULAR = ["#viral", "#reels", "#trending", "#fyp", "#explorepage", "#foryourpage"]
GENERAL = {"#4k", "#4ktravel", "#worldwide", "#globalreach", "#worldtour", "#travel", "#nature", *POPULAR}
# Meta stops recommending realistic AI videos that don't carry its "AI info" label. Scripts say so with
# "contains_synthetic_media": true. The label can only be set while posting, not added later through the API.
AI_LABEL = {True: {"is_ai_generated": "true"}, False: {}}


class MetaError(RuntimeError):
    pass


def call(method, url, token, **kw):
    """One Meta API call. The token travels in a header so it never shows up in a logged URL."""
    headers = {"Authorization": f"OAuth {token}", **kw.pop("headers", {})}
    try:
        r = requests.request(method, url, headers=headers, timeout=300, **kw)
    except requests.RequestException as e:
        raise MetaError(f"network problem: {type(e).__name__}") from None
    try:
        body = r.json()
    except ValueError:
        body = {}
    if not r.ok or "error" in body:
        err = body.get("error", {})
        err = err if isinstance(err, dict) else {"message": str(err)}
        detail = err.get("message") or (body.get("debug_info") or {}).get("message") or "no details"
        raise MetaError(f"HTTP {r.status_code}: {detail} (code {err.get('code')})")
    return body


def connect(token, cfg):
    """The Page token and account ids, only if they are the accounts named in social.json."""
    page = call("GET", f"{API}/{cfg['facebook_page_id']}", token,
                params={"fields": "id,name,access_token,instagram_business_account{id,username}"})
    ig = page.get("instagram_business_account") or {}
    if page["id"] != cfg["facebook_page_id"]:
        raise MetaError("the token belongs to a different Facebook Page")
    if ig.get("username", "").lower() != cfg["instagram_username"].lower():
        raise MetaError(f"Instagram account linked to the Page is {ig.get('username') or 'missing'}, "
                        f"expected {cfg['instagram_username']}")
    return {"token": page.get("access_token", token), "page": page["id"], "page_name": page["name"],
            "ig": ig["id"], "ig_name": ig["username"]}


def hashtags(tags, platform, script_id):
    """Instagram: 3 about the video and 2 popular ones that change from Short to Short. Facebook: all of them."""
    tags = list({t.lower(): t for t in reversed(tags)}.values())[::-1]  # no tag twice
    if platform == "facebook":
        have = {t.lower() for t in tags}
        return tags + [t for t in POPULAR if t not in have]
    about = sorted(tags, key=lambda t: t.lower() in GENERAL)[:HASHTAG_LIMIT - 2]  # the place first
    have = {t.lower() for t in about}
    popular = [t for t in POPULAR if t not in have]
    start = sum(map(ord, script_id)) % len(popular)
    return about + (popular + popular)[start:start + 2]


def caption(script, tracks, platform):
    """The YouTube description without its YouTube-only lines, plus the music credit."""
    lines, tags = [], []
    for line in described(script, script).split("\n"):  # with the photo credits, if it is made of photos
        if line.startswith("#"):
            tags += [t for t in line.split() if t.lower() not in YOUTUBE_ONLY]
            continue
        lines.append(line.replace("Subscribe to itscrazyworldtour", "Follow itscrazyworldtour"))
    body = "\n".join(lines).rstrip() + "\n\n" + " ".join(hashtags(tags, platform, script["id"]))
    text = music.with_credits(body, tracks, limit=CAPTION_LIMIT)
    if platform == "instagram" and len(re.findall(r"#\w+", text)) > HASHTAG_LIMIT:
        raise ValueError(f"more than {HASHTAG_LIMIT} hashtags")
    return text


def words(text):
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def already_there(title, captions):
    """True if a recent post names the same place (the title up to its first |)."""
    place = words(title.split("|")[0])
    return bool(place) and any(place in words(c) for c in captions)


def recent_captions(acc, platform, days=7):
    """Captions of the last week's posts; an older post of the same temple is a different video."""
    if platform == "instagram":
        url, text, when = f"{API}/{acc['ig']}/media", "caption", "timestamp"
    else:
        url, text, when = f"{API}/{acc['page']}/video_reels", "description", "created_time"
    rows = call("GET", url, acc["token"], params={"fields": f"{text},{when}", "limit": 50}).get("data", [])
    since = datetime.now(timezone.utc) - timedelta(days=days)
    return [r.get(text) or "" for r in rows if datetime.strptime(r[when], "%Y-%m-%dT%H:%M:%S%z") > since]


def send_file(url, token, mp4):
    size = mp4.stat().st_size
    with open(mp4, "rb") as fh:
        call("POST", url, token, data=fh, headers={
            "offset": "0", "file_size": str(size), "Content-Type": "application/octet-stream"})


def under_limit(mp4):
    """Instagram takes 25 Mbps at most, and its upload has refused files of 70 MB and more
    ("Request processing failed") while 58 MB went through, so big files are made smaller first."""
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "json",
                                      str(mp4)], check=True, capture_output=True, text=True).stdout)["format"]
    size, seconds = int(info["size"]), float(info["duration"])
    if size <= 50_000_000 and size * 8 / seconds < 25_000_000:
        return mp4
    rate = int(min(16_000_000, 45_000_000 * 8 / seconds))
    out = mp4.with_name(mp4.stem + "-ig.mp4")
    subprocess.run(["ffmpeg", "-y", "-i", str(mp4), "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                    "-maxrate", str(rate), "-bufsize", str(rate), "-pix_fmt", "yuv420p", "-c:a", "copy",
                    "-movflags", "+faststart", str(out)], check=True, capture_output=True)
    return out


def post_instagram(acc, mp4, text, ai=False):
    mp4 = under_limit(mp4)
    c = call("POST", f"{API}/{acc['ig']}/media", acc["token"], data={
        "media_type": "REELS", "upload_type": "resumable", "caption": text, "share_to_feed": "true",
        **AI_LABEL[ai]})["id"]
    send_file(f"https://rupload.facebook.com/ig-api-upload/v25.0/{c}", acc["token"], mp4)
    for _ in range(20):
        status = call("GET", f"{API}/{c}", acc["token"], params={"fields": "status_code"}).get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise MetaError(f"Instagram could not process the video ({status})")
        time.sleep(30)
    else:
        raise MetaError("Instagram was still processing the video after 10 minutes")
    return call("POST", f"{API}/{acc['ig']}/media_publish", acc["token"], data={"creation_id": c})["id"]


def post_facebook(acc, mp4, text, ai=False):
    url = f"{API}/{acc['page']}/video_reels"
    vid = call("POST", url, acc["token"], data={"upload_phase": "start"})["video_id"]
    send_file(f"https://rupload.facebook.com/video-upload/v25.0/{vid}", acc["token"], mp4)
    call("POST", url, acc["token"], data={
        "upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED", "description": text,
        **AI_LABEL[ai]})
    return vid


PLATFORMS = {"instagram": post_instagram, "facebook": post_facebook}


def due(uploads, posts, cfg, now, backlog):
    """Shorts live on YouTube that still miss a platform, oldest first."""
    done = {(p["script_id"], p["platform"]) for p in posts}
    out = []
    for u in uploads:
        live = datetime.strptime(u["publish_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if u.get("format") == "long" or live > now:
            continue
        if u["script_id"] in backlog:
            u = {**u, "music": backlog[u["script_id"]], "remix": True}
        elif u["publish_at"][:10] < cfg["start_from"]:
            continue
        if not u.get("music"):
            print(f"skip {u['script_id']}: no licensed music on record")
            continue
        if u["script_id"] in cfg["hold"]:
            print(f"skip {u['script_id']}: on hold ({cfg['hold'][u['script_id']]})")
            continue
        missing = [p for p in PLATFORMS if (u["script_id"], p) not in done]
        if missing:
            out.append((u, missing))
    return out


def download(script_id, folder):
    """The rendered file from the newest preview or sample release that has it (the same file YouTube got)."""
    rows = json.loads(subprocess.run(["gh", "api", f"repos/{REPO}/releases?per_page=100"],
                                     check=True, capture_output=True, text=True).stdout)
    rows = [r for r in rows if r["tag_name"].startswith(("preview-", "sample-"))]
    for r in sorted(rows, key=lambda r: r["created_at"], reverse=True):
        for a in r["assets"]:
            if a["name"] == f"{script_id}.mp4":
                out = pathlib.Path(folder) / a["name"]
                with open(out, "wb") as fh:
                    subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
                                    f"repos/{REPO}/releases/assets/{a['id']}"], check=True, stdout=fh)
                return out
    raise FileNotFoundError(f"no preview or sample release has {script_id}.mp4")


def voiced(script_id):
    """True for narrated Shorts; aerial ones have no voice."""
    return load_script(SCRIPTS / f"{script_id}.json").get("style") != "aerial"


def remix(mp4, credit, voice):
    """The same picture with the licensed track on record instead of its old sound (a voice is kept)."""
    track = next(t for t in music.library() if t["id"] == credit["id"])
    total = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=duration", "-select_streams",
                                  "v:0", "-of", "csv=p=0", str(mp4)], check=True, capture_output=True, text=True).stdout)
    out = mp4.with_name(mp4.stem + "-music.mp4")
    music.mix(mp4, [(track, credit["starts"][0], 0, total)], voice, total, out, mp4.parent)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="only check the connection, post nothing")
    ap.add_argument("--dry-run", action="store_true", help="show what would be posted; needs no token")
    args = ap.parse_args()

    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    posts = json.loads(POSTS.read_text(encoding="utf-8"))
    backlog = json.loads(BACKLOG.read_text(encoding="utf-8"))
    if args.dry_run:
        for u, missing in due(load_uploads(), posts, cfg, datetime.now(timezone.utc), backlog):
            script = load_script(SCRIPTS / f"{u['script_id']}.json")
            for platform in missing:
                print(f"\n{u['script_id']} -> {platform}\n{caption(script, u['music'], platform)}")
        return
    token = os.environ.get("META_ACCESS_TOKEN", "").strip()
    if not (token and cfg["facebook_page_id"] and cfg["instagram_username"]):
        print("Instagram and Facebook are not connected yet. Nothing posted.")
        if args.check:
            raise SystemExit(1)
        return
    acc = connect(token, cfg)
    print(f"Connected: Facebook Page {acc['page_name']}, Instagram @{acc['ig_name']}")
    if args.check:
        for p in PLATFORMS:
            rows = recent_captions(acc, p, days=3650)
            print(f"{p}: {len(rows)} newest posts readable")
            for c in rows:
                print("  " + c.strip().split("\n")[0][:90])
        return

    failed = False
    todo = due(load_uploads(), posts, cfg, datetime.now(timezone.utc), backlog)[:PER_RUN]
    recent = {p: recent_captions(acc, p) for p in PLATFORMS} if todo else {}
    with tempfile.TemporaryDirectory() as tmp:
        for u, missing in todo:
            sid, mp4 = u["script_id"], None
            for platform in missing:
                row = {"script_id": sid, "platform": platform}
                try:
                    if already_there(u["title"], recent[platform]):
                        print(f"{sid}: already on {platform}, skipped")
                        row["skipped"] = "already on the account"
                    else:
                        script = load_script(SCRIPTS / f"{sid}.json")
                        text = caption(script, u["music"], platform)
                        if mp4 is None:
                            mp4 = download(sid, tmp)
                            if u.get("remix"):
                                mp4 = remix(mp4, u["music"][0], voiced(sid))
                        row["post_id"] = PLATFORMS[platform](acc, mp4, text, bool(script.get("contains_synthetic_media")))
                        print(f"{sid}: posted to {platform}")
                except (MetaError, OSError, ValueError, RuntimeError, StopIteration, subprocess.CalledProcessError) as e:
                    failed = True
                    print(f"::error::{sid} not posted to {platform}: {e}")
                    continue
                row["at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                posts.append(row)
                POSTS.write_text(json.dumps(posts, indent=2) + "\n", encoding="utf-8")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
