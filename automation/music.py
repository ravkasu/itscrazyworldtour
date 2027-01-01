"""Choose, time and mix licensed music for one video.

Library: youtube/music/library.json. Each track carries its artist, source page, licence and
credit line; tools/music_library.py adds the audio file's address, checksum and measurements
(youtube/music/analysis/<id>.json). A track without a verified licence is never used.

Per video: profile() reads the script for mood, setting and faith; choose() takes the best
matching track that recent videos have not used; plan() picks the passage whose accents fall on
the scene changes and moves the cuts onto them; mix() balances the music against the voice.
With no suitable track the video has no music.
"""
import hashlib
import json
import math
import pathlib
import re
import subprocess

import requests

from common import MUSIC, SCRIPTS

LIBRARY = MUSIC / "library.json"
ANALYSIS = MUSIC / "analysis"
CACHE = MUSIC / ".cache"
# Licences that allow monetized use on YouTube, Instagram and Facebook, given the credit.
LICENCES = {
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC0 1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
}
REST = 8  # a track rests for this many videos after it was used (fewer in a small library)
MIN_SCORE = 1.0  # one clear match; below that no music is better than the wrong music
ALTERNATIVES = (
    "No suitable licensed track was free for this video, so it has no background music. "
    "Licensed options to add by hand: Epidemic Sound or Artlist (paid; confirm the plan covers YouTube, "
    "Instagram and Facebook), or YouTube Audio Library (free, for the YouTube upload only)."
)

# Words in the script -> what they say about the music. Weight 1 each; a script's own
# "music_tags" count 3 each.
CUES = {
    "sacred": r"temple|jyotirling|shrine|mandir|gurudwara|gurdwara|darshan|pilgrim|aarti|ashram|mahadev|dham\b",
    "indian": r"india|bharat|ganga|ganges|hindu",
    "serene": r"peace|calm|quiet|meditat|serene|lake|dawn|sunrise|waheguru|shanti|narayan|backwater",
    "majestic": r"grand|tower|gopuram|giant|tallest|largest|longest|colossal|kingdom|palace|fort\b|monolith|carved",
    "epic": r"himalaya|glacier|peak|summit|cliff|shikhar|3,\d{3} m|4,\d{3} m|volcano|canyon",
    "uplifting": r"golden|bright|joy|love|radhe|krishna|sunny|beach|colou?r",
    "emotional": r"legend|devotee|faith|sacrifice|waited|blessing|promise|mother|maa\b|mata\b",
    "mysterious": r"cave|secret|mystery|mysterious|tantric|ancient|ruins|vault|hidden|shakti|unknown",
    "festive": r"festival|deepawali|diwali|diya|lamps|procession|rath yatra|ganpati|celebrat|holi\b|chariot",
    "water": r"river|sea\b|ocean|ghat|island|waterfall|reef|beach|source of the|yamuna|confluence",
    "mountain": r"mountain|himalaya|hill|valley|peak|glacier|snow",
    "city": r"city|skyline|tram|harbour|harbor|downtown|street",
}


def library():
    """Tracks that are safe to use: known licence, credit, source, and a checked audio file."""
    if not LIBRARY.exists():
        return []
    out = []
    for t in json.loads(LIBRARY.read_text(encoding="utf-8"))["tracks"]:
        if (t.get("licence") in LICENCES and t.get("verified_on") and t.get("credit") and t.get("source")
                and t.get("audio_url") and t.get("sha256") and (ANALYSIS / f"{t['id']}.json").exists()):
            out.append(t)
    return out


def analysis(track):
    return json.loads((ANALYSIS / f"{track['id']}.json").read_text())


def profile(script):
    """{tag: weight} describing what the video is about and how it should feel."""
    text = " ".join(
        [script.get("title", ""), script.get("topic", ""), script.get("country", "")]
        + [x for s in script.get("sections", []) for x in s.get("on_screen_text", []) + [s.get("narration", "")]]
        + list(script.get("long_narration") or [])).lower()
    out = {}
    for tag, pattern in CUES.items():
        hits = len(re.findall(pattern, text))
        if hits:
            out[tag] = min(1 + 0.25 * (hits - 1), 2.0)
    for tag in script.get("music_tags") or []:
        out[tag] = 3.0
    return out


def recent_tracks():
    """Track ids of past videos, newest first."""
    f = SCRIPTS.parent / "uploads.json"
    rows = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    return waiting_tracks() + [i for r in reversed(rows) for i in reversed([m["id"] for m in r.get("music", [])])]


def waiting_tracks():
    """Tracks named ("music_track") by Shorts that wait for the owner's review, so no other video takes them."""
    f = SCRIPTS.parent / "waiting_review.json"
    scripts = [SCRIPTS / f"{i}.json" for i in (json.loads(f.read_text(encoding="utf-8")) if f.exists() else [])]
    tracks = [json.loads(p.read_text(encoding="utf-8")).get("music_track") for p in scripts if p.exists()]
    return [t for t in tracks if t]


def choose(script, need, taken=()):
    """Best track for this script lasting `need` seconds, or None. `taken`: ids used in this batch.
    A script can name its own track ("music_track")."""
    want, tracks = profile(script), library()
    if script.get("music_track"):
        track = next(t for t in tracks if t["id"] == script["music_track"])
        fetch(track)
        print(f"  music: {track['title']} by {track['artist']} (named by the script)")
        return track
    history = list(reversed(list(taken))) + recent_tracks()
    resting = set(history[:min(REST, len(tracks) // 2)])
    found = []
    for t in tracks:
        if t["duration"] < need + 3 or t["id"] in resting or set(t.get("not_for", [])) & set(want):
            continue
        fit = sum(want.get(tag, 0) for tag in t["tags"]) / len(t["tags"]) ** 0.5
        if fit < MIN_SCORE:
            continue
        # Among good matches, favour the ones the channel has used least.
        found.append((fit - 0.35 * history.count(t["id"]), t["id"], t))
    for _, _, t in sorted(found, key=lambda x: x[:2], reverse=True):
        try:
            fetch(t)
        except (requests.RequestException, RuntimeError) as e:  # site down or file changed: next best
            print(f"::warning::{t['id']} skipped: {type(e).__name__}")
            continue
        print(f"  music: {t['title']} by {t['artist']} (matches {', '.join(x for x in t['tags'] if x in want)})")
        return t
    print("::warning::" + ALTERNATIVES)
    return None


def used_starts(track):
    """Passages of this track that past videos already used."""
    f = SCRIPTS.parent / "uploads.json"
    rows = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    return [s for r in rows for m in r.get("music", []) if m["id"] == track["id"] for s in m.get("starts", [])]


def plan(track, durations, voiced, opening=False):
    """Where to start in the track, and scene lengths whose cuts land on musical accents.

    Voiced scenes are only ever lengthened (the voice must fit); silent ones move up to 0.45 s
    either way. A passage an earlier video used is avoided while there are others. `opening` keeps to the first part of the track, for calm starts under a voice.
    """
    a = analysis(track)
    marks, energy, total = a["marks"], a["energy"], sum(durations)
    top = max(energy) or 1
    last = a["duration"] - total - 0.5 * len(durations) - 2
    starts = [t for t, _ in marks if t <= last and (not opening or t <= max(last * 0.4, 1))] or [0.0]
    used = used_starts(track)
    starts = [t for t in starts if all(abs(t - u) >= total for u in used)] or starts
    best = None
    for start in starts:
        clock, lens, sync, j = start, [], 0.0, 0
        for d, spoken in zip(durations, voiced):
            target = clock + d
            low, high = (target, target + 0.6) if spoken else (target - 0.45, target + 0.45)
            while j < len(marks) and marks[j][0] < low:
                j += 1
            near = []
            k = j
            while k < len(marks) and marks[k][0] <= high:
                near.append((marks[k][1] - 0.5 * abs(marks[k][0] - target), marks[k][0]))
                k += 1
            cut = max(near)[1] if near else target
            cut = start + math.ceil((cut - start) * 30 - 0.01) / 30  # whole video frames
            sync += max(near)[0] if near else -0.3
            lens.append(cut - clock)
            clock = cut
        window = energy[int(start):int(clock) + 1] or [0]
        level = sum(window) / len(window) / top
        # Silent Shorts need the strong passage straight away; under a voice an even passage is best.
        feel = -(max(window) - min(window)) / top if any(voiced) else level + 0.5 * energy[int(start)] / top
        score = sync / len(durations) + feel
        if best is None or score > best[0]:
            best = (score, start, lens)
    return best[1], [round(x, 3) for x in best[2]]


def fetch(track):
    """The track's audio, checked against the file measured earlier.

    Read from the repository when the track has a "file" (artists whose site turns GitHub's
    machines away), otherwise downloaded from the artist's own site.
    """
    if track.get("file"):
        path = MUSIC / track["file"]
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != track["sha256"]:
            raise RuntimeError(f"{track['id']}: {path.name} is missing or not the file that was checked")
        return path
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{track['id']}{pathlib.PurePosixPath(track['audio_url']).suffix}"
    if not path.exists():
        r = requests.get(track["audio_url"], timeout=120)
        r.raise_for_status()
        path.write_bytes(r.content)
    if hashlib.sha256(path.read_bytes()).hexdigest() != track["sha256"]:
        path.unlink()
        raise RuntimeError(f"{track['id']}: not the file that was checked and measured")
    return path


def loudness(path):
    """Integrated loudness in LUFS (-70 for silence)."""
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a", "-af", "ebur128",
                          "-f", "null", "-"], check=True, capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", err)[-1])


def mix(video, segments, voiced, total, out, tmp):
    """Add music to `video`. segments: [(track, start in track, from, to)] in video time."""
    fade = 1.5
    inputs, graph = [], []
    for n, (track, start, t0, t1) in enumerate(segments):
        # Neighbouring tracks overlap for the length of the fade, so the music never drops out.
        length = t1 - t0 + (fade if n < len(segments) - 1 else 0)
        part = tmp / f"music{n}.wav"
        subprocess.run(["ffmpeg", "-y", "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(fetch(track)),
                        "-ar", "48000", "-ac", "2", str(part)], check=True, capture_output=True)
        gain = (-24 if voiced else -14) - loudness(part)
        fade_in = fade if n else 0.08 if not voiced else 0.8
        fade_out = fade if n < len(segments) - 1 else min(2.5 if voiced else 1.0, length / 3)
        inputs += ["-i", str(part)]
        graph.append(f"[{n + 1}:a]volume={gain:.2f}dB,afade=t=in:d={fade_in},"
                     f"afade=t=out:st={length - fade_out:.3f}:d={fade_out:.3f},adelay={int(t0 * 1000)}:all=1[m{n}]")
    beds = "".join(f"[m{n}]" for n in range(len(segments)))
    graph.append(f"{beds}amix=inputs={len(segments)}:duration=longest:normalize=0[bed]")
    if voiced:
        gain = -15 - loudness(video)
        graph.append(f"[0:a]aresample=48000,volume={gain:.2f}dB,asplit=2[voice][key]")
        # The music dips a little further whenever someone speaks and comes back in the pauses.
        graph.append("[bed][key]sidechaincompress=threshold=0.05:ratio=2:attack=40:release=350[low]")
        graph.append("[voice][low]amix=inputs=2:duration=first:normalize=0[all]")
    else:
        graph.append(f"[bed]apad=whole_dur={total:.3f}[all]")
    graph.append("[all]alimiter=limit=0.76:level=false[a]")
    subprocess.run(["ffmpeg", "-y", "-i", str(video), *inputs, "-filter_complex", ";".join(graph),
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
                    "-t", f"{total:.3f}", "-movflags", "+faststart", str(out)], check=True, capture_output=True)


def record(segments):
    """What is stored and shown with the video for each track, once each. segments: as for mix()."""
    keys = ("id", "title", "artist", "source", "licence", "verified_on", "credit")
    return [{**{k: t[k] for k in keys}, "licence_url": LICENCES[t["licence"]],
             "starts": [round(s[1], 1) for s in segments if s[0]["id"] == t["id"]]}
            for t in {s[0]["id"]: s[0] for s in segments}.values()]


def with_credits(description, music, limit=5000):
    """The description with every track's credit in it; the credit is never what gets cut off."""
    if not music:
        return description[:limit]
    lines = ["🎵 Music"] + [m["credit"] for m in music]
    lines += [f"Licence: {u} (music edited to fit)" for u in sorted({m["licence_url"] for m in music})]
    block = "\n".join(lines)
    head, sep, tags = description.rpartition("\n\n")
    if not (sep and tags.lstrip().startswith("#")):
        head, tags = description, ""
    room = limit - len(block) - len(tags) - 4
    return "\n\n".join(x for x in (head[:room], block, tags) if x)


def sheet(music):
    """Plain-text music details for the preview page and for Instagram and Facebook captions."""
    if not music:
        return ALTERNATIVES
    return "\n".join(
        f"- Track: {m['title']} by {m['artist']}\n  Source: {m['source']}\n"
        f"  Licence: {m['licence']} ({m['licence_url']}), checked {m['verified_on']}; allows monetized use with credit\n"
        f"  Credit required on every platform (already in the YouTube description): {m['credit']}" for m in music)
