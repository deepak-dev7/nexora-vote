import { copyFile, mkdir, readdir } from 'node:fs/promises';

const target = 'app/static/vendor';
await mkdir(target, { recursive: true });
const assets = {
  'chart.umd.js': 'chart.js/dist/chart.umd.js',
  'lucide.min.js': 'lucide/dist/umd/lucide.min.js',
  'inter.woff2': '@fontsource-variable/inter/files/inter-latin-wght-normal.woff2',
  'Inter.LICENSE': '@fontsource-variable/inter/LICENSE',
  'Chart.js.LICENSE': 'chart.js/LICENSE.md',
  'Lucide.LICENSE': 'lucide/LICENSE',
  'Tailwind.LICENSE': 'tailwindcss/LICENSE'
};
for (const [name, source] of Object.entries(assets)) {
  await copyFile('node_modules/' + source, target + '/' + name);
}
