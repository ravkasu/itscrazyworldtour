"""Add videos whose publish time has passed to the website's video list.

Runs every morning after 9:00 AM IST. Edits src/data/videos.ts and
youtube/uploads.json; the workflow commits and redeploys the site. Videos named
under "hold" in youtube/social.json are left out until they are taken off it.
"""
import json
from datetime import datetime, timezone

from common import ROOT, VIDEOS_TS, load_uploads, save_uploads, gh_output


def site_title(u):
    if u.get("site_title"):
        return u["site_title"]
    parts = [p.strip() for p in u["title"].split("|")]
    place = "".join(ch for ch in parts[0] if ch.isascii()).strip()
    hook = parts[1] if len(parts) > 1 else ""
    return f"{place}: {hook}" if hook else place


def main():
    now = datetime.now(timezone.utc)
    uploads = load_uploads()
    ts = VIDEOS_TS.read_text(encoding="utf-8")
    hold = json.loads((ROOT / "youtube" / "social.json").read_text(encoding="utf-8"))["hold"]
    added = []
    for u in uploads:
        if u.get("on_site") or u["script_id"] in hold:
            continue
        if datetime.strptime(u["publish_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) > now:
            continue
        if f"id: '{u['youtube_id']}'" not in ts:
            title = site_title(u).replace("\\", "").replace("'", "’")
            added.append(f"  {{ id: '{u['youtube_id']}', title: '{title}', topic: '{u.get('country', 'Australia')}' }},\n")
        u["on_site"] = True
    if added:
        marker = "export const VIDEOS: Video[] = [\n"
        ts = ts.replace(marker, marker + "".join(reversed(added)), 1)  # newest first
        VIDEOS_TS.write_text(ts, encoding="utf-8")
    save_uploads(uploads)
    print(f"added {len(added)} video(s) to the website")
    gh_output("added", str(len(added)))


if __name__ == "__main__":
    main()
