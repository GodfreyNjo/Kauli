// The panels that open from the top bar: find and replace, speakers and voices, review level, customer notes, keyboard shortcuts.

export function createPopovers(core, host, actions, shortcuts) {
  const { store, icons } = core;
  let current = null;
  const make = (tag, cls, text) => { const el = document.createElement(tag); if (cls) el.className = cls; if (text !== undefined) el.textContent = text; return el; };
  const button = (label, fn, cls = 'kd-btn') => { const b = make('button', cls, label); b.type = 'button'; b.addEventListener('click', fn); return b; };
  const iconButton = (name, title, fn, cls = 'kd-tool') => {
    const b = button('', fn, cls); b.innerHTML = icons.svg(name, 16); b.title = title; b.setAttribute('aria-label', title); return b;
  };
  const heading = (title) => { const h = make('h2', '', title); h.append(iconButton('close', 'Close', close, 'kd-ib')); return h; };
  const field = (label, input) => { const l = make('label', '', label); l.append(input); return l; };

  function close() { host.hidden = true; host.textContent = ''; current = null; }

  // ---- find and replace
  function find() {
    const state = { matches: [], at: 0 };
    const q = make('input'); q.type = 'text'; q.setAttribute('aria-label', 'Find');
    const r = make('input'); r.type = 'text'; r.setAttribute('aria-label', 'Replace with');
    const cs = make('input'); cs.type = 'checkbox'; const ww = make('input'); ww.type = 'checkbox';
    const count = make('span', 'kd-small');
    const options = () => ({ query: q.value, case: cs.checked, whole: ww.checked });
    const total = () => state.matches.reduce((n, m) => n + m.count, 0);
    async function search() {
      state.matches = q.value ? (await core.request('find', options())).matches : []; state.at = 0;
      count.textContent = q.value ? `${total()} found` : ''; if (state.matches.length) show(0);
    }
    function show(step) {
      if (!state.matches.length) return;
      state.at = (state.at + step + state.matches.length) % state.matches.length;
      const id = state.matches[state.at].segment_id; actions.select(id, true);
      const ta = actions.textarea(id);
      if (ta) { const i = (cs.checked ? ta.value : ta.value.toLowerCase()).indexOf(cs.checked ? q.value : q.value.toLowerCase()); if (i >= 0) ta.setSelectionRange(i, i + q.value.length); }
      count.textContent = `${state.at + 1} of ${state.matches.length} lines`;
    }
    q.addEventListener('input', search); cs.addEventListener('change', search); ww.addEventListener('change', search);
    const row = make('div', 'kd-pop-actions');
    row.append(button('Previous', () => show(-1)), button('Next', () => show(1)),
      button('Replace', async () => { const m = state.matches[state.at]; if (m) { await actions.replace({ ...options(), new: r.value, only: m.segment_id }); search(); } }),
      button('Replace all', async () => { if (state.matches.length) { await actions.replace({ ...options(), new: r.value }); search(); } }));
    const caseLabel = make('label', 'kd-check'); caseLabel.append(cs, ' Case sensitive');
    const wholeLabel = make('label', 'kd-check'); wholeLabel.append(ww, ' Whole words only');
    host.append(heading('Find and replace'), field('Find', q), field('Replace with', r), caseLabel, wholeLabel, count, row);
    q.focus();
  }

  // ---- speakers and their voices
  // Hearing a voice costs nothing until it is applied: one player, and the sound comes straight from the server.
  const heard = new Audio();
  async function listen(speaker, choice, tuning, b) {
    if (!choice) return;
    const [kind, key] = choice.split(':');
    const query = new URLSearchParams({ speaker, kind, key, ...(tuning || {}) });
    const url = `/staff/kedapp/${store.orderId}/api/voice-preview?${query}`;      // our own address: the page's rules allow it
    b.disabled = true;
    try {
      heard.pause(); heard.src = url; await heard.play();
    } catch {
      const res = await fetch(url).catch(() => null);                              // ask again only to learn why
      const why = res && !res.ok ? (await res.json().catch(() => ({}))).error : null;
      core.emit('toast', why || 'That voice could not be played.');
    } finally { b.disabled = false; }
  }
  const previewButton = (label, speaker, choice, tuning) => {
    const b = button('', () => listen(speaker, choice(), tuning && tuning(), b), 'kd-btn kd-hear');
    b.append(icons.node('play', 13), ` ${label}`); return b;
  };

  // Kauli's recommendation: show who would get which voice and why, and change nothing until the editor says yes.
  async function recommend(box, ask) {
    ask.disabled = true; box.textContent = 'Listening to the speakers…';
    let reply = null;
    try { reply = await core.request('voice-recommendations', undefined, 'GET'); } catch { reply = null; }
    ask.disabled = false; box.textContent = '';
    if (!reply || !reply.items) { box.textContent = 'No recommendation could be made just now. Try again.'; return; }
    if (reply.note) box.append(make('p', 'kd-small', reply.note));
    reply.items.forEach((item) => {
      const line = make('div', 'kd-rec');
      const known = store.speakers.find((sp) => sp.id === item.speaker);
      const who = (known && known.name) || item.name || item.speaker;
      line.append(make('strong', '', `${who}: ${item.voice}${item.changes ? '' : ' (already in use)'}`),
        make('span', 'kd-small', item.reason), previewButton('Preview', item.speaker, () => `${item.kind}:${item.key}`));
      box.append(line);
    });
    const changes = reply.items.filter((item) => item.changes);
    if (!changes.length) { box.append(make('p', '', 'Every speaker already has the recommended voice.')); return; }
    const row = make('div', 'kd-pop-actions');
    box.append(make('p', 'kd-rec-ask', "Apply Kauli's voice recommendations?"), row);
    row.append(button('Yes, apply', async () => {
      if (await actions.voices(changes.map(({ speaker, kind, key }) => ({ speaker, kind, key })))) speakers.reopen();
    }, 'kd-btn primary'), button('No, keep mine', () => { box.textContent = ''; }));
  }

  // Refine an ElevenLabs voice: move a slider, listen, and keep it only when it sounds right.
  const SLIDERS = [['stability', 'Steadier', 0, 1, 0.5], ['similarity_boost', 'Closer to the voice', 0, 1, 0.75],
    ['style', 'More character', 0, 1, 0], ['speed', 'Speaking speed', 0.7, 1.2, 1]];
  function refine(sp, choice) {
    const box = make('details', 'kd-refine'); box.append(make('summary', '', 'Refine this voice'));
    const inputs = SLIDERS.map(([name, label, low, high, usual]) => {
      const input = make('input'); input.type = 'range'; input.min = low; input.max = high; input.step = 0.05;
      input.value = sp.tuning[name] ?? usual; input.dataset.name = name;
      const shown = make('span', 'kd-small', input.value);
      input.addEventListener('input', () => { shown.textContent = input.value; });
      const row = make('label', 'kd-slider'); row.append(make('span', '', label), input, shown); box.append(row);
      return input;
    });
    const values = () => Object.fromEntries(inputs.map((i) => [i.dataset.name, i.value]));
    const row = make('div', 'kd-pop-actions');
    row.append(previewButton('Preview', sp.id, choice, values),
      button('Save refinement', async () => { if (await actions.tune(sp.id, values())) speakers.reopen(); }, 'kd-btn primary'));
    box.append(row, make('p', 'kd-small', 'A refined preview uses a few ElevenLabs characters.'));
    return box;
  }

  function cloning(sp) {
    const box = make('div', 'kd-clone');
    if (sp.can_clone) {
      box.append(button(sp.cloned ? 'Clone again from the recording' : "Clone this speaker's own voice",
        async () => { if (await actions.clone(sp.id)) speakers.reopen(); }),
        make('p', 'kd-small', 'The customer allowed it. Flag this speaker\'s clearest lines first and they are used to train the clone.'));
    } else if (sp.ask_consent) {
      box.append(button('Ask the customer to allow cloning', async (e) => {
        e.target.disabled = true;
        try { await core.request('ask-clone-consent', {}); e.target.textContent = 'Asked on their order page'; }
        catch (err) { e.target.disabled = false; core.emit('toast', err.message); }
      }), make('p', 'kd-small', 'Cloning a real person\'s voice needs the customer\'s consent. Only they can give it.'));
    }
    return box;
  }

  const clock = (ms) => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, '0')}`;
  const nameOf = (sp) => sp.name || sp.id;

  // Who is who, by ear: a few seconds of a speaker's own voice from the original.
  function hearThem(sp) {
    const b = button('', async () => {
      b.disabled = true;
      try { heard.pause(); heard.src = `/staff/kedapp/${store.orderId}/api/speaker-sample?speaker=${encodeURIComponent(sp.id)}`; await heard.play(); }
      catch { core.emit('toast', 'Their voice could not be played.'); }
      finally { b.disabled = false; }
    }, 'kd-btn kd-hear');
    b.append(icons.node('play', 13), ' Hear them'); b.title = `Hear ${nameOf(sp)} in the original`;
    return b;
  }

  // One person under two labels (a long recording's speaker detection can lose track): put every line of this
  // speaker with the other one. Undo takes it back.
  function sameAs(sp) {
    const box = make('div', 'kd-merge');
    if (sp.check) box.append(make('p', 'kd-note soft', `First heard at ${clock(sp.first_ms)}, ${sp.lines} line${sp.lines === 1 ? '' : 's'}. Listen: is this someone heard earlier?`));
    const pick = make('select'); pick.setAttribute('aria-label', `${nameOf(sp)} is the same person as`);
    pick.append(new Option('Same person as…', ''));
    store.speakers.filter((o) => o.id !== sp.id).forEach((o) => pick.append(new Option(nameOf(o), o.id)));
    const go = button('Merge', async () => {
      const into = store.speakers.find((o) => o.id === pick.value);
      if (!into) return;
      if (await actions.mergeSpeaker(sp.id, into.id)) { core.emit('toast', `${nameOf(sp)}'s lines are now ${nameOf(into)}'s. Undo takes it back.`); speakers.reopen(); }
    });
    go.disabled = true; pick.addEventListener('change', () => { go.disabled = !pick.value; });
    const row = make('div', 'kd-pop-actions'); row.append(pick, go); box.append(row);
    return box;
  }

  function subtitled(sp) {
    const box = make('label', 'kd-check'), on = make('input'); on.type = 'checkbox'; on.checked = sp.subtitled !== false;
    on.addEventListener('change', async () => { if (!(await actions.subtitles(sp.id, on.checked))) on.checked = !on.checked; });
    box.append(on, ' In the subtitles');
    return box;
  }

  function speakerRow(sp) {
    const row = make('div', 'kd-speaker'), dot = make('span', 'kd-dot'); dot.style.background = `var(--kd-c${sp.color}-line)`;
    const body = make('div', 'kd-speaker-body');
    const who = make('div', 'kd-speaker-who'); who.append(make('strong', '', nameOf(sp)), make('span', 'kd-small', `${sp.lines} lines, from ${clock(sp.first_ms)}`), hearThem(sp));
    body.append(who, make('span', 'kd-small', sp.voice));
    const pick = make('select'); pick.setAttribute('aria-label', `Voice for ${sp.id}`);
    pick.append(new Option('Choose a voice…', ''));
    sp.options.forEach((o) => pick.append(new Option(o.label, `${o.kind}:${o.key}`)));
    if (sp.current && !sp.options.some((o) => `${o.kind}:${o.key}` === sp.current)) pick.append(new Option(sp.voice, sp.current));
    pick.value = sp.current || '';
    const apply = button('Apply', async () => {
      const [kind, key] = pick.value.split(':');
      if (await actions.voice(sp.id, kind, key)) speakers.reopen();
    }, 'kd-btn primary');
    apply.disabled = true;
    pick.addEventListener('change', () => { apply.disabled = !pick.value || pick.value === sp.current; });
    body.append(pick, previewButton('Preview', sp.id, () => pick.value), apply);
    if (sp.stale) {
      const warn = make('span', 'kd-stale'); warn.innerHTML = icons.svg('stale', 15); warn.append(`${sp.stale}`); warn.title = `${sp.stale} lines need resynthesis`;
      body.append(warn, iconButton('resynth', `Resynthesize ${sp.stale} lines`, async () => { await actions.resynthStale(sp.id); speakers.reopen(); }));
    }
    if (sp.current.startsWith('elevenlabs:')) body.append(refine(sp, () => pick.value || sp.current));
    body.append(cloning(sp));
    if (store.speakers.length > 1) body.append(sameAs(sp));
    body.append(subtitled(sp));
    if (sp.check) row.classList.add('kd-check-me');
    row.append(dot, body);
    return row;
  }

  function speakers() {
    host.append(heading('Speakers'));
    const box = make('div', 'kd-recs');
    const ask = button("Kauli's voice recommendations", () => recommend(box, ask));
    host.append(ask, box);
    const stale = store.speakers.reduce((n, sp) => n + (sp.stale || 0), 0);
    if (stale) {
      host.append(button(`Voice the ${stale} lines that changed`, async () => { await actions.resynthStale(); speakers.reopen(); }));
    }
    store.speakers.forEach((sp) => host.append(speakerRow(sp)));
  }

  // ---- review level
  function review() {
    host.append(heading('Review level'));
    const pick = make('select'); pick.setAttribute('aria-label', 'Review level');
    [['light', 'Light review'], ['standard', 'Standard review'], ['premium', 'Premium review / adaptation']]
      .forEach(([v, l]) => pick.append(new Option(l, v, false, v === store.level.key)));
    pick.addEventListener('change', async () => { await actions.level(pick.value); review.reopen(); });
    host.append(pick, make('h3', '', 'What to check'));
    const list = make('ul', 'kd-checks'); store.level.checklist.forEach((c) => list.append(make('li', '', c))); host.append(list);
    if (store.level.abilities) {
      host.append(make('h3', '', 'Light · Standard · Premium'));
      store.level.abilities.forEach((a) => {
        const row = make('div', 'kd-keys-row'); row.append(make('span', '', a.label));
        const mark = (v) => (v === true ? '✓' : v ? '~' : '–');
        row.append(make('span', '', ['light', 'standard', 'premium'].map((k) => mark(a.levels[k])).join('   ')));
        host.append(row);
      });
    }
  }

  // ---- customer notes, brief and glossary
  function profile() {
    host.append(heading('Customer notes'));
    const p = store.profile;
    host.append(make('p', '', p.notes || 'No notes.'));
    if (p.brief && p.brief.length) {
      host.append(make('h3', '', 'Brief'));
      p.brief.forEach(([k, v]) => { const row = make('div', 'kd-keys-row'); row.append(make('span', '', k), make('strong', '', v)); host.append(row); });
    }
    if (p.style_guide) { const a = make('a', '', 'Style guide'); a.href = p.style_guide; a.target = '_blank'; a.rel = 'noopener'; host.append(a); }
    host.append(make('h3', '', 'Glossary'));
    if (!p.glossary.length) host.append(make('p', 'kd-small', 'No glossary terms.'));
    p.glossary.forEach((g) => { const row = make('div', 'kd-keys-row'); row.append(make('strong', '', g.term), make('span', 'kd-small', g.variants)); host.append(row); });
  }

  // ---- macros: ten snippets for Ctrl+1 ... Ctrl+0, the same ones Ereri keeps for this job in this browser
  function macros() {
    host.append(heading('Macros'));
    const list = core.macros(), inputs = [];
    for (let i = 0; i < 10; i += 1) {
      const m = list[i], input = make('input'); input.type = 'text'; input.maxLength = 120;
      input.value = (m && (typeof m === 'string' ? m : m.text)) || ''; input.placeholder = i ? '' : 'e.g. [MUSIC PLAYING]';
      const row = field(`Ctrl+${(i + 1) % 10}`, input); row.className = 'kd-macro'; host.append(row); inputs.push(input);
    }
    const save = () => core.saveMacros(inputs.map((input, i) => ({ text: input.value, para: !!(list[i] && list[i].para) })));
    inputs.forEach((input) => input.addEventListener('input', save));
    host.append(make('p', 'kd-small', 'Saved as you type. Shared with Ereri for this job, in this browser.'));
  }

  // ---- keyboard shortcuts
  function keys(scope = 'segment') {
    host.append(heading('Keyboard shortcuts'));
    const tabs = make('div', 'kd-tabs-mini');
    ['global', 'segment'].forEach((s) => { const b = button(s === 'global' ? 'Global' : 'Line', () => { host.textContent = ''; keys(s); }, ''); b.className = s === scope ? 'active' : ''; tabs.append(b); });
    host.append(tabs);
    shortcuts.SHORTCUTS.filter((s) => s.scope === scope && !s.hidden).forEach((s) => {
      const row = make('div', 'kd-keys-row'); row.append(make('span', '', s.label));
      const keysEl = make('span');
      (s.shown ? [s.shown] : shortcuts.display(s.combo)).forEach((k) => { keysEl.append(make('kbd', '', k), ' '); });
      row.append(keysEl); host.append(row);
    });
    host.append(make('p', 'kd-small', 'Keys are matched by position, so they work on any keyboard layout.'));
  }

  const views = { find, speakers, review, profile, keys, macros };
  Object.keys(views).forEach((name) => { views[name].reopen = () => { if (current === name) open(name, true); }; });

  function open(name, force) {
    if (current === name && !force) { close(); return; }
    host.textContent = ''; host.hidden = false; current = name; views[name]();
  }

  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && current) close(); });
  return { open, close, isOpen: () => current };
}
