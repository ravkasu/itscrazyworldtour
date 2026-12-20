"""Upload rendered Shorts to YouTube as private with publishAt = next 9:00 AM IST.

Needs secrets YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN (the channel
account trendyrocks23 signs in once to make the refresh token).
Marks each script "uploaded" and records it in youtube/uploads.json.

Usage: python upload.py --dir out [--dry-run]
"""
import argparse
import os
import pathlib
from datetime import datetime, timezone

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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="out")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    publish_at = next_publish_time()
    publish_iso = publish_at.strftime("%Y-%m-%dT%H:%M:%SZ")
    videos = sorted(pathlib.Path(args.dir).glob("*.mp4"))
    if not videos:
        raise SystemExit("No rendered videos found.")
    yt = None if args.dry_run else youtube_client()
    uploads = load_uploads()
    done = {u["script_id"] for u in uploads}

    from googleapiclient.http import MediaFileUpload  # noqa: E402 (only needed for real runs)

    for mp4 in videos:
        sid = mp4.stem
        spath = SCRIPTS / f"{sid}.json"
        script = load_script(spath)
        if sid in done or script.get("status") != "ready":
            print(f"skip {sid}: already uploaded")
            continue
        body = {
            "snippet": {
                "title": script["title"][:100],
                "description": script["description"][:5000],
                "tags": script.get("tags", []),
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
        req = yt.videos().insert(part="snippet,status", body=body,
                                 media_body=MediaFileUpload(str(mp4), mimetype="video/mp4", chunksize=-1, resumable=True))
        resp = None
        while resp is None:
            _, resp = req.next_chunk()
        vid = resp["id"]
        print(f"  uploaded: https://youtube.com/shorts/{vid}")
        script.update(status="uploaded", youtube_id=vid, publish_at=publish_iso)
        save_script(spath, script)
        uploads.append({
            "script_id": sid, "youtube_id": vid, "publish_at": publish_iso,
            "title": script["title"], "country": script.get("country", "Australia"),
            "site_title": script.get("site_title", ""), "on_site": False,
            "uploaded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
        save_uploads(uploads)


if __name__ == "__main__":
    main()
