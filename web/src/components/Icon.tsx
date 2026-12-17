const PATHS = {
  back: "M15 5l-7 7 7 7",
  orbit: "M12 4a8 8 0 1 0 8 8M20 4v4h-4M12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z",
  walk: "M13 4.5a1.5 1.5 0 1 0 0 .01M9 21l2.5-6 2.5 2v4M8 11l3-3 3 1 2 3M11.5 15l1-5",
  pin: "M12 21s-6-5.6-6-11a6 6 0 1 1 12 0c0 5.4-6 11-6 11zM12 8.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3z",
  tour: "M5 18a2 2 0 1 0 0 .01M19 6a2 2 0 1 0 0 .01M7 18h7a3 3 0 0 0 0-6h-4a3 3 0 0 1 0-6h7",
  stats: "M4 20V10M10 20V4M16 20v-7M22 20H2",
  help: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17h.01",
  home: "M3 11l9-7 9 7M5 9.5V20h14V9.5",
  play: "M7 4.5v15l12-7.5z",
  stop: "M6 6h12v12H6z",
  plus: "M12 5v14M5 12h14",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13",
  copy: "M9 9h11v11H9zM5 15H4V4h11v1",
  close: "M6 6l12 12M18 6L6 18",
  camera: "M4 8h3l2-3h6l2 3h3v11H4zM12 11a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
  reset: "M4 12a8 8 0 1 0 2.3-5.6M4 4v4h4",
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name, label }: { name: IconName; label?: string }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden={label ? undefined : true} role={label ? "img" : undefined} aria-label={label}>
      <path d={PATHS[name]} />
    </svg>
  );
}
