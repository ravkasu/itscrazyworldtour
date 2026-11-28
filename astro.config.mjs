import { defineConfig } from 'astro/config';

// Public address of the site, used for canonical URLs.
// GitHub Pages: https://ravkasu.github.io/itscrazyworldtour
// When you add a custom domain, set SITE_URL in .github/workflows/deploy.yml to it.
export default defineConfig({
  site: process.env.SITE_URL || 'https://ravkasu.github.io/itscrazyworldtour',
  trailingSlash: 'always',
  build: { assets: 'assets' },
});
