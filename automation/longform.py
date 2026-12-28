"""Build the weekly long-form country tour (16:9) from the week's Short scripts.

Why: YouTube Partner Program counts long-form watch hours (4,000 in 12 months),
not Shorts views. Each week this stitches every Short script uploaded since the
last tour into one horizontal 1920x1080 video with chapters, fresh landscape
footage (not the Shorts' own clips) and the full narration, then Shorts link
to it so their viewers move on to watch-time.

Writes out/<id>.mp4 and out/<id>.meta.json (title, description, tags, chapter
script ids). Exits 0 with ids= "" when there are too few new chapters.

Usage: python longform.py [--country Australia] [--min-chapters 5] [--max-chapters 24]
"""
import argparse
import asyncio
import json
import os
import pathlib
import re
import tempfile
from datetime import datetime

import music
from common import IST, SCRIPTS, gh_output, load_script
from footage import NoFootage
import photos
from render import photo_clips, clean, pick_clips, probe_duration, render_section, run, tts

W, H = 1920, 1080
FLAGS = {"Australia": "🇦🇺", "Dubai": "🇦🇪", "UAE": "🇦🇪", "India": "🇮🇳"}


def country_of(s):
    return s.get("country") or "Australia"


def place_of(s):
    """'🇦🇺 Melbourne Australia 🚉 | hook | ...' -> 'Melbourne'."""
    head = s["title"].split("|")[0]
    head = "".join(ch for ch in head if ch.isascii()).strip()
    c = country_of(s)
    return head[: -len(c)].strip() if head.endswith(c) else head


def chapters_for(country):
    rows = []
    for p in sorted(SCRIPTS.glob("*.json")):
        s = load_script(p)
        if s.get("format", "short") != "short" or country_of(s) != country:
            continue
        if s.get("status") == "uploaded" and not s.get("in_long"):
            rows.append(s)
    return rows


def chapter_sections(s):
    """The spoken parts of a chapter: the place's longer story when it has one (legend, history,
    how to visit), else the Short's lines. Much more watch time than the Short's lines."""
    secs = [x for x in s["sections"] if x.get("narration")]
    if not s.get("long_narration"):
        return [{**x, "duration": 7} for x in secs]
    qs = list(dict.fromkeys(q for x in s["sections"] for q in x.get("footage_query", [])))
    return [{"id": f"p{j}", "narration": para,
             "on_screen_text": secs[0].get("on_screen_text", []) if j == 0 else [], "footage_query": qs}
            for j, para in enumerate(s["long_narration"])]


def stamp(sec):
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def build_meta(country, chapters, marks, vid_id, total):
    flag = FLAGS.get(country, "🌍")
    places = [place_of(s) for s in chapters]
    n = len(places)
    sacred = country == "India"
    if sacred:
        # Each video names its own temples, so the three a week never share a title.
        title = f"{flag} {places[0]}, {places[1]} & {n - 2} More Sacred Temples 🕉️ | Divine 4K Aerial Yatra 🙏"
        if len(title) > 100:
            title = f"{flag} {places[0]} & {n - 1} More Sacred Temples of India 🕉️ | 4K Aerial Yatra 🙏"
    else:
        title = f"{flag} {country} in 4K 🌏 | {n} Places You Must See | Cinematic Aerial Travel Tour #4k"
    lines = [
        (f"{flag} A divine 4K aerial yatra to {n} of India's most sacred temples and pilgrim sites, "
         f"from {places[0]} to {places[-1]}. 🙏" if sacred else
         f"{flag} {n} of {country}'s most incredible places in one cinematic 4K tour, "
         f"from {places[0]} to {places[-1]}."),
        "",
        ("Every stop comes with its story, where it is and the best time for darshan." if sacred else
         "Every stop comes with where it is, a fact most people don't know, and the best time to visit."),
        "",
        "⏱️ Chapters",
    ]
    lines += [f"{stamp(t)} {name}" for t, name in marks]
    lines += [
        "",
        "Experience the magic of travel from above. Sit back and explore the world with us.",
        "",
        f"📍 Location: {', '.join(places)}, {country}",
        "🌍 Travel • Nature • Adventure • Wildlife",
        "",
        "Subscribe to itscrazyworldtour for more incredible destinations around the world!",
        "",
        "#travel #4k #viral #travelvlog",
        ("#harharmahadev #incredibleindia #temple " if sacred else "")
        + f"#{country.lower().replace(' ', '')} #{country.lower().replace(' ', '')}travel "
        + " ".join("#" + "".join(ch for ch in p.lower() if ch.isalnum()) for p in places[:8]),
    ]
    if sacred:
        tags = ["Indian temples", "sacred temples of India", "temple aerial 4k", "Jyotirlinga", "Har Har Mahadev",
                "pilgrimage India", "spiritual India", "yatra", "Incredible India", "itscrazyworldtour"]
    else:
        tags = []
    tags += [f"{country} travel", f"{country} 4k", f"{country} tour", f"places to visit in {country}",
            f"{country} travel guide", f"{country} aerial", "4k travel", "cinematic travel video",
            "drone footage", "travel documentary", "itscrazyworldtour"]
    tags += [f"{p} {country}" for p in places]
    total_len, kept = 0, []
    for t in tags:  # YouTube caps tags at 500 characters
        if total_len + len(t) + 1 > 480:
            break
        kept.append(t)
        total_len += len(t) + 1
    return {
        "id": vid_id, "format": "long", "country": country, "title": title[:100],
        "description": "\n".join(lines)[:5000], "tags": kept, "duration": round(total, 1),
        "chapters": [s["id"] for s in chapters], "places": places,
        "site_title": f"{n} sacred temples of India in 4K" if sacred else f"{country} in 4K: {n} places you must see",
    }


def thumbnail(mp4, jpg, country, n, marks):
    """1280x720 frame from the first place with big bold text (custom thumbnails lift CTR)."""
    at = (marks[1][0] + 2) if len(marks) > 1 else 5
    big = (marks[1][1].upper() if len(marks) > 1 and len(marks[1][1]) <= 16 else "SACRED INDIA") if country == "India" else country.upper()
    big = re.sub(r"[^A-Za-z0-9 ]", "", big)  # drawtext-safe
    small = f"{n} TEMPLES IN 4K" if country == "India" else f"{n} PLACES IN 4K"
    font = os.environ.get("FONT_FILE", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    vf = (f"scale=1280:720,eq=saturation=1.3:contrast=1.1,"
          f"drawtext=fontfile={font}:text='{big}':fontsize={min(170, int(1150 / (0.62 * len(big))))}:fontcolor=yellow"
          f":borderw=10:bordercolor=black:x=60:y=50,"
          f"drawtext=fontfile={font}:text='{small}':fontsize=84:fontcolor=white:borderw=8:bordercolor=black:x=64:y=250")
    run(["ffmpeg", "-y", "-ss", f"{at:.1f}", "-i", str(mp4), "-frames:v", "1", "-vf", vf, "-q:v", "2", str(jpg)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--country", default="Australia")
    ap.add_argument("--min-chapters", type=int, default=5)
    ap.add_argument("--max-chapters", type=int, default=24)
    ap.add_argument("--out", default="../out")
    args = ap.parse_args()

    key = os.environ["PIXABAY_API_KEY"]
    vid_id = f"{args.country.lower()[:3]}-long-{datetime.now(IST):%Y%m%d}"
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as t:
        tmp = pathlib.Path(t)
        # Only places we have real footage of become chapters; the others wait for a later video.
        chapters, picked, used = [], [None], set()
        for s in chapters_for(args.country):
            if len(chapters) == args.max_chapters:
                break
            try:
                picked.append(pick_clips({**s, "sections": chapter_sections(s)}, key, tmp, portrait=False, used=used,
                                         prefix=f"c{len(picked)}_", long=True))
                chapters.append(s)
            except NoFootage as e:
                if not s.get("photos"):
                    print(f"::notice::{s['id']} left out: {e}")
                    continue
                # No real video of this place: use its checked real photos (the same ones its Short
                # used), slowly moving, repeated in turn across the longer chapter.
                secs = chapter_sections(s)
                ph = s["photos"]
                cycled = [{**ph[j % len(ph)], "move": "out" if (j // len(ph)) % 2 else ph[j % len(ph)].get("move", "in")}
                          for j in range(len(secs))]
                timed = [{**x, "duration": len(x["narration"].split()) / 2.5 + 1.5} for x in secs]
                try:
                    picked.append(photo_clips({**s, "sections": timed, "photos": cycled}, tmp, w=W, h=H,
                                              prefix=f"c{len(picked)}p"))
                except NoFootage as e:
                    print(f"::notice::{s['id']} left out: {e}")
                    continue
                chapters.append(s)
                print(f"::notice::{s['id']}: no video footage, using its {len(ph)} real photos")
        if len(chapters) < args.min_chapters:
            print(f"::notice::Only {len(chapters)} new {args.country} places with real footage "
                  f"(need {args.min_chapters}); nothing to build.")
            gh_output("ids", "")
            return
        parts, marks, clock, k = [], [], 0.0, 0
        segments = []  # (track, start in track, from, to): each temple gets its own music
        sacred = args.country == "India"
        intro = {"id": "intro",
                 "on_screen_text": ([f"{len(chapters)} sacred temples", "of India in 4K 🙏"] if sacred
                                    else [f"{args.country} in 4K", f"{len(chapters)} places you must see"]),
                 "narration": (f"Join us on a divine aerial yatra to {len(chapters)} of India's most sacred temples. "
                               "Stay to the end for the most breathtaking one." if sacred else
                               f"Here are {len(chapters)} places in {args.country} you have to see at least once. "
                               f"Stay to the end for the most surprising one."),
                 "footage_query": (["india temple aerial", "ganga aarti", "varanasi ghats", "hindu temple"] if sacred else
                                   [f"{args.country} aerial", f"{args.country} landscape", f"{args.country} drone"])}
        picked[0] = pick_clips({"sections": [intro], "country": args.country}, key, tmp, portrait=False, used=used,
                               prefix="intro", long=True)
        for n, s in enumerate([{"id": "intro", "sections": [intro]}] + chapters):
            if n:
                marks.append((clock, place_of(s)))
            else:
                marks.append((0, "Intro"))
            secs = chapter_sections(s)
            clips = picked[n]
            if n:  # chapter title card text on the first section of each place
                secs = [dict(secs[0], on_screen_text=[f"{n}. {place_of(s)}"] + secs[0].get("on_screen_text", [])[1:2])] + secs[1:]
            voices = [tts(sec["narration"], tmp / f"v{k + i}.mp3") for i, sec in enumerate(secs)]
            durs = [probe_duration(v) + 0.45 for v in voices]
            began = clock
            track = music.choose(s if n else chapters[0], sum(durs) + 0.6 * len(durs) + 12,
                                 [x[0]["id"] for x in segments])
            if track:
                start, durs = music.plan(track, durs, [True] * len(durs), opening=True)
            for i, sec in enumerate(secs):
                parts.append(render_section(sec, clips[i]["path"], voices[i], durs[i], tmp, k, w=W, h=H, text_top=760,
                                            start=clips[i]["start"]))
                clock += probe_duration(parts[-1])  # real length, so music and chapters never drift
                k += 1
            if track:
                segments.append((track, start, began, clock))
            print(f"chapter {n}: {place_of(s) if n else 'Intro'} ends {stamp(clock)}")
        outro = ({"id": "outro", "on_screen_text": ["Which temple is next? 👇", "Subscribe 🙏"],
                  "narration": "Which temple should we visit next? Tell us in the comments, "
                               "and subscribe to it's crazy world tour for more sacred places.",
                  "footage_query": ["ganga aarti", "varanasi ghats sunset", "diya lamps", "hindu temple sunset"]}
                 if sacred else
                 {"id": "outro", "on_screen_text": ["Subscribe for the next country", "itscrazyworldtour"],
                  "narration": "Which one would you visit first? Tell us in the comments, "
                               "and subscribe to it's crazy world tour for the next country.",
                  "footage_query": [f"{args.country} sunset aerial", f"{args.country} beach sunset"]})
        clips = pick_clips({"sections": [outro], "country": args.country}, key, tmp, portrait=False, used=used,
                           prefix="outro", long=True)
        voice = tmp / "vout.mp3"
        voice = tts(outro["narration"], voice)
        dur = probe_duration(voice) + 1.5
        parts.append(render_section(outro, clips[0]["path"], voice, dur, tmp, k, w=W, h=H, text_top=760))
        clock += dur

        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts))
        joined = tmp / "joined.mp4"
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
        total = probe_duration(joined)
        mp4 = out / f"{vid_id}.mp4"
        if segments:
            if segments[-1][3] >= clock - dur - 0.01:  # the last temple's music carries on under the goodbye
                segments[-1] = segments[-1][:3] + (total,)
            music.mix(joined, segments, True, total, mp4, tmp)
        else:
            run(["ffmpeg", "-y", "-i", str(joined), "-c", "copy", "-movflags", "+faststart", str(mp4)])

    thumbnail(mp4, out / f"{vid_id}.jpg", args.country, len(chapters), marks)
    meta = build_meta(args.country, chapters, marks, vid_id, total)
    shown = {}
    for clips in picked:
        for c in clips or []:
            if c.get("photo"):
                shown.setdefault(c["photo"]["title"], c["photo"])
    if shown:  # the photos' licences require credit
        meta["photo_credits"] = photos.credit_lines(list(shown.values()))
        head, sep, tags = meta["description"].rpartition("\n\n")
        meta["description"] = f"{head}\n\n{meta['photo_credits']}{sep}{tags}"[:5000]
    meta["music"] = music.record(segments)
    (out / f"{vid_id}.music.txt").write_text(music.sheet(meta["music"]) + "\n", encoding="utf-8")
    (out / f"{vid_id}.meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(f"rendered {mp4} ({stamp(total)}) with {len(chapters)} chapters")
    gh_output("ids", vid_id)


if __name__ == "__main__":
    main()
