// The lines under the timeline: the original on the left, the dub on the right (where the editing happens).
// Pictures do the talking: a rabbit for a rushed voice, a turtle for a dragging one, small icons for flags and tools.

export function createCards(core, host, actions) {
  const { store, fmtStamp, icons } = core;
  const rows = new Map();
  const saveTimers = new Map();

  const make = (tag, cls, text) => { const el = document.createElement(tag); if (cls) el.className = cls; if (text !== undefined) el.textContent = text; return el; };
  const icon = (name, title, cls = 'kd-ic') => { const el = make('span', cls); el.innerHTML = icons.svg(name, 16); el.title = title; el.setAttribute('aria-label', title); return el; };
  const tool = (name, title, fn) => { const b = make('button', 'kd-tool'); b.type = 'button'; b.title = title; b.setAttribute('aria-label', title); b.innerHTML = icons.svg(name, 16); b.addEventListener('click', fn); return b; };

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
    chip.type = 'button'; chip.title = 'Change the speaker of this line';
    chip.addEventListener('click', (e) => {
      e.stopPropagation();
      const select = make('select');
      store.speakers.forEach((s) => select.append(new Option(s.name || s.id, s.id, false, s.id === seg.speaker)));
      select.addEventListener('change', () => actions.speaker(seg.id, select.value));
      select.addEventListener('blur', () => select.replaceWith(chip));
      chip.replaceWith(select); select.focus();
    });
    return chip;
  }

  function status(seg) {
    const box = make('span', 'kd-status');
    if (seg.rate) {
      const kind = seg.rate > 1.1 ? 'fast' : seg.rate < 0.75 ? 'slow' : 'ok';
      const chip = make('span', `kd-rate ${kind}`);
      chip.innerHTML = icons.svg(kind === 'fast' ? 'rabbit' : kind === 'slow' ? 'turtle' : 'ok', 17);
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

  function build(seg) {
    const row = make('div', 'kd-line');
    row.dataset.id = seg.id; row.dataset.c = seg.color; row.dataset.retain = seg.retain ? '1' : '0'; row.dataset.flagged = seg.flagged ? '1' : '0';
    row.classList.toggle('heard', core.heard.has(seg.id));
    const src = make('div', 'kd-card kd-src'), tgt = make('div', 'kd-card kd-tgt');
    const sh = make('div', 'kd-head'), heard = icon('heard', 'You have listened to this line', 'kd-heard');
    sh.append(make('span', 'kd-who', nameOf(seg)), make('span', 'kd-time', fmtStamp(seg.source_start)), heard);
    src.append(sh, make('div', 'kd-body', seg.source_text));
    const th = make('div', 'kd-head');
    th.append(speakerChip(seg), make('span', 'kd-time', `${fmtStamp(seg.start)} – ${fmtStamp(seg.end)}`), status(seg));
    const body = make('div', 'kd-body');
    if (seg.retain) body.append(icon('music', 'The original sound plays here'), ' Original sound');
    else body.append(editor(seg));
    tgt.append(th, body, toolbar(seg));
    const mark = make('button', 'kd-flagbtn'); mark.type = 'button'; mark.innerHTML = icons.svg('flag', 17);
    mark.title = seg.flagged ? 'Flagged: click to clear (Alt+G)' : 'Flag this line to come back to (Alt+G)';
    mark.setAttribute('aria-label', mark.title); mark.setAttribute('aria-pressed', String(!!seg.flagged));
    mark.addEventListener('click', () => actions.flag(seg.id, !seg.flagged));
    row.append(src, tgt, mark);
    row.addEventListener('pointerdown', () => actions.select(seg.id), true);
    return row;
  }

  function editor(seg) {
    const ta = make('textarea'); ta.value = seg.text; ta.rows = 1; ta.setAttribute('aria-label', 'Dubbed line'); ta.spellcheck = true;
    const fit = () => { ta.style.height = 'auto'; ta.style.height = ta.scrollHeight + 'px'; };
    ta.addEventListener('input', () => {
      fit(); ta.dataset.dirty = '1';
      clearTimeout(saveTimers.get(seg.id));
      saveTimers.set(seg.id, setTimeout(() => flush(seg.id), 900));
      core.emit('status', { text: 'Editing', kind: 'busy' });
    });
    ta.addEventListener('blur', () => flush(seg.id));
    ta.addEventListener('focus', () => actions.select(seg.id));
    requestAnimationFrame(fit);
    return ta;
  }

  function flush(id) {
    clearTimeout(saveTimers.get(id));
    const ta = rows.get(id)?.querySelector('textarea');
    if (!ta || ta.dataset.dirty !== '1') return Promise.resolve();
    ta.dataset.dirty = '0';
    return actions.saveText(id, ta.value);
  }

  function place(row, seg) {
    const after = [...store.segments].filter((s) => s.type !== 'gap');
    const i = after.findIndex((s) => s.id === seg.id), next = after[i + 1] && rows.get(after[i + 1].id);
    if (next) host.insertBefore(row, next); else host.append(row);
  }

  function update(seg) {
    const old = rows.get(seg.id), ta = old && old.querySelector('textarea');
    const typing = ta && document.activeElement === ta && ta.dataset.dirty === '1';
    const row = build(seg);
    if (typing) { row.querySelector('textarea').value = ta.value; row.querySelector('textarea').dataset.dirty = '1'; }
    if (old) old.replaceWith(row); else place(row, seg);
    rows.set(seg.id, row);
    row.classList.toggle('selected', store.selected === seg.id);
    if (typing) row.querySelector('textarea').focus();
  }

  function render() {
    host.textContent = ''; rows.clear();
    store.segments.filter((s) => s.type !== 'gap').forEach((seg) => {
      const row = build(seg); rows.set(seg.id, row); host.append(row);
    });
  }

  // a text box is as tall as its words; when the column changes width the words wrap differently, so measure them again
  let lastWidth = 0;
  new ResizeObserver(() => {
    if (host.clientWidth === lastWidth) return;
    lastWidth = host.clientWidth;
    host.querySelectorAll('textarea').forEach((ta) => { ta.style.height = 'auto'; ta.style.height = `${ta.scrollHeight}px`; });
  }).observe(host);

  core.on('segments', ({ touched, gone }) => {
    gone.forEach((id) => { rows.get(id)?.remove(); rows.delete(id); });
    touched.forEach((id) => { const seg = core.byId(id); if (seg && seg.type !== 'gap') update(seg); });
  });

  return {
    render, flush,
    flushAll: () => Promise.all([...rows.keys()].map(flush)),
    select(id, scroll) {
      rows.forEach((row, key) => row.classList.toggle('selected', key === id));
      if (scroll && rows.get(id)) rows.get(id).scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    },
    markHeard(id) { rows.get(id)?.classList.add('heard'); },
    textarea: (id) => rows.get(id)?.querySelector('textarea'),
    focus(id) { rows.get(id)?.querySelector('textarea')?.focus(); },
    order: () => store.segments.filter((s) => s.type !== 'gap').map((s) => s.id),
  };
}
