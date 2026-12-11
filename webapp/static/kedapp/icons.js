// KeDApp's icons: small outline drawings so the screen can say things with a picture instead of a sentence.
// The rabbit and the turtle are the speed signs: a rabbit when a voice is rushed, a turtle when it drags.

const P = {
  play: '<path d="M7 4.5v15l12-7.5z" fill="currentColor"/>',
  back5: '<path d="M3.5 4.5v5h5"/><path d="M4 9.5a8.5 8.5 0 1 1 1.5 7"/><text x="12.6" y="15.6" text-anchor="middle" font-size="8.5" font-weight="700" font-family="Inter, system-ui, sans-serif" fill="currentColor" stroke="none">5</text>',
  pause: '<path d="M8 5v14M16 5v14"/>',
  undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/>',
  redo: '<path d="m15 14 5-5-5-5"/><path d="M20 9H9a5 5 0 0 0 0 10h3"/>',
  volume: '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"/>',
  mute: '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="m17 9 5 6M22 9l-5 6"/>',
  search: '<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>',
  speakers: '<circle cx="9" cy="8" r="3.2"/><path d="M3 20c0-3.5 2.7-6 6-6s6 2.5 6 6"/><path d="M16 5.2a3.2 3.2 0 0 1 0 5.6M18 14.4c1.8.8 3 2.6 3 5.6"/>',
  review: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4h6v3H9zM8.5 13l2.2 2.2 4.3-4.6"/>',
  profile: '<path d="M4 6h8M8 6v1c0 3-2 5-4.5 6M5 11c1.5 1.3 3.200 2.200 5 2.700"/><path d="m13 20 4-10 4 10M14.500 17h5"/>',
  keys: '<rect x="2.500" y="6" width="19" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3.500 7 8.500 6 8.500-6"/>',
  ereri: '<path d="M5 20h14M7 16l9.500-9.500a2 2 0 0 1 3 3L10 19l-4 1z"/>',
  back: '<path d="M15 5 8 12l7 7"/>',
  returnJob: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 6 6v3"/>',
  finish: '<path d="m5 12.500 4.500 4.500L19 7.500"/>',
  rabbit: '<path d="M15 4.500c-.6-2 .2-3 1.200-2.800 1 .2 1.300 1.700.800 3.800"/><path d="M13.200 8.200c1.500-1 3.800-.8 5.200.8 1.200 1.300 1.200 3.300-.2 4.400H8.800c-2.300 0-4.300-1.600-4.300-3.600S6.400 6.500 8.800 7.200c1.500.4 3 .4 4.400 1z"/><path d="M8 14.600 6.500 18M12 14.800l-1 3.200M16.500 14.800 18 18"/><circle cx="16.800" cy="9.700" r=".7" fill="currentColor"/>',
  turtle: '<path d="M4.500 16c0-4.200 3.200-7.500 7.500-7.500s7.500 3.300 7.500 7.500z"/><path d="M19.500 13.500h1.800a1.600 1.600 0 0 1 0 3.200h-1.800"/><path d="M8 16v2.500M16 16v2.500M9 12.500l2 2.500 2-2.500 2 2.500"/>',
  ok: '<circle cx="12" cy="12" r="8"/><path d="m8.500 12.200 2.500 2.500 4.500-5"/>',
  warn: '<path d="M12 4 2.500 20h19z"/><path d="M12 10v4.500M12 17.500v.01"/>',
  resynth: '<path d="M20 11a8 8 0 0 0-14.500-3.500L4 9M4 4v5h5"/><path d="M4 13a8 8 0 0 0 14.500 3.500L20 15M20 20v-5h-5"/>',
  stale: '<path d="M20 11a8 8 0 0 0-14.500-3.500L4 9M4 4v5h5"/><circle cx="12" cy="12" r="1" fill="currentColor"/>',
  missing: '<path d="M9 5a3 3 0 0 1 6 0v5M5 11a7 7 0 0 0 11.500 5.300M12 18v3"/><path d="m3 3 18 18"/>',
  nospace: '<path d="M4 8h8v8H4zM12 8h8v8h-8z" stroke-dasharray="2 2"/><path d="M12 5v14"/>',
  early: '<path d="M9 7 4 12l5 5"/><path d="M4 12h16"/><path d="M20 6v12"/>',
  late: '<path d="m15 7 5 5-5 5"/><path d="M20 12H4"/><path d="M4 6v12"/>',
  mergeNext: '<path d="M12 4v8M8.500 9 12 12.500 15.500 9"/><rect x="5" y="14" width="14" height="6" rx="1.500"/>',
  mergePrev: '<path d="M12 20v-8M8.500 15 12 11.500 15.500 15"/><rect x="5" y="4" width="14" height="6" rx="1.500"/>',
  split: '<circle cx="6" cy="6.500" r="2.500"/><circle cx="6" cy="17.500" r="2.500"/><path d="m8 8 12 9M8 16l12-9"/>',
  pauseTag: '<rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/>',
  say: '<path d="M4 5h16v11H11l-5 4v-4H4z"/><path d="M8 9.500h8M8 12.500h5"/>',
  music: '<path d="M9 18V6l10-2v12"/><circle cx="6.500" cy="18" r="2.500"/><circle cx="16.500" cy="16" r="2.500"/>',
  smile: '<circle cx="12" cy="12" r="8.500"/><path d="M8.500 14c.8 1.300 2 2 3.500 2s2.700-.7 3.500-2M9 9.500v.01M15 9.500v.01"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  download: '<path d="M12 4v11M7.500 11 12 15.500 16.500 11M5 20h14"/>',
  clone: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  heard: '<path d="m5 12.500 4.500 4.500L19 7.500"/>',
  background: '<path d="M3 15c2-6 3-6 5 0s3 6 5 0 3-6 5 0 2 4 3 3"/>',
  original: '<path d="M4 14c1.500-5 2.500-5 4 0s2.500 5 4 0 2.500-5 4 0 2 3 4 2"/>',
  dub: '<path d="M4 14c1.500-5 2.500-5 4 0s2.500 5 4 0 2.500-5 4 0 2 3 4 2"/><path d="M3 20h18"/>',
  flag: '<path d="M5 21V4"/><path d="M5 4h12l-2.500 4L17 12H5"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  macro: '<path d="M13 3 5 14h6l-1 7 8-11h-6z"/>',
  download: '<path d="M12 4v11"/><path d="m7 11 5 5 5-5"/><path d="M5 20h14"/>',
};

export function svg(name, size = 20) {
  return `<svg class="kd-svg" viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[name] || ''}</svg>`;
}

// The same drawing as a node, parsed once and copied after that: a long job draws thousands of these.
const made = new Map();
export function node(name, size = 20) {
  const key = `${name}:${size}`;
  if (!made.has(key)) { const t = document.createElement('template'); t.innerHTML = svg(name, size); made.set(key, t); }
  return made.get(key).content.firstChild.cloneNode(true);
}

// Fill every element marked data-icon="name" with its drawing.
export function apply(root) {
  root.querySelectorAll('[data-icon]').forEach((el) => { el.innerHTML = svg(el.dataset.icon, Number(el.dataset.size) || 20); });
}
