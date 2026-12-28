"""Pick the next N Shorts from the queue.

Queue = youtube/scripts/*.json with "status": "ready", in file-name order, without places
already on the channel (repeats.py).
If fewer than N are ready and GEMINI_API_KEY is set, new scripts are written
for the next topics in youtube/topics.txt (one topic per line) and the topic
line is removed. Writes the chosen ids to picked.txt and the `ids` output.
"""
import argparse
import json
import os
import re
import sys

import requests

from common import SCRIPTS, TOPICS, gh_output, load_script, ready_scripts, save_script
from repeats import channel_titles, on_channel, waiting

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-flash-latest")
# "aerial" copies the channel's 1M+ view hits (Amarnath etc.): ~12 s 4K aerial, music, one hook line.
# "fact" is the older 40 s narrated fact Short.
SHORT_STYLE = os.environ.get("SHORT_STYLE", "aerial")

AERIAL_PROMPT = """You write scripts for the YouTube channel "itscrazyworldtour".
Its biggest hits (1M+ views) are ~10-13 second vertical 4K AERIAL Shorts of breathtaking or sacred
places: an instant jaw-dropping reveal in the first second, almost no text, epic music, no talking,
and an ending that loops back to the start so people rewatch.

Write ONE script for this topic: {topic}

Return ONLY a JSON object with exactly the same keys and structure as this example.
Rules:
- id: "{id}". style: "aerial". voice: false. country: the country part of the topic.
- 4 sections, durations 2.5-3.5 s, total 11-13 s. First section = the most dramatic aerial shot.
- on_screen_text: section 1 = ONE hook line (max 30 characters, curiosity or superlative, 1 emoji);
  section 2 = "📍 <Place>, <Country> <flag>"; section 3 = []; section 4 = one short question
  that invites comments (e.g. "Would you visit? 👇").
- narration per section: one true sentence (not spoken in the Short).
- long_narration: a list of 6 spoken sentences, 95-120 words in total, telling the place's full story
  for the long-form video: what and where it is, the legend or history, one remarkable fact, rituals or
  festivals, and a practical visiting tip. True, well-known facts only; no emojis.
- footage_query: 5 Pixabay search terms that return real AERIAL/DRONE footage of this exact place
  (place + "aerial", place + "drone", landmark names); fall back to fitting generic aerial terms last.
- place_tags: 3-8 names that a video tag would use for this exact place and its own town, district or
  local river (e.g. ["omkareshwar", "mandhata", "khandwa"]). Never the state or country: only clips tagged
  with one of these names are used, so viewers never see a different place.
- For temples and pilgrim sites: the hook is a short devotional chant or a true superlative
  (e.g. "Har Har Mahadev 🙏🕉️", "Jai Shri Ram 🚩", "Jai Mata Di 🙏"), the closing question asks viewers to
  comment the deity's chant, and footage prefers aarti, diyas, bells, ghats and the temple from above.
  Be respectful; never mock rituals.
- Otherwise the hook must be a true, surprising fact or superlative. Put a Wikipedia or official URL in "sources".
- Title, description and tags MUST follow the example's style exactly (flag emoji, "| hook |",
  "4K Cinematic Aerial Views #4k", the fixed lines, the two hashtag lines, 30 tags with place-specific first).
- music_tags: the 2-4 words that best describe the music this video needs, judged from its story, feeling,
  pictures and viewers, chosen only from: sacred, indian, serene, majestic, epic, uplifting, emotional, mysterious, festive, water, mountain, city.
- status: "ready". contains_synthetic_media: false.

Example:
{example}
"""

PROMPT = """You write scripts for the YouTube channel "itscrazyworldtour":
30-50 second vertical travel fact Shorts with stock aerial/cinematic footage,
on-screen text and a short English narration.

Write ONE script for this topic: {topic}

Return ONLY a JSON object with exactly the same keys and structure as this example.
Rules:
- id: "{id}"
- 6 sections (hook, where, fact, second fact, visit tip, close). Durations 4-9 s, total 38-46 s.
- Narration per section: max 22 words, plain spoken English, no emojis.
- on_screen_text: 2 short lines per section (max 32 characters each).
- footage_query: 5 short stock-video search terms that will find real footage of this place on Pixabay
  (place name + "aerial", landmark names, generic but fitting scenes). Same list in every section is fine.
- Facts must be true and well known; put a Wikipedia or official URL per fact in "sources".
- Title, description and tags MUST follow the example's style exactly (flag emoji, "| hook |",
  "4K Cinematic Aerial Views #4k", the fixed lines, the two hashtag lines, ~30 tags with place-specific first).
- music_tags: the 2-4 words that best describe the music this video needs, judged from its story, feeling,
  pictures and viewers, chosen only from: sacred, indian, serene, majestic, epic, uplifting, emotional, mysterious, festive, water, mountain, city.
- status: "ready". contains_synthetic_media: false.

Example:
{example}
"""


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40]


def next_id(topic):
    nums = [int(m.group(1)) for p in SCRIPTS.glob("*.json") if (m := re.search(r"-(\d+)-", p.name))]
    prefix = topic.split(":", 1)[0].strip().lower()[:3] if ":" in topic else "aus"
    kind = "aerial" if SHORT_STYLE == "aerial" else "fact"
    return f"{prefix}-{kind}-{(max(nums) + 1 if nums else 1):02d}-{slugify(topic.split(':')[-1])}"


def write_with_gemini(topic):
    key = os.environ["GEMINI_API_KEY"]
    if SHORT_STYLE == "aerial":
        ex = "india-temple-example.json" if topic.lower().startswith("india") else "aerial-example.json"
        prompt, example = AERIAL_PROMPT, (SCRIPTS.parent / "examples" / ex).read_text(encoding="utf-8")
    else:
        prompt, example = PROMPT, (SCRIPTS / "aus-fact-05-melbourne.json").read_text(encoding="utf-8")
    sid = next_id(topic)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    body = {
        "contents": [{"parts": [{"text": prompt.format(topic=topic, id=sid, example=example)}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6},
    }
    r = requests.post(url, params={"key": key}, json=body, timeout=120)
    r.raise_for_status()
    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    data = json.loads(text)
    data["id"] = sid
    data["status"] = "ready"
    data["written_by"] = GEMINI_MODEL
    for k in ("title", "description", "tags", "sections", "place_tags"):
        if not data.get(k):
            raise ValueError(f"Gemini script for {topic!r} is missing {k}")
    data["title"] = data["title"][:100]
    path = SCRIPTS / f"{sid}.json"
    save_script(path, data)
    print(f"wrote {path.name} for topic {topic!r}")
    return path


def pop_topic():
    if not TOPICS.exists():
        return None
    lines = TOPICS.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        t = line.strip()
        if t and not t.startswith("#"):
            TOPICS.write_text("\n".join(lines[:i] + lines[i + 1:]) + "\n", encoding="utf-8")
            return t
    return None


def new_places(titles):
    """Ready scripts whose place is not on the channel yet and whose video does not wait for approval."""
    held, out = waiting(), []
    for p in ready_scripts():
        s = load_script(p)
        seen = on_channel(s, titles)
        if seen:
            print(f"skip {s['id']}: already on the channel as {seen!r}")
        elif s["id"] in held:
            print(f"skip {s['id']}: its video waits for the owner's approval")
        else:
            out.append(p)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=3)
    ap.add_argument("--spare", type=int, default=0,
                    help="extra ids to list, used when a Short is held back for lack of footage")
    args = ap.parse_args()

    titles = channel_titles()
    ready = new_places(titles)
    while len(ready) < args.count and os.environ.get("GEMINI_API_KEY"):
        topic = pop_topic()
        if not topic:
            break
        try:
            write_with_gemini(topic)
        except Exception as e:  # keep going with what we have
            print(f"::warning::could not write a script for {topic!r}: {e}")
        ready = new_places(titles)

    chosen = [load_script(p)["id"] for p in ready[: args.count + args.spare]]
    if not chosen:
        print("::error::No ready scripts left. Add topics to youtube/topics.txt (and the GEMINI_API_KEY secret) or add scripts.")
        sys.exit(1)
    if len(chosen) < args.count:
        print(f"::warning::Only {len(chosen)} ready script(s) left in the queue.")
    (SCRIPTS.parent.parent / "picked.txt").write_text("\n".join(chosen) + "\n")
    gh_output("ids", " ".join(chosen))


if __name__ == "__main__":
    main()
