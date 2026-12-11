import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';

export default defineConfig(({ command }) => ({
  root: fileURLToPath(new URL('.', import.meta.url)),
  base: './',
  // The CSP in index.html would block the dev server's inline refresh script.
  plugins: [
    react(),
    command === 'serve' && {
      name: 'dev-no-csp',
      transformIndexHtml: (html: string) => html.replace(/<meta http-equiv="Content-Security-Policy"[^>]*>/, ''),
    },
  ],
  build: { outDir: '../dist', emptyOutDir: true },
  test: { include: ['src/**/*.test.{ts,tsx}'] },
}));
