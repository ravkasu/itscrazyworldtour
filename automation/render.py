"""Render one vertical 1080x1920 Short from a script JSON.

Footage: Pixabay video API (PIXABAY_API_KEY). Voice: edge-tts. Music: a
licensed track matched to the script and cut to its accents (music.py). Text: each section's on_screen_text, burned in with ffmpeg drawtext.

Usage: python render.py <script-id> --out out/<id>.mp4
"""
import argparse
import asyncio
import functools
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

import requests

import music
import photos
from common import SCRIPTS, load_script
from footage import NoFootage, blocked_ids, from_country, place_names, shows_place

W, H, FPS = 1080, 1920, 30
VOICE = os.environ.get("TTS_VOICE", "en-US-AndrewNeural")
FONT = os.environ.get("FONT_FILE", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
HELD_BACK = 3  # exit code: no video made, the workflow moves on to the next script
EMOJI = re.compile("[\U00010000-\U0010FFFF\u2600-\u27BF\uFE0F\u200D\u2B50\u2B06\u2194-\u21FF]")


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def probe_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        check=True, capture_output=True, text=True).stdout
    return float(json.loads(out)["format"]["duration"])


# Extra searches for the intro and goodbye of long videos, which are about the whole country.
BROAD = ["temple", "aerial", "river", "landscape", "city"]


@functools.lru_cache(maxsize=None)
def _pixabay(query, key):
    """One search, paced to stay under Pixabay's limit of 100 a minute."""
    for wait in (0, 30, 60):
        time.sleep(0.65 + wait)
        r = requests.get("https://pixabay.com/api/videos/", params={
            "key": key, "q": query, "per_page": 100, "safesearch": "true", "order": "popular"}, timeout=30)
        if r.status_code != 429:
            break
    r.raise_for_status()
    return r.json().get("hits", [])


def pixabay_search(query, key, country, portrait=True):
    """Clips for this search whose tags say they are from `country`, best shape first."""
    hits_raw = _pixabay(query, key)
    hits, blocked = [], blocked_ids()
    for h in hits_raw:
        if h["id"] in blocked or not from_country(h.get("tags", ""), country):
            continue
        v = h["videos"].get("large") or {}
        if not v.get("url"):
            v = h["videos"].get("medium") or {}
        if v.get("url") and h.get("duration", 0) >= 4:
            tall = v.get("height", 0) > v.get("width", 1)
            hits.append({"id": h["id"], "url": v["url"], "thumb": v.get("thumbnail"), "tags": h.get("tags", ""), "duration": h["duration"],
                         "portrait": tall, "w": v.get("width"), "h": v.get("height")})
    hits.sort(key=lambda x: (x["portrait"] != portrait, -(x["h"] or 0)))
    return hits


def find_clips(script, key, portrait, broad=False):
    """Yields the clips a script may use, best searches first: only its own place when it has one."""
    country = script.get("country") or "Australia"
    places = place_names(script)
    queries = places + [q for sec in script["sections"] for q in sec.get("footage_query") or []]
    queries += [f"{q} {country}" for q in queries if country.lower() not in q.lower()]
    if broad and not places:
        queries += [f"{country} {b}" for b in BROAD]
    seen = set()
    for q in dict.fromkeys(q.lower() for q in queries):
        for h in pixabay_search(q, key, country, portrait):
            if h["id"] not in seen and (not places or shows_place(h["tags"], places)):
                seen.add(h["id"])
                yield h


def chosen_clips(script, key, tmp):
    """The clips a script names itself: each section's "clip" is {"id": Pixabay id, "at": start second, "x": 0-1
    where to crop across, "zoom": over 1 to cut off black edges}. They were picked by eye, and must still come from the script's own place."""
    clips = []
    for i, sec in enumerate(script["sections"]):
        c = sec["clip"]
        time.sleep(0.65)
        r = requests.get("https://pixabay.com/api/videos/", params={"key": key, "id": c["id"]}, timeout=30)
        r.raise_for_status()
        hit = next(iter(r.json().get("hits", [])), None)
        tags = hit.get("tags", "") if hit else ""
        if not hit or c["id"] in blocked_ids() or not from_country(tags, script["country"]) or not shows_place(tags, place_names(script)):
            raise NoFootage(f"clip {c['id']} is gone or not from this place [{tags}]")
        v = hit["videos"].get("large") or {}
        v = v if v.get("url") else hit["videos"]["medium"]
        path = tmp / f"chosen{i}.mp4"
        with requests.get(v["url"], stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(path, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
        clips.append({"path": path, "pixabay_id": c["id"], "start": float(c.get("at", 0)), "x": c.get("x", 0.5), "zoom": c.get("zoom", 1.0)})
        print(f"  section {sec['id']}: pixabay video {c['id']} {v.get('width')}x{v.get('height')} {hit['duration']}s by {hit.get('user')} [{tags}]")
    return clips


def pick_clips(script, key, tmp, portrait=True, used=None, prefix="clip", long=False):
    """A clip and a start time per section, all showing the script's own place.

    Uses a new clip for each section while there are any, then later parts of the clips it has.
    When that runs out it raises NoFootage, so the video is held back instead of showing
    another temple. Chapters of long videos may show a clip twice, but need two different ones.
    """
    used = set() if used is None else used
    fresh = (h for h in find_clips(script, key, portrait, broad=long) if h["id"] not in used)
    mine, clips = [], []  # mine: this video's clips, with how many seconds of each are used
    need_distinct = min(2, len(script["sections"])) if long else 1
    for i, sec in enumerate(script["sections"]):
        need = float(sec.get("duration") or 7)
        clip = next(fresh, None)
        if clip:
            clip = {**clip, "path": tmp / f"{prefix}{i}.mp4", "at": 0.0}
            mine.append(clip)
        else:
            clip = next((c for c in mine if c["at"] + need <= c["duration"]), None)
            if not clip and long and len(mine) >= need_distinct:
                clip = mine[i % len(mine)]
                clip["at"] = 0.0
        if not clip:
            raise NoFootage(f"only {len(mine)} clip(s) of {', '.join(place_names(script)) or script.get('country')}")
        clips.append({"path": clip["path"], "pixabay_id": clip["id"], "start": clip["at"]})
        print(f"  section {sec['id']}: pixabay video {clip['id']} from {clip['at']:.1f}s [{clip['tags']}]")
        clip["at"] += need
    if len(mine) < need_distinct:
        raise NoFootage(f"only {len(mine)} clip(s) of {', '.join(place_names(script))}")
    for clip in mine:
        used.add(clip["id"])
        with requests.get(clip["url"], stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(clip["path"], "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
    return clips


def photo_clips(script, tmp, w=W, h=H, prefix="photo"):
    """One slowly moving clip per section from the script's own photos (see photos.py).

    Each entry of "photos" is {"file": "File:...jpg", "x": 0-1 where to crop across, "move": "in" | "out"}.
    The photos come from youtube/photos, where tools/photo_store.py saves them.
    """
    chosen = script["photos"]
    if len(chosen) < len(script["sections"]):
        raise NoFootage("fewer photos than sections")
    found = photos.stored(chosen)
    big_w, big_h = w * 3, h * 3  # zoompan moves in whole pixels, so work large to keep it smooth
    clips = []
    for i, (sec, c, p) in enumerate(zip(script["sections"], chosen, found)):
        path = tmp / f"{prefix}{i}.mp4"
        frames = int((float(sec.get("duration") or 7) + 2) * FPS)
        z = f"1+0.14*on/{frames}" if c.get("move", "in") == "in" else f"1.14-0.14*on/{frames}"
        run(["ffmpeg", "-y", "-i", str(p["path"]), "-vf",
             f"scale={big_w}:{big_h}:force_original_aspect_ratio=increase:flags=lanczos,"
             f"crop={big_w}:{big_h}:(iw-ow)*{c.get('x', 0.5)}:(ih-oh)/2,"
             f"zoompan=z='{z}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d={frames}:s={w}x{h}:fps={FPS}",
             "-frames:v", str(frames), "-c:v", "libx264", "-preset", "fast", "-crf", "14", "-pix_fmt", "yuv420p", str(path)])
        clips.append({"path": path, "start": 0.0, "photo": p})
        print(f"  section {sec['id']}: {p['title']} ({p['licence']}, {p['author']})")
    return clips


EDGE_VOICES = [VOICE] + [v for v in ("en-US-GuyNeural", "en-US-ChristopherNeural") if v != VOICE]
PIPER_MODEL = os.environ.get("PIPER_MODEL", "")


async def edge_say(text, path, voice):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate="+4%").save(str(path))


def tts(text, path):
    """Edge voice first; GitHub runner IPs sometimes get refused, so fall back
    to an offline Piper voice. Returns the audio file written."""
    for n, voice in enumerate(EDGE_VOICES):
        try:
            asyncio.run(edge_say(text, path, voice))
            if path.exists() and path.stat().st_size > 1000:
                return path
        except Exception as e:  # noqa: BLE001
            print(f"  edge-tts {voice} failed: {type(e).__name__}")
            time.sleep(3 * (n + 1))
    if not PIPER_MODEL:
        raise RuntimeError("edge-tts failed and PIPER_MODEL is not set")
    wav = path.with_suffix(".wav")
    txt = path.with_suffix(".txt")
    txt.write_text(text, encoding="utf-8")
    subprocess.run([sys.executable, "-m", "piper", "-m", PIPER_MODEL, "-i", str(txt), "-f", str(wav),
                    "--length-scale", "0.95"], check=True, capture_output=True)
    print("  used Piper fallback voice")
    return wav


def clean(text):
    return re.sub(r"\s+", " ", EMOJI.sub("", text)).strip()


def render_section(sec, clip, voice, dur, tmp, i, w=W, h=H, text_top=300, start=0.0, x=0.5, zoom=1.0):
    lines = [clean(t) for t in sec.get("on_screen_text", []) if clean(t)]
    vf = [
        # out_range: a phone clip with full-range colours would turn the joined video's other scenes pale
        f"scale={round(w * zoom)}:{round(h * zoom)}:force_original_aspect_ratio=increase:out_range=tv",
        f"crop={w}:{h}:(iw-ow)*{x}:(ih-oh)/2",
        f"fps={FPS}",
        "setsar=1",
        "eq=saturation=1.12:contrast=1.04",
    ]
    for n, line in enumerate(lines[:3]):
        tf = tmp / f"text{i}_{n}.txt"
        tf.write_text(line, encoding="utf-8")
        base = 72 if n == 0 else 58
        size = min(base, int((w - 120) / (0.64 * max(len(line), 1))))  # keep long lines inside the frame
        y = text_top + n * 110
        vf.append(
            f"drawtext=fontfile={FONT}:textfile={tf}:fontsize={size}:fontcolor=white"
            f":borderw=5:bordercolor=black@0.85:box=1:boxcolor=black@0.35:boxborderw=18"
            f":x=(w-text_w)/2:y={y}:alpha='min(1,t/0.35)'"
        )
    out = tmp / f"sec{i}.mp4"
    cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-ss", f"{start:.2f}", "-i", str(clip)]
    if voice:
        cmd += ["-i", str(voice)]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    cmd += [
        "-filter_complex",
        f"[0:v]{','.join(vf)}[v];[1:a]aresample=44100,aformat=channel_layouts=stereo,apad[a]",
        "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "192k", str(out),
    ]
    run(cmd)
    return out


def render(script_id, out):
    script = load_script(SCRIPTS / f"{script_id}.json")
    key = os.environ["PIXABAY_API_KEY"]
    out = pathlib.Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        tmp = pathlib.Path(t)
        # Never reuse a stock clip: not one an uploaded Short used (repeats get channels
        # flagged as "inauthentic / mass-produced"), nor one another Short in this batch used.
        hist = SCRIPTS.parent / "used_clips.json"
        used = set(json.loads(hist.read_text())) if hist.exists() else set()
        used_file = out.parent / ".used_pixabay_ids"
        if used_file.exists():
            used |= {int(x) for x in used_file.read_text().split() if x.isdigit()}
        if script.get("photos"):
            clips = photo_clips(script, tmp)
        elif all(sec.get("clip") for sec in script["sections"]):
            clips = chosen_clips(script, key, tmp)
        else:
            clips = pick_clips(script, key, tmp, used=used)
        used_file.write_text("\n".join(str(x) for x in sorted(used)) + "\n")
        aerial = script.get("style") == "aerial"
        sections = script["sections"]
        durs = [float(sec.get("duration", 6)) for sec in sections]
        music_file = out.parent / ".used_music_ids"
        taken = music_file.read_text().split() if music_file.exists() else []
        track = music.choose(script, sum(durs) + 8, taken)
        voices = []
        for i, sec in enumerate(sections):
            voice = None
            # "aerial" = the channel's viral format (Amarnath 1M+): ~12 s of pure 4K aerial
            # footage, music, one hook line, no narration. Without music, only the hook is spoken.
            speak = (not track and i == 0) if aerial else script.get("voice", True)
            if speak and sec.get("narration"):
                voice = tts(sec["narration"], tmp / f"voice{i}.mp3")
                durs[i] = max(durs[i], probe_duration(voice) + 0.35)
            voices.append(voice)
        start = 0.0
        if track:
            start, durs = music.plan(track, durs, [bool(v) for v in voices])
        parts = [render_section(sec, clips[i]["path"], voices[i], durs[i], tmp, i, start=clips[i]["start"], x=clips[i].get("x", 0.5),
                                zoom=clips[i].get("zoom", 1.0))
                 for i, sec in enumerate(sections)]
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts))
        joined = tmp / "joined.mp4"
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
        total = probe_duration(joined)
        if track:
            music.mix(joined, [(track, start, 0, total)], any(voices), total, out, tmp)
            music_file.write_text("\n".join(taken + [track["id"]]) + "\n")
        else:
            run(["ffmpeg", "-y", "-i", str(joined), "-c", "copy", "-movflags", "+faststart", str(out)])
    meta = {"id": script_id, "duration": round(total, 1), "music": music.record([(track, start, 0, total)] if track else []),
            "pixabay_ids": list(dict.fromkeys(c["pixabay_id"] for c in clips if "pixabay_id" in c))}
    if script.get("photos"):
        meta["photo_credits"] = photos.credit_lines([c["photo"] for c in clips])
        print(meta["photo_credits"])
    out.with_suffix(".music.txt").write_text(music.sheet(meta["music"]) + "\n", encoding="utf-8")
    out.with_suffix(".json").write_text(json.dumps(meta, indent=2))
    print(f"rendered {out} ({total:.1f}s)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("script_id")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    try:
        render(a.script_id, a.out)
    except NoFootage as e:
        print(f"::warning::{a.script_id} held back: {e}")
        sys.exit(HELD_BACK)
    except subprocess.CalledProcessError as e:
        print(e.stderr.decode(errors="replace")[-3000:])
        raise
