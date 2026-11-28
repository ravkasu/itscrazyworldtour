// Brand-style illustrations and rough price tiers for product cards.
// Amazon's rules: don't copy Amazon product photos, and don't show fixed prices
// (they must be live). So cards use our own icons and a Budget/Mid/Premium tier.

export type Tier = 1 | 2 | 3;
export const TIER_LABEL: Record<Tier, string> = { 1: 'Budget', 2: 'Mid-range', 3: 'Premium' };
export const TIER_SIGN: Record<Tier, string> = { 1: '₹', 2: '₹₹', 3: '₹₹₹' };

// 24x24 stroke icons (currentColor).
export const ICONS: Record<string, string> = {
  drone: '<circle cx="5" cy="6" r="2.5"/><circle cx="19" cy="6" r="2.5"/><circle cx="5" cy="18" r="2.5"/><circle cx="19" cy="18" r="2.5"/><rect x="9" y="9.5" width="6" height="5" rx="1.5"/><path d="M7 7.8 9 9.5M17 7.8 15 9.5M7 16.2 9 14.5M17 16.2 15 14.5"/>',
  battery: '<rect x="3" y="7" width="16" height="10" rx="2"/><path d="M21 10.5v3M7 10v4M10.5 10v4"/>',
  camera: '<path d="M4 8h3l2-2.5h6L17 8h3a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/><circle cx="12" cy="13" r="3.5"/>',
  filter: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4.5"/><path d="M6.5 6.5l11 11" opacity=".5"/>',
  card: '<path d="M7 3h7l4 4v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z"/><path d="M9 3v4M12 3v4M15 4v3"/>',
  power: '<rect x="6" y="3" width="12" height="18" rx="2.5"/><path d="M12.8 7.5 10 12.3h4L11.2 17"/>',
  jacket: '<path d="M9 3 12 5l3-2 5 3v6h-3v9H7v-9H4V6z"/><path d="M12 5v16"/>',
  rain: '<path d="M4 13a8 8 0 0 1 16 0z"/><path d="M12 13v6a2 2 0 0 1-4 0"/><path d="M12 2.5v2"/>',
  shoe: '<path d="M3 16v-5l4-.5 3 2.5 5 1 5 1.2a1.5 1.5 0 0 1 1 1.4V18H3z"/><path d="M3 18h18"/>',
  sandal: '<path d="M7 4c3 0 5 3 5 8s-1 8-5 8-4-4-4-8 1-8 4-8z"/><path d="M4 10l8-1M4 14l8 1"/>',
  pouch: '<path d="M8 3c0 3 1.5 5 4 6.5C14.5 8 16 6 16 3"/><rect x="6" y="10" width="12" height="10" rx="2.5"/><path d="M6 14h12"/>',
  hat: '<path d="M2.5 16c3 2 16 2 19 0"/><path d="M6 15.5V12a6 6 0 0 1 12 0v3.5"/><circle cx="19" cy="5" r="2"/><path d="M19 1.5v.8M22.5 5h-.8"/>',
  bottle: '<path d="M10 2.5h4V5l1.5 2.5V20a1.5 1.5 0 0 1-1.5 1.5h-4A1.5 1.5 0 0 1 8.5 20V7.5L10 5z"/><path d="M8.5 11h7M8.5 16h7"/>',
  poles: '<path d="M8 3l-2 18M16 3l2 18"/><path d="M6.5 4.5h3M14.5 4.5h3M5 19h2.5M16.5 19H19"/>',
  plug: '<rect x="5" y="8" width="14" height="10" rx="2"/><path d="M9 8V4M15 8V4M12 18v3"/>',
  cloth: '<path d="M8 3h8l4 4-3 2v12H7V9L4 7z"/><path d="M10 3c0 2 1 3 2 3s2-1 2-3"/>',
  bag: '<path d="M8 7V5a4 4 0 0 1 8 0v2"/><rect x="4.5" y="7" width="15" height="14" rx="3"/><path d="M9 13h6"/>',
  book: '<path d="M4 5a2 2 0 0 1 2-2h13v15H6a2 2 0 0 0-2 2z"/><path d="M4 20a2 2 0 0 0 2 2h13v-4"/><path d="M8 7h7"/>',
  spray: '<rect x="8" y="9" width="8" height="12" rx="2"/><path d="M10 9V6h4v3M14 6h3"/><path d="M19.5 4.5l1-1M19.5 7.5l1 1M20 6h1.5" />',
  pillow: '<path d="M6 7a7 7 0 0 1 12 0c1.5 2.5 1.5 7.5-1 10.5M6 7c-1.5 2.5-1.5 7.5 1 10.5"/><path d="M8.5 9.5a4 4 0 0 1 7 0"/>',
  gimbal: '<rect x="8" y="2.5" width="8" height="5" rx="1"/><path d="M12 7.5v3M9 10.5h6v3H9zM12 13.5V21M9.5 21h5"/>',
  gift: '<rect x="4" y="9" width="16" height="12" rx="1.5"/><path d="M12 9v12M3 9h18"/><path d="M12 9C10 6 7 5.5 7 7.5S10 9 12 9c2 0 5 .5 5-1.5S14 6 12 9"/>',
};

// First match wins: [keyword regex, icon, tier]
const RULES: [RegExp, string, Tier][] = [
  [/batter/i, 'battery', 3],
  [/drone/i, 'drone', 3],
  [/gimbal|action camera/i, 'gimbal', 3],
  [/nd filter|filter/i, 'filter', 2],
  [/microsd|sd card/i, 'card', 2],
  [/power bank/i, 'power', 2],
  [/poncho/i, 'rain', 1],
  [/down|fleece/i, 'jacket', 3],
  [/rain jacket|jacket/i, 'jacket', 2],
  [/trekking shoe/i, 'shoe', 3],
  [/sandal/i, 'sandal', 1],
  [/shoe/i, 'shoe', 2],
  [/pouch/i, 'pouch', 1],
  [/hat|sunscreen|sunglass/i, 'hat', 1],
  [/bottle/i, 'bottle', 2],
  [/pole/i, 'poles', 2],
  [/adapter/i, 'plug', 1],
  [/kurta|dupatta|sarong|wrap/i, 'cloth', 1],
  [/daypack|backpack|bag/i, 'bag', 2],
  [/guide ?book|book/i, 'book', 1],
  [/mosquito|repellent/i, 'spray', 1],
  [/pillow/i, 'pillow', 1],
];

export function artFor(name: string): { icon: string; tier: Tier } {
  for (const [re, icon, tier] of RULES) if (re.test(name)) return { icon, tier };
  return { icon: 'gift', tier: 2 };
}

/** Cheapest tier first; keeps original order within a tier. */
export const byTier = <T extends { name: string }>(list: T[]) =>
  list.map((x, i) => ({ x, i, t: artFor(x.name).tier })).sort((a, b) => a.t - b.t || a.i - b.i).map((o) => o.x);
