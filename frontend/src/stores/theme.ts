import { create } from "zustand";

interface ThemeState {
  dark: boolean;
  toggle: () => void;
}

function initialDark(): boolean {
  if (typeof window === "undefined") return false;
  const stored = localStorage.getItem("theme");
  if (stored) return stored === "dark";
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

export const useThemeStore = create<ThemeState>((set) => ({
  dark: initialDark(),
  toggle: () =>
    set((s) => {
      const dark = !s.dark;
      localStorage.setItem("theme", dark ? "dark" : "light");
      document.documentElement.classList.toggle("dark", dark);
      return { dark };
    }),
}));

// Apply on load
if (typeof window !== "undefined") {
  document.documentElement.classList.toggle("dark", useThemeStore.getState().dark);
}
