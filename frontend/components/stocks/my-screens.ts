/**
 * The user's own saved screens, kept in this browser's localStorage.
 *
 * A screen is just a name plus its `/stocks?...` URL, so anything the filters
 * can express (preset, conditions, sector, search, sort) can be saved.
 */

import { useSyncExternalStore } from "react";

export interface SavedScreen {
  name: string;
  href: string;
}

const KEY = "stocks:my-screens:v1";
const EVENT = "stocks:my-screens";
const EMPTY: SavedScreen[] = [];

let cachedRaw: string | null = null;
let cached: SavedScreen[] = EMPTY;

function read(): SavedScreen[] {
  const raw = window.localStorage.getItem(KEY);
  if (raw === cachedRaw) return cached;
  cachedRaw = raw;
  try {
    const parsed = JSON.parse(raw ?? "[]") as unknown;
    cached = Array.isArray(parsed)
      ? parsed.filter(
          (s): s is SavedScreen =>
            typeof s?.name === "string" && typeof s?.href === "string" && s.href.startsWith("/stocks"),
        )
      : EMPTY;
  } catch {
    cached = EMPTY;
  }
  return cached;
}

function write(screens: SavedScreen[]) {
  window.localStorage.setItem(KEY, JSON.stringify(screens));
  window.dispatchEvent(new Event(EVENT));
}

function subscribe(onChange: () => void) {
  window.addEventListener(EVENT, onChange);
  window.addEventListener("storage", onChange); // other tabs
  return () => {
    window.removeEventListener(EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function useMyScreens() {
  const screens = useSyncExternalStore(subscribe, read, () => EMPTY);
  return {
    screens,
    /** Save (or overwrite, by name) a screen. */
    save(name: string, href: string) {
      const rest = read().filter((s) => s.name.toLowerCase() !== name.toLowerCase());
      write([...rest, { name, href }]);
    },
    remove(name: string) {
      write(read().filter((s) => s.name !== name));
    },
  };
}
