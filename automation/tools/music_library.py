"""Measure a track of the licensed music library.

Usage: python tools/music_library.py <track-id> [--keep]   (needs librosa and ffmpeg)

The track must already be listed in youtube/music/library.json with its licence details and
`audio_url`, the MP3 on the artist's own site. This records its musical accents, energy,
loudness and checksum. Run it again if the artist replaces the file.

Add --keep for artists whose site refuses downloads from GitHub's machines (Scott Buckley):
the audio is then also saved in youtube/music/tracks, which CC BY 4.0 allows.
"""
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile

import requests

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from music import ANALYSIS, LIBRARY, LICENCES, MUSIC, loudness  # noqa: E402


def measure(path):
    import librosa
    import numpy as np

    y, sr = librosa.load(str(path), sr=22050, mono=True)
    hop = 512
    env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    _, beats = librosa.beat.beat_track(onset_envelope=env, sr=sr, hop_length=hop)
    onsets = librosa.onset.onset_detect(onset_envelope=env, sr=sr, hop_length=hop)
    scale = float(np.percentile(env, 99)) or 1.0
    marks = {}
    for f, bonus in [(f, 0.0) for f in onsets] + [(f, 0.2) for f in beats]:
        strength = min(float(env[max(f - 2, 0):f + 3].max()) / scale, 1.0) + bonus
        t = round(float(librosa.frames_to_time(f, sr=sr, hop_length=hop)), 2)
        marks[t] = max(marks.get(t, 0), round(strength, 2))
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    per_s = sr / hop
    energy = [round(float(rms[int(i * per_s):int((i + 1) * per_s) + 1].mean()), 4) for i in range(int(len(y) / sr))]
    # Ignore marks inside a long quiet intro or tail.
    floor = 0.12 * max(energy)
    keep = [[t, s] for t, s in sorted(marks.items()) if s >= 0.15 and energy[min(int(t), len(energy) - 1)] >= floor]
    return {"duration": round(len(y) / sr, 2), "marks": keep, "energy": energy}


def main(track_id, keep=False):
    data = json.loads(LIBRARY.read_text(encoding="utf-8"))
    track = next(t for t in data["tracks"] if t["id"] == track_id)
    if track["licence"] not in LICENCES:
        raise SystemExit(f"{track_id}: licence {track['licence']!r} is not on the allowed list")
    r = requests.get(track["audio_url"], timeout=120)
    r.raise_for_status()
    with tempfile.TemporaryDirectory() as d:
        src = pathlib.Path(d) / "track.mp3"
        src.write_bytes(r.content)
        info = measure(src)
        track.update(duration=info["duration"], loudness=loudness(src), sha256=hashlib.sha256(r.content).hexdigest())
        if keep:
            kept = MUSIC / "tracks" / f"{track_id}.opus"
            kept.parent.mkdir(exist_ok=True)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-map_metadata", "-1",
                            "-c:a", "libopus", "-b:a", "128k", str(kept)], check=True)
            track.update(file=f"tracks/{kept.name}", sha256=hashlib.sha256(kept.read_bytes()).hexdigest())
    ANALYSIS.mkdir(exist_ok=True)
    (ANALYSIS / f"{track_id}.json").write_text(json.dumps(info) + "\n")
    LIBRARY.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{track_id}: {info['duration']:.0f} s, {len(info['marks'])} accents")


if __name__ == "__main__":
    main(sys.argv[1], "--keep" in sys.argv)
