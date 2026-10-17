import { defineConfig } from 'vitest/config';

// Rendre les composants React dans un DOM local, sans serveur ni compte Google.
export default defineConfig({
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.js'],
  },
});
