// ─────────────────────────────────────────────────────────────
// AFFILIATE LINKS: the only file you need to edit after joining programs.
// Replace each `url` with your own tracked link. Until then they point to
// the partner's normal homepage (no commission is earned).
// Links render with rel="sponsored nofollow noopener" automatically.
// ─────────────────────────────────────────────────────────────

// Amazon Associates India tracking ID. Every Amazon link built below carries it.
export const AMAZON_TAG = 'itscrazyworld-21';
/** Amazon.in search link with your tag, e.g. amazon('DJI Mini 4 Pro'). Swap for exact product links (SiteStripe) when you can. */
export const amazon = (query: string) =>
  `https://www.amazon.in/s?k=${encodeURIComponent(query)}&tag=${AMAZON_TAG}`;

// ─────────────────────────────────────────────────────────────
// SAVED PRODUCT LINKS (from Amazon SiteStripe). Reuse anywhere:
// on the site via `LINKS.<id>.url`, in YouTube descriptions via `short`.
// Add new ones here and reference them from a guide's shop list with `link: <id>`.
// ─────────────────────────────────────────────────────────────
export type SavedLink = { name: string; url: string; short?: string; why: string; tag: string; added: string };
export const LINKS: Record<string, SavedLink> = {
  'neck-pouch': {
    name: 'Anti-theft travel neck pouch',
    url: 'https://www.amazon.in/s?k=travel+neck+pouch+anti+theft&linkCode=ll2&tag=itscrazyworld-21&linkId=4dbe44f69edafaeff2cdf8d68f16e68a&ref_=as_li_ss_tl',
    short: 'https://amzn.to/3XwsWGg', // for YouTube descriptions and social bios
    why: 'Keeps phone, cash and ID under your clothes in crowded darshan queues and ghats.',
    tag: 'Travel',
    added: '2026-11-28',
  },
};

export type Partner = {
  name: string;
  url: string;
  blurb: string;
  category: 'stay' | 'tours' | 'transport' | 'insurance' | 'connectivity' | 'gear';
  /** Build a destination-specific link (search for a city). Optional. */
  search?: (city: string) => string;
};

export const PARTNERS: Record<string, Partner> = {
  booking: {
    name: 'Booking.com',
    category: 'stay',
    url: 'https://www.booking.com/', // TODO: your Booking.com affiliate link (aid=...)
    blurb: 'Widest choice of hotels and guesthouses near temples, with free cancellation on most rooms.',
    search: (city) => `https://www.booking.com/searchresults.html?ss=${encodeURIComponent(city)}`, // TODO: append &aid=YOUR_ID
  },
  agoda: {
    name: 'Agoda',
    category: 'stay',
    url: 'https://www.agoda.com/', // TODO: your Agoda partner link (cid=...)
    blurb: 'Often cheapest for budget hotels in India and Southeast Asia.',
  },
  makemytrip: {
    name: 'MakeMyTrip',
    category: 'transport',
    url: 'https://www.makemytrip.com/', // TODO: your MakeMyTrip affiliate link
    blurb: 'Flights, trains, buses and holiday packages across India in one app.',
  },
  getyourguide: {
    name: 'GetYourGuide',
    category: 'tours',
    url: 'https://www.getyourguide.com/', // TODO: your GetYourGuide partner link (partner_id=...)
    blurb: 'Guided temple tours, day trips and skip-the-line tickets.',
    search: (city) => `https://www.getyourguide.com/s/?q=${encodeURIComponent(city)}`, // TODO: append &partner_id=YOUR_ID
  },
  insurance: {
    name: 'Travel insurance',
    category: 'insurance',
    url: '#', // TODO: e.g. SafetyWing, World Nomads or an Indian insurer's affiliate link
    blurb: 'Cover for medical emergencies, especially for high-altitude yatras like Char Dham.',
  },
  esim: {
    name: 'Travel eSIM',
    category: 'connectivity',
    url: '#', // TODO: e.g. Airalo or Holafly affiliate link (for visitors coming from abroad)
    blurb: 'Mobile data from the moment you land, no local SIM paperwork.',
  },
};

// Gear you actually use. Links are Amazon.in searches carrying your tag.
// Tip: replace each with the exact product link from Amazon SiteStripe once you pick models.
export const GEAR = [
  { name: 'DJI Mini series drone', why: 'Under 250 g, easier to carry and fly legally in more places. Most of the channel’s aerial shots start here.', url: amazon('DJI Mini drone'), tag: 'Drone' },
  { name: 'Spare drone batteries', why: 'Temple sites are big; one battery is never enough for sunrise and sunset.', url: amazon('DJI Mini intelligent flight battery'), tag: 'Drone' },
  { name: 'Action camera or phone gimbal', why: 'For walkthroughs inside temple complexes where drones are not allowed.', url: amazon('smartphone gimbal stabilizer'), tag: 'Camera' },
  { name: 'ND filter set', why: 'Smooth, cinematic motion in harsh Indian midday light.', url: amazon('DJI Mini ND filter set'), tag: 'Camera' },
  { name: 'Fast microSD cards (V30 or better)', why: '4K footage fills cards quickly; carry two.', url: amazon('microSD card V30 128GB'), tag: 'Camera' },
  { name: '20,000 mAh power bank', why: 'Long darshan queues and train rides drain phones.', url: amazon('20000mAh power bank fast charging'), tag: 'Travel' },
  { name: 'Light rain jacket', why: 'Essential for the hills: Char Dham, Himachal and the Western Ghats.', url: amazon('lightweight rain jacket packable'), tag: 'Travel' },
  { name: LINKS['neck-pouch'].name, why: LINKS['neck-pouch'].why, url: LINKS['neck-pouch'].url, tag: LINKS['neck-pouch'].tag },
  { name: 'Slip-on shoes', why: 'You remove footwear at every temple. Laces get old fast.', url: amazon('slip on walking shoes'), tag: 'Travel' },
];
