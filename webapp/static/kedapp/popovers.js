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
        make('span', 'kd-small', item.reason));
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

  function speakers() {
    host.append(heading('Speakers'));
    const box = make('div', 'kd-recs');
    const ask = button("Kauli's voice recommendations", () => recommend(box, ask));
    host.append(ask, box);
    const stale = store.speakers.reduce((n, sp) => n + (sp.stale || 0), 0);
    if (stale) {
      host.append(button(`Voice the ${stale} lines that changed`, async () => { await actions.resynthStale(); speakers.reopen(); }));
    }
    store.speakers.forEach((sp) => {
      const row = make('div', 'kd-speaker'), dot = make('span', 'kd-dot'); dot.style.background = `var(--kd-c${sp.color}-line)`;
      const body = make('div', 'kd-speaker-body'); body.append(make('strong', '', sp.name || sp.id), make('span', 'kd-small', sp.voice));
      const pick = make('select'); pick.setAttribute('aria-label', `Voice for ${sp.id}`);
      pick.append(new Option('Change voice…', ''));
      sp.options.forEach((o) => pick.append(new Option(o.label, `${o.kind}:${o.key}`)));
      pick.addEventListener('change', async () => { if (pick.value) { const [kind, key] = pick.value.split(':'); await actions.voice(sp.id, kind, key); speakers.reopen(); } });
      body.append(pick);
      if (sp.can_clone) {
        body.append(iconButton('clone', sp.cloned ? 'Clone this voice again from the recording' : 'Clone this voice from the recording (the customer agreed)',
          async () => { await actions.clone(sp.id); speakers.reopen(); }));
      }
      if (sp.stale) {
        const warn = make('span', 'kd-stale'); warn.innerHTML = icons.svg('stale', 15); warn.append(`${sp.stale}`); warn.title = `${sp.stale} lines need resynthesis`;
        body.append(warn, iconButton('resynth', `Resynthesize ${sp.stale} lines`, async () => { await actions.resynthStale(sp.id); speakers.reopen(); }));
      }
      row.append(dot, body); host.append(row);
    });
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

  // ---- customer notes and glossary
  function profile() {
    host.append(heading('Customer notes'));
    const p = store.profile;
    host.append(make('p', '', p.notes || 'No notes.'), make('h3', '', 'Glossary'));
    if (!p.glossary.length) host.append(make('p', 'kd-small', 'No glossary terms.'));
    p.glossary.forEach((g) => { const row = make('div', 'kd-keys-row'); row.append(make('strong', '', g.term), make('span', 'kd-small', g.variants)); host.append(row); });
  }

  // ---- keyboard shortcuts
  function keys(scope = 'segment') {
    host.append(heading('Keyboard shortcuts'));
    const tabs = make('div', 'kd-tabs-mini');
    ['global', 'segment'].forEach((s) => { const b = button(s === 'global' ? 'Global' : 'Line', () => { host.textContent = ''; keys(s); }, ''); b.className = s === scope ? 'active' : ''; tabs.append(b); });
    host.append(tabs);
    shortcuts.SHORTCUTS.filter((s) => s.scope === scope).forEach((s) => {
      const row = make('div', 'kd-keys-row'); row.append(make('span', '', s.label));
      const keysEl = make('span'); shortcuts.display(s.combo).forEach((k) => { keysEl.append(make('kbd', '', k), ' '); }); row.append(keysEl); host.append(row);
    });
    host.append(make('p', 'kd-small', 'Keys are matched by position, so they work on any keyboard layout.'));
  }

  const views = { find, speakers, review, profile, keys };
  Object.keys(views).forEach((name) => { views[name].reopen = () => { if (current === name) open(name, true); }; });

  function open(name, force) {
    if (current === name && !force) { close(); return; }
    host.textContent = ''; host.hidden = false; current = name; views[name]();
  }

  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && current) close(); });
  return { open, close, isOpen: () => current };
}
