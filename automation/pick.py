"""Pick the next N Shorts from the queue.

Queue = youtube/scripts/*.json with "status": "ready", in file-name order.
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

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-flash-latest")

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
- status: "ready". contains_synthetic_media: false. music_file: "".

Example:
{example}
"""


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40]


def next_id(topic):
    nums = [int(m.group(1)) for p in SCRIPTS.glob("*.json") if (m := re.search(r"-(\d+)-", p.name))]
    prefix = topic.split(":", 1)[0].strip().lower()[:3] if ":" in topic else "aus"
    return f"{prefix}-fact-{(max(nums) + 1 if nums else 1):02d}-{slugify(topic.split(':')[-1])}"


def write_with_gemini(topic):
    key = os.environ["GEMINI_API_KEY"]
    example = (SCRIPTS / "aus-fact-05-melbourne.json").read_text(encoding="utf-8")
    sid = next_id(topic)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    body = {
        "contents": [{"parts": [{"text": PROMPT.format(topic=topic, id=sid, example=example)}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6},
    }
    r = requests.post(url, params={"key": key}, json=body, timeout=120)
    r.raise_for_status()
    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    data = json.loads(text)
    data["id"] = sid
    data["status"] = "ready"
    data["written_by"] = GEMINI_MODEL
    for k in ("title", "description", "tags", "sections"):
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=3)
    args = ap.parse_args()

    ready = ready_scripts()
    while len(ready) < args.count and os.environ.get("GEMINI_API_KEY"):
        topic = pop_topic()
        if not topic:
            break
        try:
            write_with_gemini(topic)
        except Exception as e:  # keep going with what we have
            print(f"::warning::could not write a script for {topic!r}: {e}")
        ready = ready_scripts()

    chosen = [load_script(p)["id"] for p in ready[: args.count]]
    if not chosen:
        print("::error::No ready scripts left. Add topics to youtube/topics.txt (and the GEMINI_API_KEY secret) or add scripts.")
        sys.exit(1)
    if len(chosen) < args.count:
        print(f"::warning::Only {len(chosen)} ready script(s) left in the queue.")
    (SCRIPTS.parent.parent / "picked.txt").write_text("\n".join(chosen) + "\n")
    gh_output("ids", " ".join(chosen))


if __name__ == "__main__":
    main()
