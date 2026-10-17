import { afterEach, vi } from 'vitest';
import { cleanup } from '@testing-library/react';

// Isoler le DOM et les réponses HTTP entre les scénarios de recette.
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  sessionStorage.clear();
  localStorage.clear();
});
