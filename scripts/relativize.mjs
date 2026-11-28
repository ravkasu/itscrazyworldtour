// Rewrites root-relative links ("/gear/") to relative file links ("../gear/index.html")
// so the built site can be opened from a folder or a preview host without a web server.
// Not needed for normal hosting (Netlify, Cloudflare Pages, GitHub Pages).
import { readdirSync, readFileSync, writeFileSync, statSync } from 'node:fs';
import { join, relative, dirname, posix } from 'node:path';

const root = process.argv[2] || 'dist';
const files = [];
(function walk(d) { for (const f of readdirSync(d)) { const p = join(d, f); statSync(p).isDirectory() ? walk(p) : p.endsWith('.html') && files.push(p); } })(root);

for (const file of files) {
  const dir = dirname(relative(root, file));
  let html = readFileSync(file, 'utf8');
  html = html.replace(/(href|src)="\/(?!\/)([^"#?]*)([^"]*)"/g, (_, attr, path, rest) => {
    let target = path === '' || path.endsWith('/') ? path + 'index.html' : path;
    let rel = posix.relative(dir === '.' ? '' : dir.split('\\').join('/'), target) || 'index.html';
    return `${attr}="${rel}${rest}"`;
  });
  // srcset="/a.webp 1200w, /b.webp 2400w"
  html = html.replace(/srcset="([^"]*)"/g, (_, list) => 'srcset="' + list.split(',').map((part) => {
    const [url, ...rest] = part.trim().split(/\s+/);
    if (!url.startsWith('/') || url.startsWith('//')) return part.trim();
    const rel = posix.relative(dir === '.' ? '' : dir.split('\\').join('/'), url.slice(1));
    return [rel, ...rest].join(' ');
  }).join(', ') + '"');
  writeFileSync(file, html);
}
console.log(`relativized ${files.length} pages`);
