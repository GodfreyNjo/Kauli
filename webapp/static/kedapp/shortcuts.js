// Keyboard shortcuts: one table drives both the keys that work and the list shown in the shortcuts panel, so they cannot drift.
// Keys are matched by their physical position (event.code), so they work the same on any keyboard layout, Swahili, French or
// otherwise; the panel shows the label for the key as it appears on a US keyboard.

const IS_MAC = /Mac|iPhone|iPad/.test(navigator.platform);
const KEY_NAMES = { Equal: '=', Minus: '-', Comma: ',', Period: '.', BracketLeft: '[', BracketRight: ']', Slash: '/', Space: 'Space',
  ArrowRight: '→', ArrowLeft: '←', ArrowUp: '↑', ArrowDown: '↓' };

export const SHORTCUTS = [
  { scope: 'global', id: 'play', label: 'Play or pause', combo: { code: 'Space' } },
  { scope: 'global', id: 'undo', label: 'Undo', combo: { code: 'KeyZ', mod: true } },
  { scope: 'global', id: 'redo', label: 'Redo', combo: { code: 'KeyZ', mod: true, shift: true } },
  { scope: 'global', id: 'find', label: 'Find and replace', combo: { code: 'KeyF', mod: true }, typing: true },
  { scope: 'global', id: 'volume', label: 'Volume mode on or off', combo: { code: 'KeyV', alt: true }, typing: true },
  { scope: 'global', id: 'splitBg', label: 'Mark a background stretch (press twice)', combo: { code: 'KeyT', alt: true }, typing: true },
  { scope: 'global', id: 'zoomIn', label: 'Zoom the timeline in', combo: { code: 'Equal', alt: true }, typing: true },
  { scope: 'global', id: 'zoomOut', label: 'Zoom the timeline out', combo: { code: 'Minus', alt: true }, typing: true },
  { scope: 'global', id: 'keys', label: 'Show these shortcuts', combo: { code: 'Slash', mod: true }, typing: true },
  // ---- the same keys as Ereri, where KeDApp does not already use them for something else
  { scope: 'global', id: 'seekBack', label: 'Back 2 seconds', combo: { code: 'ArrowLeft' } },
  { scope: 'global', id: 'seekFwd', label: 'Forward 2 seconds', combo: { code: 'ArrowRight' } },
  { scope: 'global', id: 'back5', label: 'Back 5 seconds and play', combo: { code: 'ArrowLeft', shift: true } },
  { scope: 'global', id: 'slower', label: 'Play slower', combo: { code: 'BracketLeft' } },
  { scope: 'global', id: 'faster', label: 'Play faster', combo: { code: 'BracketRight' } },
  { scope: 'global', id: 'find', label: 'Find and replace', combo: { code: 'KeyF', mod: true, shift: true }, typing: true, hidden: true },
  { scope: 'segment', id: 'resynth', label: 'Resynthesize audio', combo: { code: 'KeyR', alt: true }, typing: true },
  { scope: 'segment', id: 'flag', label: 'Flag this line, or clear the flag', combo: { code: 'KeyG', alt: true }, typing: true },
  { scope: 'segment', id: 'playSegment', label: 'Play this line', combo: { code: 'KeyP', alt: true }, typing: true },
  { scope: 'segment', id: 'split', label: 'Split segment at cursor', combo: { code: 'Enter', mod: true }, typing: true },
  { scope: 'segment', id: 'mergeNext', label: 'Merge next segment', combo: { code: 'Equal', mod: true }, typing: true },
  { scope: 'segment', id: 'mergePrev', label: 'Merge previous segment', combo: { code: 'Equal', mod: true, shift: true }, typing: true },
  { scope: 'segment', id: 'retain', label: 'Delete the dub, keep the original sound', combo: { code: 'Backspace', mod: true }, typing: true },
  { scope: 'segment', id: 'createBelow', label: 'Create segment below', combo: { code: 'KeyI', alt: true, mod: true }, typing: true },
  { scope: 'segment', id: 'createAbove', label: 'Create segment above', combo: { code: 'KeyI', alt: true, shift: true }, typing: true },
  { scope: 'segment', id: 'next', label: 'Select next segment', combo: { code: 'Tab' }, typing: true, inLine: true },
  { scope: 'segment', id: 'prev', label: 'Select previous segment', combo: { code: 'Tab', shift: true }, typing: true, inLine: true },
  { scope: 'segment', id: 'toStart', label: 'Move playhead to the start of the segment', combo: { code: 'Comma', alt: true }, typing: true },
  { scope: 'segment', id: 'toEnd', label: 'Move playhead to the end of the segment', combo: { code: 'Period', alt: true }, typing: true },
  { scope: 'segment', id: 'nudgeFwd', label: 'Nudge segment forwards', combo: { code: 'ArrowRight', alt: true, shift: true }, typing: true },
  { scope: 'segment', id: 'nudgeBack', label: 'Nudge segment backwards', combo: { code: 'ArrowLeft', alt: true, shift: true }, typing: true },
  { scope: 'segment', id: 'trimFwd', label: 'Trim segment end forwards', combo: { code: 'BracketRight', alt: true }, typing: true },
  { scope: 'segment', id: 'trimBack', label: 'Trim segment end backwards', combo: { code: 'BracketLeft', alt: true }, typing: true },
  // ---- the same keys as Ereri
  { scope: 'segment', id: 'playFrom', label: 'Play on from this line', combo: { code: 'Space', shift: true }, typing: true, inLine: true },
  { scope: 'segment', id: 'saveNow', label: 'Save now', combo: { code: 'KeyS', mod: true }, typing: true },
  { scope: 'segment', id: 'resynth', label: 'Save and resynthesize', combo: { code: 'KeyS', mod: true, shift: true }, typing: true },
  { scope: 'segment', id: 'retranslate', label: 'Translate this line again from the original', combo: { code: 'KeyR', alt: true, shift: true }, typing: true },
  { scope: 'segment', id: 'speaker', label: 'Change or name the speaker', combo: { code: 'KeyS', alt: true }, typing: true },
  { scope: 'segment', id: 'flag', label: 'Flag this line, or clear the flag', combo: { code: 'KeyF', alt: true }, typing: true, hidden: true },
  { scope: 'segment', id: 'nextFlag', label: 'Next flagged line', combo: { code: 'ArrowDown', alt: true }, typing: true },
  { scope: 'segment', id: 'prevFlag', label: 'Previous flagged line', combo: { code: 'ArrowUp', alt: true }, typing: true },
  { scope: 'segment', id: 'next', label: 'Next line', combo: { code: 'ArrowDown', mod: true }, typing: true },
  { scope: 'segment', id: 'prev', label: 'Previous line', combo: { code: 'ArrowUp', mod: true }, typing: true },
  { scope: 'segment', id: 'mergeNext', label: 'Merge next segment', combo: { code: 'KeyM', mod: true }, typing: true, hidden: true },
  { scope: 'segment', id: 'split', label: 'Split segment at cursor', combo: { code: 'KeyK', alt: true }, typing: true, hidden: true },
  { scope: 'segment', id: 'bookmark', label: 'Bookmark this line (only you see it)', combo: { code: 'KeyB', alt: true }, typing: true },
  { scope: 'segment', id: 'caseFirst', label: 'Change the case of the first letter', combo: { code: 'KeyU', alt: true }, typing: true },
  { scope: 'segment', id: 'caseAll', label: 'Change the case of the whole line', combo: { code: 'KeyU', alt: true, shift: true }, typing: true },
  { scope: 'segment', id: 'capitals', label: 'Whole line in capitals', combo: { code: 'Comma', mod: true }, typing: true },
  { scope: 'segment', id: 'quote', label: 'Quote mark at the start', combo: { code: 'KeyQ', alt: true }, typing: true },
  { scope: 'segment', id: 'cutOff', label: 'Cut-off speech (--) at the end', combo: { code: 'KeyD', alt: true }, typing: true },
  { scope: 'segment', id: 'inaudible', label: '[inaudible] on or off', combo: { code: 'KeyN', alt: true }, typing: true },
  { scope: 'segment', id: 'crosstalk', label: 'Crosstalk (>>) on or off', combo: { code: 'KeyL', alt: true }, typing: true },
  { scope: 'segment', id: 'macro', label: 'Insert macro 1 to 10', combo: { code: 'Digit1', mod: true }, typing: true, shown: 'Ctrl 1 … 0' },
  ...['2', '3', '4', '5', '6', '7', '8', '9', '0'].map((d) => ({ scope: 'segment', id: 'macro', label: '', combo: { code: `Digit${d}`, mod: true }, typing: true, hidden: true })),
];

export function display(combo) {
  const keys = [];
  if (combo.mod) keys.push(IS_MAC ? '⌘' : 'Ctrl');
  if (combo.alt) keys.push(IS_MAC ? '⌥' : 'Alt');
  if (combo.shift) keys.push(IS_MAC ? '⇧' : 'Shift');
  keys.push(KEY_NAMES[combo.code] || combo.code.replace(/^(Key|Digit)/, ''));
  return keys;
}

const matches = (e, c) => e.code === c.code && !!c.mod === (IS_MAC ? e.metaKey : e.ctrlKey) && !!c.alt === e.altKey && !!c.shift === e.shiftKey;

export function installShortcuts(actions) {
  document.addEventListener('keydown', (e) => {
    const target = e.target, typing = /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName) || target.isContentEditable;
    const inLine = !!target.closest && !!target.closest('.kd-tgt');
    const hit = SHORTCUTS.find((s) => matches(e, s.combo) && (!typing || s.typing) && (!s.inLine || inLine));
    if (!hit || !actions[hit.id]) return;
    e.preventDefault();
    actions[hit.id](e);
  });
}
