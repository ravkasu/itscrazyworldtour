import { defineConfig } from 'astro/config';

// Change `site` to your real domain once you buy it (used for canonical URLs and the sitemap).
export default defineConfig({
  site: 'https://www.itscrazyworldtour.com',
  trailingSlash: 'always',
  build: { assets: 'assets' },
});
