# Music licences

Every video's music comes from `library.json`. Kevin MacLeod's audio is
downloaded from his site for each video. Scott Buckley's site refuses GitHub's machines, so his tracks are kept in
`tracks/` (converted to Opus, otherwise unchanged). Every file must match the checksum on record.

## Rules

- Only tracks by a named artist, from the artist's own site, under CC BY 4.0 or CC0. Both allow monetized
  use on YouTube, Instagram and Facebook. CC BY needs the credit on every platform.
- `verified_on` is the day the licence was read at `source`. A track without it is never used.
- The credit goes into the YouTube description automatically. Copy it from the preview page into the
  caption when posting to Instagram or Facebook.
- With no suitable track, the video is made without background music.
- YouTube Audio Library tracks are not used: YouTube gives no licence for using them on other platforms
  (https://support.google.com/youtube/answer/3376882).

## Artists

| Artist | Terms | Content ID |
|---|---|---|
| Scott Buckley | CC BY 4.0, free for commercial use with credit: https://www.scottbuckley.com.au/library/using-this-music/ | Registered by the artist. The credit in the description prevents a claim; keep "Scott Buckley" spelled exactly. |
| Kevin MacLeod | CC BY 4.0, monetized videos allowed with credit: https://incompetech.com/music/royalty-free/faq.html | Registered by the artist. The credit in the description prevents a claim, and a wrong one is released on dispute. |

## Adding a track

List it in `library.json` with `id`, `title`, `artist`, `source`, `licence`, `verified_on`, `credit`, `tags`
(from the list in `automation/music.py`) `audio_url` (the MP3 on
the artist's site) and optional `not_for` tags, then run `python tools/music_library.py <id>` from `automation/`.
