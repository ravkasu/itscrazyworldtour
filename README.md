# Crazy World Tour website

Affiliate travel site for the [@ItsCrazyWorldTour](https://www.youtube.com/@ItsCrazyWorldTour) YouTube channel. Built with [Astro](https://astro.build): plain files, no database, free to host.

## Run it on your computer

```bash
npm install
npm run dev        # http://localhost:4321
```

## Where to edit things

| What | File |
|---|---|
| Site name, tagline, social profile links | `src/data/site.ts` |
| **Affiliate links** (Booking.com, Agoda, GetYourGuide, MakeMyTrip, insurance, eSIM, Amazon gear) | `src/data/affiliates.ts` |
| Video list on /videos/ | `src/data/videos.ts` |
| Destination guides (one Markdown file each) | `src/content/destinations/` |
| Colours and layout | `src/styles/global.css` |
| Email signup form | `src/components/Signup.astro` (set the form `action` to your email tool) |

To add a guide, copy any file in `src/content/destinations/`, change the details at the top (title, videoId, best time, airport...) and write the guide below. It appears on the home page if `featured: true`.

## Go live (GitHub Pages)

The site deploys automatically from `.github/workflows/deploy.yml` on every push to `master`.

- Live address: **https://ravkasu.github.io/itscrazyworldtour/**
- One-time setup: repo **Settings → Pages → Build and deployment → Source: GitHub Actions**.
- Custom domain later: add it under Settings → Pages, then change `SITE_URL` in the workflow.

`npm run build:preview` makes a version with relative links that opens without a server (used for the shareable preview).

## Before launch checklist

- [ ] Replace every `TODO` in `src/data/affiliates.ts` with your real affiliate links
- [ ] Add your story to `src/pages/about.astro`
- [ ] Keep only the programs you joined on `src/pages/disclosure.astro`
- [ ] Review `src/pages/privacy.astro`
- [ ] Connect the email signup form
- [ ] Add Google Analytics and Google Search Console

## Owner dashboard (/dashboard/)

Shows reach, visitors, affiliate clicks and commission. **The preview uses sample data and a pretend sign-in.** Before going live:

1. Protect `/dashboard/` with your host's login: Cloudflare Access (free for small teams) or Netlify password protection. Do not rely on the page's own form.
2. Connect real data: YouTube Analytics (reach), GA4 (visitors and affiliate-click events) and each affiliate network's reports (commission). The marketingskills-RK repo has GA4 and analytics guides for this.
