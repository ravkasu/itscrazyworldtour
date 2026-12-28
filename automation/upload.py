"""Upload rendered Shorts to YouTube as private with publishAt = next 9:00 AM IST.

Needs secrets YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN (the channel
account trendyrocks23 signs in once to make the refresh token).
Marks each script "uploaded" and records it in youtube/uploads.json.

Every Short's description also gets a link to the latest long-form tour of
its country (long-form watch hours are what count for monetization).
With --long, uploads the weekly tour (out/*.meta.json from longform.py) plus
its thumbnail, and marks its chapter scripts "in_long".

Usage: python upload.py --dir out [--long] [--dry-run]
"""
import argparse
import json
import os
import pathlib
import re
from datetime import datetime, timedelta, timezone

import music
from common import SCRIPTS, load_script, load_uploads, next_publish_time, save_script, save_uploads

TRAVEL_CATEGORY = "19"


def youtube_client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials(
        None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token",
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def safe_tags(tags, budget=480):
    """YouTube rejects the whole upload (400 invalidTags) if tags total over 500 characters.
    It counts a comma between tags and quotes around any tag with a space; < and > are banned."""
    out, used = [], 0
    for t in tags:
        t = " ".join(str(t).replace("<", "").replace(">", "").split())[:100]
        if not t or t.lower() in (o.lower() for o in out):
            continue
        cost = len(t) + (2 if " " in t else 0) + (1 if out else 0)
        if used + cost > budget:
            break
        out.append(t)
        used += cost
    return out


def long_link(uploads, country):
    longs = [u for u in uploads if u.get("format") == "long" and u.get("country") == country]
    return f"https://youtu.be/{longs[-1]['youtube_id']}" if longs else None


def with_tour_link(description, link, country):
    if not link or link in description:
        return description
    line = f"▶️ Watch the full {country} tour in 4K: {link}"
    head, sep, rest = description.partition("\n\n")
    return f"{head}\n\n{line}{sep}{rest}" if sep else f"{description}\n\n{line}"


OTHER_CHANNELS = """✨ Our other channels:
📖 Animated stories: @Kathaversetvstudio
🙏 Bhakti: @VISTROch"""


def with_channels(description):
    """Name the owner's other two channels above the hashtags. @handles, because web links are
    not clickable in Shorts descriptions. YouTube only: social.py builds its captions without it."""
    if OTHER_CHANNELS in description:
        return description
    head, sep, tags = description.rpartition("\n\n")
    if not (sep and tags.lstrip().startswith("#")):
        head, tags = description, ""
    return "\n\n".join(x for x in (head, OTHER_CHANNELS, tags) if x)


def described(script, meta):
    """The script's description, plus the credits its photos' licences ask for."""
    credits = re.sub(r"[<>]", "", meta.get("photo_credits", ""))  # YouTube refuses angle brackets
    if script.get("photos") and not credits:
        raise ValueError(f"{script['id']}: photo credits missing, not posting.")
    head, sep, hashtags = script["description"].rpartition("\n\n")
    return f"{head}\n\n{credits}{sep}{hashtags}" if credits else script["description"]


def send(yt, body, mp4):
    from googleapiclient.http import MediaFileUpload

    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(mp4), mimetype="video/mp4", chunksize=-1, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]


def upload_long(args, yt, uploads, publish_iso):
    done = {u["script_id"] for u in uploads}
    for mf in sorted(pathlib.Path(args.dir).glob("*.meta.json")):
        meta = json.loads(mf.read_text(encoding="utf-8"))
        if meta["id"] in done:
            print(f"skip {meta['id']}: already uploaded")
            continue
        body = {
            "snippet": {"title": meta["title"][:100], "description": music.with_credits(with_channels(meta["description"]), meta.get("music")),
                        "tags": safe_tags(meta["tags"]), "categoryId": TRAVEL_CATEGORY, "defaultLanguage": "en"},
            "status": {"privacyStatus": "private", "publishAt": publish_iso,
                       "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False},
        }
        print(f"{meta['id']}: publish at {publish_iso} | {meta['title']} | {meta['duration']}s")
        if args.dry_run:
            continue
        mp4 = mf.with_name(meta["id"] + ".mp4")
        vid = send(yt, body, mp4)
        print(f"  uploaded: https://youtu.be/{vid}")
        jpg = mf.with_name(meta["id"] + ".jpg")
        if jpg.exists():
            from googleapiclient.http import MediaFileUpload
            try:
                yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(jpg), mimetype="image/jpeg")).execute()
                print("  thumbnail set")
            except Exception as e:  # channel may not be verified for custom thumbnails
                print(f"::warning::thumbnail not set: {e}")
        for sid in meta["chapters"]:
            spath = SCRIPTS / f"{sid}.json"
            if spath.exists():
                sc = load_script(spath)
                sc["in_long"] = meta["id"]
                save_script(spath, sc)
        uploads.append({
            "script_id": meta["id"], "youtube_id": vid, "publish_at": publish_iso, "format": "long",
            "title": meta["title"], "country": meta["country"], "site_title": meta["site_title"],
            "music": meta.get("music", []),
            "on_site": False, "uploaded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
        save_uploads(uploads)


SHORTS_PER_DAY = int(os.environ.get("SHORTS_PER_DAY", "3"))


def short_slot(uploads):
    """First 9:00 AM IST slot that still has room for a Short (3 per day)."""
    slot = next_publish_time()
    while True:
        iso = slot.strftime("%Y-%m-%dT%H:%M:%SZ")
        taken = sum(1 for u in uploads if u.get("format") != "long" and not u.get("private") and u.get("publish_at") == iso)
        if taken < SHORTS_PER_DAY:
            return iso
        slot += timedelta(days=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="out")
    ap.add_argument("--long", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    publish_at = next_publish_time()
    publish_iso = publish_at.strftime("%Y-%m-%dT%H:%M:%SZ")
    videos = sorted(pathlib.Path(args.dir).glob("*.mp4"))
    if not videos:
        raise SystemExit("No rendered videos found.")
    yt = None if args.dry_run else youtube_client()
    uploads = load_uploads()
    if args.long:
        return upload_long(args, yt, uploads, publish_iso)
    done = {u["script_id"] for u in uploads}

    for mp4 in videos:
        sid = mp4.stem
        spath = SCRIPTS / f"{sid}.json"
        script = load_script(spath)
        if sid in done or script.get("status") != "ready":
            print(f"skip {sid}: already uploaded")
            continue
        publish_iso = short_slot(uploads)
        meta_file = mp4.with_suffix(".json")
        meta = json.loads(meta_file.read_text()) if meta_file.exists() else {}
        tracks = meta.get("music")
        tracks = tracks if isinstance(tracks, list) else []  # older renders stored a file name
        body = {
            "snippet": {
                "title": script["title"][:100],
                "description": music.with_credits(
                    with_channels(with_tour_link(
                        described(script, meta), long_link(uploads, script.get("country", "Australia")),
                        script.get("country", "Australia"))), tracks),
                "tags": safe_tags(script.get("tags", [])),
                "categoryId": TRAVEL_CATEGORY,
                "defaultLanguage": script.get("language", "en"),
            },
            "status": {
                "privacyStatus": "private",
                "publishAt": publish_iso,
                "selfDeclaredMadeForKids": False,
                "containsSyntheticMedia": bool(script.get("contains_synthetic_media", False)),
            },
        }
        print(f"{sid}: publish at {publish_iso} | {body['snippet']['title']}")
        if args.dry_run:
            continue
        vid = send(yt, body, mp4)
        print(f"  uploaded: https://youtube.com/shorts/{vid}")
        script.update(status="uploaded", youtube_id=vid, publish_at=publish_iso)
        if meta.get("photo_credits"):
            script["photo_credits"] = meta["photo_credits"]  # social.py needs them for its captions
        save_script(spath, script)
        uploads.append({
            "script_id": sid, "youtube_id": vid, "publish_at": publish_iso,
            "title": script["title"], "country": script.get("country", "Australia"),
            "site_title": script.get("site_title", ""), "on_site": False, "music": tracks,
            "uploaded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
        save_uploads(uploads)
        if meta:
            used_file = SCRIPTS.parent / "used_clips.json"
            used = json.loads(used_file.read_text()) if used_file.exists() else []
            used += [c for c in meta.get("pixabay_ids", []) if c not in used]
            used_file.write_text(json.dumps(used) + "\n")


if __name__ == "__main__":
    main()
