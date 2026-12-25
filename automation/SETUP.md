# Daily Shorts on GitHub: one-time setup

After this, GitHub renders 3 Shorts every afternoon (3:00 PM IST). You get a
notification, watch them, tap **Approve**, and they go live at **9:00 AM IST**
next morning. Nothing uploads without your approval. No Mac, no Claude.

Do these in your phone's browser (github.com, not the GitHub app, for steps 1–5).
Keys go only into GitHub Secrets. Never paste them in chat or commit them.

## 1. Pixabay key (stock footage)
Copy your key from https://pixabay.com/api/docs/ (it's also in the Mac's `.env` as `PIXABAY_API_KEY`).
Add it at https://github.com/ravkasu/itscrazyworldtour/settings/secrets/actions/new
- Name: `PIXABAY_API_KEY`  Value: the key

## 2. YouTube sign-in (one time, about 5 minutes)
In https://console.cloud.google.com, pick the **itscrazyworldtour-uploads** project.
1. **Google Auth Platform › Audience**: tap **Publish app** (so the sign-in never expires; in Testing it dies every 7 days).
2. **Clients › Create client**: type **Web application**. Under *Authorized redirect URIs* add
   `https://developers.google.com/oauthplayground` and create. Copy the **Client ID** and **Client secret**.
3. Add two secrets (same page as step 1): `YT_CLIENT_ID` and `YT_CLIENT_SECRET`.
4. Open https://developers.google.com/oauthplayground
   - Gear icon (top right) › tick **Use your own OAuth credentials** › paste the Client ID and secret.
   - Step 1 box: type `https://www.googleapis.com/auth/youtube.upload` › **Authorize APIs**.
   - Sign in as **trendyrocks23**, choose the **Itscrazyworldtour** channel. On "Google hasn't verified this app" tap **Advanced › Go to … (unsafe)** (it's your own app) › Continue.
   - Step 2: **Exchange authorization code for tokens**. Copy the **Refresh token**.
5. Add secret `YT_REFRESH_TOKEN` with that value.

## 3. Your Approve button
Not used since 25 Dec 2026: uploads run without approval. To bring it back, see "Choose approval mode" in `daily-shorts.yml` and `weekly-tour.yml`.

https://github.com/ravkasu/itscrazyworldtour/settings/environments/new
- Name: `youtube-upload` › Configure
- Tick **Required reviewers**, add `ravkasu`, **Save protection rules**.

In the GitHub mobile app: Profile › Settings › Notifications, make sure **Actions** / deployment reviews are on.

## 4. Optional
- **Music**: chosen per video from the licensed tracks in `youtube/music/library.json` (see `youtube/music/LICENSES.md`).
- **Auto-written scripts**: free key from https://aistudio.google.com/apikey as secret `GEMINI_API_KEY`.
  Then the job writes new scripts itself from `youtube/topics.txt` when the queue runs low.
  Without it, only the ready scripts in `youtube/scripts/` are used.

## Daily use
- 3:00 PM IST: notification "Review pending deployment". Open it, tap the **Watch** link in the summary to see the 3 Shorts.
- Tap **Review deployments › youtube-upload › Approve and deploy**. They upload private and go live 9:00 AM IST.
- Don't like them? **Reject**. Nothing uploads; the same scripts come back tomorrow (edit or delete them first).
- 9:30 AM IST: the website's Videos page gets the new Shorts automatically.
- Change topics: edit `youtube/topics.txt` (one `Country: Place` per line, top goes first).
- Run now instead of waiting: Actions › Daily Shorts › Run workflow.

Note: the preview videos are public GitHub release files (the repo is public), visible to anyone with the link until they're cleaned up after 7 days.

## Weekly long-form tour (monetization)

The Partner Program counts **long-form watch hours** (4,000 in 12 months), not Shorts views, so Shorts alone won't monetize the channel.
`weekly-tour.yml` runs every Sunday at 3:30 PM IST. It stitches that week's uploaded Shorts of the current country into one 16:9 tour with chapters, new landscape footage and a thumbnail. It posts a `tour-*` preview release and waits for your Approve on the same `youtube-upload` environment, then schedules the tour for 9:00 AM IST.
From then on, every new Short's description links to the latest tour of its country, which moves Shorts viewers on to watch time. It needs at least 5 new Shorts. To run it now: Actions → Weekly long-form tour → Run workflow, and set min_chapters lower if needed.

## Short style: viral aerial (default)

The channel's 1M+ view hits (Amarnath and the other temple aerials) are ~10-13 s vertical 4K aerials with music, one hook line and no talking. New scripts now default to that style (`"style": "aerial"`, example in `youtube/examples/aerial-example.json`). Each section still carries one true sentence of narration, which the weekly long tour uses. Set the repo variable `SHORT_STYLE=fact` to go back to 40 s narrated fact Shorts.
**Music:** `automation/music.py` matches a licensed track to each script, puts the scene cuts on its accents, and adds the credit to the description. With no suitable licensed track the video has no music.

## Instagram and Facebook

`social-post.yml` runs at 9:45 AM and 5:45 PM IST. It posts the Shorts that are already live on YouTube as Reels on the Facebook Page and its linked Instagram account, with the music credit in the caption. Long videos stay on YouTube only.
- `youtube/social.json` names the only Page and Instagram account it may post to. `hold` lists Shorts to leave out.
- Secret `META_ACCESS_TOKEN`: a long-lived Page access token with `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `instagram_basic` and `instagram_content_publish`. The Meta app must be Published, or only its admins see the posts.
- Until both are filled in, it posts nothing. To test the connection without posting: Actions › Post to Instagram and Facebook › Run workflow › check.
- `youtube/social_backlog.json` lists older Shorts to post as well, with the licensed track that replaces their old sound. At most 5 videos go out per run.
- Posts are recorded in `youtube/social_posts.json`. A Short already posted by hand in the last week is skipped.
