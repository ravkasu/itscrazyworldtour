// Gradient "skies" used as card and hero backgrounds (sunrise, dusk, river, saffron...).
export const TONES = [
  ['#ff7a18', '#af002d', '#319197'],
  ['#f857a6', '#ff5858', '#ffb347'],
  ['#4776e6', '#8e54e9', '#f857a6'],
  ['#ff9966', '#ff5e62', '#6a3093'],
  ['#11998e', '#38ef7d', '#ffd200'],
  ['#fc466b', '#3f5efb', '#00c6ff'],
  ['#f7971e', '#ffd200', '#ff6a00'],
  ['#8e2de2', '#4a00e0', '#ff6a88'],
];
export function tone(key: string) {
  let h = 0;
  for (const c of key) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  const [a, b, c] = TONES[h % TONES.length];
  return `--g1:${a};--g2:${b};--g3:${c}`;
}
