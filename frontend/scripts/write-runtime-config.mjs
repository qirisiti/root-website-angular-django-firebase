import { writeFileSync } from 'node:fs';

const backendUrl = process.env.BACKEND_URL?.trim();
let adminUrl = '/admin/';
if (backendUrl) {
  const backend = new URL(backendUrl);
  if (!['http:', 'https:'].includes(backend.protocol)) {
    throw new Error('BACKEND_URL must use HTTP or HTTPS.');
  }
  adminUrl = new URL('/admin/', backend).href;
}

writeFileSync(
  new URL('../public/runtime-config.json', import.meta.url),
  JSON.stringify({ adminUrl }) + '\n',
);
