"""Render one vertical 1080x1920 Short from a script JSON.

Footage: Pixabay video API (PIXABAY_API_KEY). Voice: edge-tts. Music: a file
from youtube/music/ (the script's music_file if present, else any). Text:
each section's on_screen_text, burned in with ffmpeg drawtext.

Usage: python render.py <script-id> --out out/<id>.mp4
"""
import argparse
import asyncio
import json
import os
import pathlib
import random
import re
import subprocess
import sys
import tempfile
import time

import requests

from common import MUSIC, SCRIPTS, load_script
from footage import NoFootage, blocked_ids, from_country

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


# Searched for long videos only, when a chapter's own searches run out of clips.
BROAD = ["temple", "aerial", "river", "landscape", "city"]


def pixabay_search(query, key, country, portrait=True):
    """Clips for this search whose tags say they are from `country`, best shape first."""
    r = requests.get("https://pixabay.com/api/videos/", params={
        "key": key, "q": query, "per_page": 100, "safesearch": "true", "order": "popular"}, timeout=30)
    r.raise_for_status()
    hits, blocked = [], blocked_ids()
    for h in r.json().get("hits", []):
        if h["id"] in blocked or not from_country(h.get("tags", ""), country):
            continue
        v = h["videos"].get("large") or {}
        if not v.get("url"):
            v = h["videos"].get("medium") or {}
        if v.get("url") and h.get("duration", 0) >= 4:
            tall = v.get("height", 0) > v.get("width", 1)
            hits.append({"id": h["id"], "url": v["url"], "thumb": v.get("thumbnail"), "tags": h.get("tags", ""), "portrait": tall, "w": v.get("width"), "h": v.get("height")})
    hits.sort(key=lambda x: (x["portrait"] != portrait, -(x["h"] or 0)))
    return hits


def pick_clips(script, key, tmp, portrait=True, used=None, prefix="clip", allow_reuse=False):
    """One distinct clip per section, trying that section's searches in order.

    Every clip must be from the script's country. Without enough of them this raises
    NoFootage, so the video is held back instead of showing another country. Long videos
    (allow_reuse) first widen the search inside the country, then repeat a clip.
    """
    used = set() if used is None else used
    country = script.get("country") or "Australia"
    clips, cache = [], {}

    def search(q):
        if q not in cache:
            cache[q] = pixabay_search(q, key, country, portrait)
        return cache[q]

    for i, sec in enumerate(script["sections"]):
        queries = list(sec.get("footage_query") or [script.get("topic", "")])
        queries += [f"{q} {country}" for q in queries if country.lower() not in q.lower()]
        if allow_reuse:
            queries += [f"{country} {b}" for b in BROAD]
        choice = next((h for q in queries for h in search(q) if h["id"] not in used), None)
        if not choice and allow_reuse:
            mine = {c["pixabay_id"] for c in clips}
            pool = [h for q in queries for h in search(q)]
            choice = next((h for h in pool if h["id"] not in mine), None) or (pool[0] if pool else None)
        if not choice:
            raise NoFootage(f"not enough {country} footage for section {sec['id']} ({', '.join(queries)})")
        used.add(choice["id"])
        path = tmp / f"{prefix}{i}.mp4"
        with requests.get(choice["url"], stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(path, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
        clips.append({"path": path, "pixabay_id": choice["id"]})
        print(f"  section {sec['id']}: pixabay video {choice['id']} [{choice['tags']}]")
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


def render_section(sec, clip, voice, dur, tmp, i, w=W, h=H, text_top=300):
    lines = [clean(t) for t in sec.get("on_screen_text", []) if clean(t)]
    vf = [
        f"scale={w}:{h}:force_original_aspect_ratio=increase",
        f"crop={w}:{h}",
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
    cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(clip)]
    if voice:
        cmd += ["-i", str(voice)]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    cmd += [
        "-filter_complex",
        f"[0:v]{','.join(vf)}[v];[1:a]aresample=44100,aformat=channel_layouts=stereo,apad[a]",
        "-map", "[v]", "-map", "[a]", "-t", f"{dur:.2f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", str(out),
    ]
    run(cmd)
    return out


def pick_music(script):
    want = script.get("music_file")
    if want and (MUSIC / want).exists():
        return MUSIC / want
    files = sorted(MUSIC.glob("*.mp3")) + sorted(MUSIC.glob("*.m4a"))
    return random.Random(script["id"]).choice(files) if files else None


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
        clips = pick_clips(script, key, tmp, used=used)
        used_file.write_text("\n".join(str(x) for x in sorted(used)) + "\n")
        parts = []
        aerial = script.get("style") == "aerial"
        music = pick_music(script)
        for i, sec in enumerate(script["sections"]):
            voice, dur = None, float(sec.get("duration", 6))
            # "aerial" = the channel's viral format (Amarnath 1M+): ~12 s of pure 4K aerial
            # footage, music, one hook line, no narration. Without music, only the hook is spoken.
            speak = (not music and i == 0) if aerial else script.get("voice", True)
            if speak and sec.get("narration"):
                voice = tmp / f"voice{i}.mp3"
                voice = tts(sec["narration"], voice)
                dur = max(dur, probe_duration(voice) + 0.35)
            parts.append(render_section(sec, clips[i]["path"], voice, dur, tmp, i))
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts))
        joined = tmp / "joined.mp4"
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
        total = probe_duration(joined)
        if music:
            fade = max(total - 1.5, 0)
            run(["ffmpeg", "-y", "-i", str(joined), "-stream_loop", "-1", "-i", str(music),
                 "-filter_complex",
                 f"[1:a]volume={0.6 if aerial else 0.16},afade=t=in:d=0.5,afade=t=out:st={fade:.2f}:d=1.5[m];"
                 f"[0:a][m]amix=inputs=2:duration=first:normalize=0[a]",
                 "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                 "-t", f"{total:.2f}", "-movflags", "+faststart", str(out)])
        else:
            print("::warning::No music in youtube/music/, rendering with voice only.")
            run(["ffmpeg", "-y", "-i", str(joined), "-c", "copy", "-movflags", "+faststart", str(out)])
    meta = {"id": script_id, "duration": round(total, 1), "music": music.name if music else None,
            "pixabay_ids": [c["pixabay_id"] for c in clips]}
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
