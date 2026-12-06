// The lines under the timeline: the original on the left, the dub on the right (where the editing happens).
// Pictures do the talking: a rabbit for a rushed voice, a turtle for a dragging one, small icons for flags and tools.

export function createCards(core, host, actions) {
  const { store, fmtStamp, icons } = core;
  const rows = new Map();
  const saveTimers = new Map();
  const inflight = new Map();                  // a save on its way for a line

  const make = (tag, cls, text) => { const el = document.createElement(tag); if (cls) el.className = cls; if (text !== undefined) el.textContent = text; return el; };
  const icon = (name, title, cls = 'kd-ic') => { const el = make('span', cls); el.append(icons.node(name, 16)); el.title = title; el.setAttribute('aria-label', title); return el; };
  const tool = (name, title, fn) => { const b = make('button', 'kd-tool'); b.type = 'button'; b.title = title; b.setAttribute('aria-label', title); b.append(icons.node(name, 16)); b.addEventListener('click', fn); return b; };
  // A text box as tall as its words. Where the browser can size it itself there is nothing to measure; elsewhere it is
  // measured, which costs a layout each time, so it is done only for the boxes that need it.
  const SELF_SIZING = typeof CSS !== 'undefined' && CSS.supports && CSS.supports('field-sizing', 'content');
  const fitBox = (ta) => { if (SELF_SIZING) return; ta.style.height = 'auto'; ta.style.height = `${ta.scrollHeight}px`; };
  let selectedRow = null;
  // Bookmarks: a personal marker on a line, kept in this browser only (as in Ereri), never part of the job.
  const markKey = `kedapp-bookmarks-${store.orderId}`;
  let marked;
  try { marked = new Set(JSON.parse(localStorage.getItem(markKey) || '[]')); } catch (e) { marked = new Set(); }

  const nameOf = (seg) => seg.speaker_name || seg.speaker;
  const FLAG_ICON = { too_fast: 'rabbit', too_short: 'turtle', missing_audio: 'missing', stale: 'stale', no_room: 'nospace', ends_early: 'early', runs_long: 'late' };

  function toolbar(seg) {
    const bar = make('div', 'kd-tools');
    if (seg.retain) {
      bar.append(tool('say', 'Add a dubbed voice here', () => actions.restore(seg.id)), tool('close', 'Remove this stretch', () => actions.remove(seg.id)));
      return bar;
    }
    bar.append(
      tool('resynth', 'Resynthesize (Alt+R)', () => actions.resynth(seg.id)),
      tool('mergePrev', 'Merge with the line above (Ctrl+Shift+=)', () => actions.merge(seg.id, 'previous')),
      tool('mergeNext', 'Merge with the line below (Ctrl+=)', () => actions.merge(seg.id, 'next')),
      tool('split', 'Split at the cursor (Ctrl+Enter)', () => actions.split(seg.id)),
      tool('pauseTag', 'Insert a pause', () => actions.insert(seg.id, '<pause />')),
      tool('say', 'Say it another way: {v:written|spoken}', () => actions.insert(seg.id, '{v:written|spoken}')),
      tool('music', 'Keep the original sound (Ctrl+Backspace)', () => actions.retain(seg.id)),
    );
    if (store.level.emotion) bar.append(tool('smile', 'Add an emotion (Premium)', () => actions.insert(seg.id, '{e:soft}')));
    return bar;
  }

  function speakerChip(seg) {
    const chip = make('button', 'kd-chip', nameOf(seg));
    chip.type = 'button'; chip.title = 'Rename this speaker, or move this line to another speaker';
    chip.addEventListener('click', (e) => {
      e.stopPropagation();
      // A name box with the other speakers offered: type a new name to rename this speaker, or pick (or type) another
      // speaker's name to move this line to them. Enter or leaving the box saves; Escape puts it back.
      const input = make('input', 'kd-name'), list = make('datalist'), listId = `kd-names-${seg.id}`;
      input.value = nameOf(seg); input.setAttribute('list', listId); input.setAttribute('aria-label', 'Speaker name'); input.maxLength = 40;
      list.id = listId;
      store.speakers.filter((s) => s.id !== seg.speaker).forEach((s) => list.append(new Option(s.name || s.id)));
      let finished = false;
      const done = (save) => {
        if (finished) return; finished = true;
        const value = input.value.trim(), other = store.speakers.find((s) => s.id !== seg.speaker && [s.id, s.name].includes(value));
        list.remove(); input.replaceWith(chip);
        if (!save || value === nameOf(seg)) return;
        if (other) actions.speaker(seg.id, other.id); else actions.renameSpeaker(seg.speaker, value);
      };
      input.addEventListener('keydown', (k) => { if (k.key === 'Enter') done(true); else if (k.key === 'Escape') done(false); });
      input.addEventListener('blur', () => done(true));
      chip.replaceWith(input); input.after(list); input.focus(); input.select();
    });
    return chip;
  }

  function status(seg) {
    const box = make('span', 'kd-status');
    if (seg.rate) {
      const kind = seg.rate > 1.1 ? 'fast' : seg.rate < 0.75 ? 'slow' : 'ok';
      const chip = make('span', `kd-rate ${kind}`);
      chip.append(icons.node(kind === 'fast' ? 'rabbit' : kind === 'slow' ? 'turtle' : 'ok', 17));
      chip.append(`${seg.rate.toFixed(2)}×`);
      chip.title = kind === 'fast' ? 'Too fast: give it more room or fewer words' : kind === 'slow' ? 'Too slow: shorten the block' : 'A natural speed';
      box.append(chip);
    }
    seg.flags.filter((f) => !['too_fast', 'too_short'].includes(f.code)).forEach((f) => {
      const flag = icon(FLAG_ICON[f.code] || 'warn', f.label, `kd-flag ${f.code}`);
      box.append(flag);
    });
    seg.markup.forEach((m) => box.append(icon('warn', m, 'kd-flag markup')));
    return box;
  }

  function sourceHead(seg) {
    const head = make('div', 'kd-head'), heard = icon('heard', 'You have listened to this line', 'kd-heard');
    head.append(make('span', 'kd-who', nameOf(seg)), make('span', 'kd-time', fmtStamp(seg.source_start)), heard);
    return head;
  }

  function targetHead(seg) {
    const head = make('div', 'kd-head');
    head.append(speakerChip(seg), make('span', 'kd-time', `${fmtStamp(seg.start)} – ${fmtStamp(seg.end)}`), status(seg));
    return head;
  }

  function build(seg) {
    const row = make('div', 'kd-line');
    row.dataset.id = seg.id; row.dataset.c = seg.color; row.dataset.retain = seg.retain ? '1' : '0'; row.dataset.flagged = seg.flagged ? '1' : '0';
    row.classList.toggle('heard', core.heard.has(seg.id));
    if (marked.has(seg.id)) row.dataset.bookmark = '1';
    const src = make('div', 'kd-card kd-src'), tgt = make('div', 'kd-card kd-tgt');
    src.append(sourceHead(seg), make('div', 'kd-body', seg.source_text));
    const th = targetHead(seg);
    const body = make('div', 'kd-body');
    if (seg.retain) body.append(icon('music', 'The original sound plays here'), ' Original sound');
    else {
      const field = make('div', 'kd-field'), layer = make('div', 'kd-hl');      // the layer shows the word being spoken, behind the text
      layer.setAttribute('aria-hidden', 'true');
      field.append(layer, editor(seg)); body.append(field);
    }
    tgt.append(th, body);                        // the tools are added when the line is selected (see select)
    const mark = make('button', 'kd-flagbtn'); mark.type = 'button'; mark.append(icons.node('flag', 17));
    mark.title = seg.flagged ? 'Flagged: click to clear (Alt+G)' : 'Flag this line to come back to (Alt+G)';
    mark.setAttribute('aria-label', mark.title); mark.setAttribute('aria-pressed', String(!!seg.flagged));
    mark.addEventListener('click', () => actions.flag(seg.id, !core.byId(seg.id).flagged));
    row.append(src, tgt, mark);
    row.addEventListener('pointerdown', () => actions.select(seg.id), true);
    return row;
  }

  function editor(seg) {
    const ta = make('textarea'); ta.value = seg.text; ta.rows = 1; ta.setAttribute('aria-label', 'Dubbed line'); ta.spellcheck = true;
    const fit = () => fitBox(ta);
    ta.addEventListener('input', () => {
      fit(); ta.dataset.dirty = '1';
      clearTimeout(saveTimers.get(seg.id));
      saveTimers.set(seg.id, setTimeout(() => flush(seg.id), 1200));
      core.emit('status', { text: 'Editing', kind: 'busy' });
    });
    ta.addEventListener('blur', () => flush(seg.id));
    ta.addEventListener('focus', () => actions.select(seg.id));
    return ta;
  }

  function flush(id) {
    clearTimeout(saveTimers.get(id));
    const ta = rows.get(id)?.querySelector('textarea');
    if (!ta || ta.dataset.dirty !== '1') return Promise.resolve();
    ta.dataset.dirty = '0';
    const saving = actions.saveText(id, ta.value);
    inflight.set(id, saving);
    saving.finally(() => { if (inflight.get(id) === saving) inflight.delete(id); });
    return saving;
  }

  // The words in a line's box right now, once any save on its way has landed. Whatever was waiting to be saved is
  // dropped: the request that asked for this carries these words itself.
  async function settle(id) {
    clearTimeout(saveTimers.get(id));
    await inflight.get(id);
    const ta = rows.get(id)?.querySelector('textarea');
    if (!ta) return null;
    ta.dataset.dirty = '0';
    return ta.value;
  }

  function place(row, seg) {
    const after = [...store.segments].filter((s) => s.type !== 'gap');
    const i = after.findIndex((s) => s.id === seg.id), next = after[i + 1] && rows.get(after[i + 1].id);
    if (next) host.insertBefore(row, next); else host.append(row);
  }

  // A line changed on the server while the editor is in its box (the pause-and-save that happens as they type): the box
  // stays exactly as it is, with the cursor where it was, and only what is around it is refreshed.
  function refresh(row, seg) {
    row.dataset.c = seg.color; row.dataset.flagged = seg.flagged ? '1' : '0';
    row.querySelector('.kd-src .kd-head').replaceWith(sourceHead(seg));
    row.querySelector('.kd-tgt .kd-head').replaceWith(targetHead(seg));
    row.querySelector('.kd-tools')?.replaceWith(toolbar(seg));         // only the selected line has its tools
    const mark = row.querySelector('.kd-flagbtn');
    mark.setAttribute('aria-pressed', String(!!seg.flagged));
    mark.title = seg.flagged ? 'Flagged: click to clear (Alt+G)' : 'Flag this line to come back to (Alt+G)';
    row.classList.toggle('heard', core.heard.has(seg.id));
    const ta = row.querySelector('textarea');
    if (ta.dataset.dirty !== '1' && ta.value.trim() !== seg.text.trim()) {      // changed by something else (undo, replace)
      ta.value = seg.text; fitBox(ta);
    }
  }

  function update(seg) {
    const old = rows.get(seg.id), ta = old && old.querySelector('textarea');
    if (ta && document.activeElement === ta && !seg.retain) { refresh(old, seg); return; }
    const typing = ta && document.activeElement === ta && ta.dataset.dirty === '1';
    const row = build(seg);
    if (typing) { row.querySelector('textarea').value = ta.value; row.querySelector('textarea').dataset.dirty = '1'; }
    if (old) old.replaceWith(row); else place(row, seg);
    rows.set(seg.id, row);
    if (store.selected === seg.id) choose(seg.id);
    const box = row.querySelector('textarea');
    if (box) fitBox(box);
    if (typing) row.querySelector('textarea').focus();
  }

  function render() {
    host.textContent = ''; rows.clear(); selectedRow = null;
    const all = document.createDocumentFragment();
    store.segments.filter((s) => s.type !== 'gap').forEach((seg) => {
      const row = build(seg); rows.set(seg.id, row); all.append(row);
    });
    host.append(all);                                       // one insertion, one layout
    if (!SELF_SIZING) requestAnimationFrame(fitAll);
    if (store.selected) choose(store.selected);
  }

  // Without self-sizing boxes: read every height first, then set them all, so the page is laid out once, not per box.
  function fitAll() {
    const boxes = [...host.querySelectorAll('textarea')];
    boxes.forEach((ta) => { ta.style.height = 'auto'; });
    const heights = boxes.map((ta) => ta.scrollHeight);
    boxes.forEach((ta, i) => { ta.style.height = `${heights[i]}px`; });
  }

  // The selected line, with its tools: only one line at a time has them, so a long job is not thousands of buttons.
  function choose(id) {
    if (selectedRow && selectedRow !== rows.get(id)) {
      selectedRow.classList.remove('selected');
      selectedRow.querySelector('.kd-tools')?.remove();
    }
    const row = rows.get(id), seg = core.byId(id);
    selectedRow = row || null;
    if (!row || !seg) return;
    row.classList.add('selected');
    if (!row.querySelector('.kd-tools')) row.querySelector('.kd-tgt').append(toolbar(seg));
  }

  // a text box is as tall as its words; when the column changes width the words wrap differently, so measure them again
  let lastWidth = 0;
  new ResizeObserver(() => {
    if (host.clientWidth === lastWidth) return;
    lastWidth = host.clientWidth;
    if (!SELF_SIZING) fitAll();
  }).observe(host);

  // ---- following the voice: the line being spoken is brought into view and the word being spoken is lightly marked
  // The words of a line are given a share of its time by their length (a longer word takes longer, a full stop or comma
  // leaves a little pause, a <pause /> tag a real one), which is as close as a dub without word timings can come.
  const work = host.closest('.kd-work') || host;
  let lastManual = 0;
  ['wheel', 'touchmove', 'keydown'].forEach((name) => work.addEventListener(name, () => { lastManual = Date.now(); }, { passive: true }));
  const shown = { tgt: { id: null, idx: -2 }, src: { id: null, idx: -2 } };

  function wordsOf(text) {
    const out = [];
    for (const m of text.matchAll(/<[^>]*>|\{[^}]*\}|\S+/g)) {
      const tag = /^[<{]/.test(m[0]);
      const weight = tag ? (m[0].startsWith('<pause') ? (store.tags.pause || 500) / 70 : 0)
        : m[0].length + (/[.!?]$/.test(m[0]) ? 3 : /[,;:]$/.test(m[0]) ? 2 : 0);
      out.push({ from: m.index, to: m.index + m[0].length, weight, tag });
    }
    return out;
  }

  function wordAt(words, fraction) {            // the last real word whose turn has come, or -1
    const total = words.reduce((n, w) => n + w.weight, 0);
    if (!total) return -1;
    const at = Math.max(0, Math.min(0.999, fraction)) * total;
    let before = 0, found = -1;
    words.forEach((w, i) => { if (!w.tag && before <= at) found = i; before += w.weight; });
    return found;
  }

  function paint(el, text, words, idx) {         // what has been said lightly tinted, the word being said stronger
    el.textContent = '';
    if (idx < 0) { el.textContent = text; return; }
    const w = words[idx];
    const done = make('span', 'kd-done'); done.textContent = text.slice(0, w.from);
    const now = make('mark', 'kd-now'); now.textContent = text.slice(w.from, w.to);
    el.append(done, now, document.createTextNode(text.slice(w.to)));
  }

  function release(kind) {                       // the line is no longer being spoken: its words are plain again
    const state = shown[kind], row = rows.get(state.id);
    if (row) {
      if (kind === 'tgt') { const layer = row.querySelector('.kd-hl'); if (layer) layer.textContent = ''; }
      else { const seg = core.byId(state.id); const body = row.querySelector('.kd-src .kd-body'); if (seg && body) body.textContent = seg.source_text; }
      row.classList.remove(`speaking-${kind}`);
    }
    shown[kind] = { id: null, idx: -2 };
  }

  function bringIntoView(row) {                  // not while the editor is scrolling or typing: they were looking elsewhere
    if (Date.now() - lastManual < 3000) return;
    const box = work.getBoundingClientRect(), at = row.getBoundingClientRect();
    if (at.top < box.top + box.height * 0.12 || at.bottom > box.bottom - box.height * 0.3) row.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }

  function mark(kind, seg, fraction) {
    const state = shown[kind];
    if (!seg) { if (state.id) release(kind); return; }
    const row = rows.get(seg.id);
    if (!row) return;
    if (state.id !== seg.id) {
      if (state.id) release(kind);
      shown[kind] = { id: seg.id, idx: -2 };
      row.classList.add(`speaking-${kind}`);
      if (kind === 'tgt') bringIntoView(row);
    }
    const ta = kind === 'tgt' ? row.querySelector('textarea') : null;
    const text = kind === 'tgt' ? (ta ? ta.value : '') : seg.source_text;
    const target = kind === 'tgt' ? row.querySelector('.kd-hl') : row.querySelector('.kd-src .kd-body');
    if (!target) return;
    const words = wordsOf(text), idx = wordAt(words, fraction);
    if (idx === shown[kind].idx) return;
    shown[kind].idx = idx;
    paint(target, text, words, idx);
  }

  function follow(ms, playing) {
    if (!playing) { clearFollow(); return; }
    const spoken = store.segments.find((s) => s.type !== 'gap' && ms >= s.start && ms < s.end);
    const heard = store.segments.find((s) => s.type !== 'gap' && ms >= s.source_start && ms < s.source_end);
    if (spoken) {
      const end = Math.min(spoken.end, spoken.start + (spoken.spoken_ms || spoken.end - spoken.start));
      mark('tgt', spoken, (ms - spoken.start) / Math.max(1, end - spoken.start));
    } else mark('tgt', null);
    mark('src', heard, heard && (ms - heard.source_start) / Math.max(1, heard.source_end - heard.source_start));
  }

  function clearFollow() { release('tgt'); release('src'); }

  core.on('segments', ({ touched, gone }) => {
    gone.forEach((id) => { rows.get(id)?.remove(); rows.delete(id); });
    touched.forEach((id) => { const seg = core.byId(id); if (seg && seg.type !== 'gap') update(seg); });
  });

  return {
    render, flush, settle, follow, clearFollow,
    flushAll: () => Promise.all([...rows.keys()].map(flush)),
    select(id, scroll) {
      choose(id);
      if (scroll && rows.get(id)) rows.get(id).scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    },
    markHeard(id) { rows.get(id)?.classList.add('heard'); },
    // Change a line's words with one of Ereri's text tools; saved like typing.
    transform(id, fn) {
      const ta = rows.get(id)?.querySelector('textarea'); if (!ta) return;
      const next = fn(ta.value, ta.selectionStart);
      if (next === ta.value) return;
      ta.value = next; ta.dataset.dirty = '1'; ta.dispatchEvent(new Event('input')); ta.focus();
    },
    editSpeaker(id) { rows.get(id)?.querySelector('.kd-chip')?.click(); },
    toggleBookmark(id) {
      if (marked.has(id)) marked.delete(id); else marked.add(id);
      try { localStorage.setItem(markKey, JSON.stringify([...marked])); } catch (e) { /* private mode: it lasts this visit */ }
      const row = rows.get(id); if (row) { if (marked.has(id)) row.dataset.bookmark = '1'; else delete row.dataset.bookmark; }
      core.emit('toast', marked.has(id) ? 'Bookmarked. Only you see it.' : 'Bookmark removed.');
    },
    textarea: (id) => rows.get(id)?.querySelector('textarea'),
    focus(id) { rows.get(id)?.querySelector('textarea')?.focus(); },
    order: () => store.segments.filter((s) => s.type !== 'gap').map((s) => s.id),
  };
}
