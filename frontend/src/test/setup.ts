import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach, beforeEach, vi } from 'vitest';

function createMemoryStorage(): Storage {
  const store = new Map<string, string>();
  return {
    get length() {
      return store.size;
    },
    clear() {
      store.clear();
    },
    getItem(key: string) {
      return store.has(key) ? (store.get(key) ?? null) : null;
    },
    key(index: number) {
      return Array.from(store.keys())[index] ?? null;
    },
    removeItem(key: string) {
      store.delete(key);
    },
    setItem(key: string, value: string) {
      store.set(String(key), String(value));
    },
  };
}

function installLocalStorageFallbackIfMissing(): void {
  if (
    typeof window !== 'undefined' &&
    (typeof window.localStorage?.getItem !== 'function' ||
      typeof window.localStorage?.setItem !== 'function' ||
      typeof window.localStorage?.clear !== 'function')
  ) {
    const memoryStorage = createMemoryStorage();
    Object.defineProperty(window, 'localStorage', {
      configurable: true,
      writable: true,
      value: memoryStorage,
    });
    Object.defineProperty(globalThis, 'localStorage', {
      configurable: true,
      writable: true,
      value: memoryStorage,
    });
  }
}

// Node 26 exposes an unconfigured localStorage stub when --localstorage-file is omitted.
installLocalStorageFallbackIfMissing();

beforeEach(() => {
  installLocalStorageFallbackIfMissing();
});

afterEach(() => {
  cleanup();
  if (typeof window !== 'undefined' && typeof window.localStorage?.clear === 'function') {
    window.localStorage.clear();
  }
  if (typeof window !== 'undefined' && typeof window.sessionStorage?.clear === 'function') {
    window.sessionStorage.clear();
  }
  vi.restoreAllMocks();
});
