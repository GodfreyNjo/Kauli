// KeDApp: boots the editor and wires its parts together. The parts never import each other; they only receive what they need here.

const V = new URL(import.meta.url).search;
const load = (name) => import(`./${name}.js${V}`);

(async function boot() {
  const root = document.getElementById('kd-app');
  const [coreMod, iconsMod, timelineMod, playerMod, cardsMod, popMod, keysMod] =
    await Promise.all(['core', 'icons', 'timeline', 'player', 'cards', 'popovers', 'shortcuts'].map(load));
  const core = coreMod.createCore(root.dataset.order);
  Object.assign(core, { fmtStamp: coreMod.fmtStamp, icons: iconsMod });
  const { store } = core;
  const $ = (id) => document.getElementById(id);
  iconsMod.apply(root);

  // lines the editor has listened to, remembered in this browser so a break does not lose the count
  const heardKey = `kedapp-heard-${store.orderId}`;
  try { core.heard = new Set(JSON.parse(localStorage.getItem(heardKey) || '[]')); } catch (e) { core.heard = new Set(); }
  const saveHeard = () => { try { localStorage.setItem(heardKey, JSON.stringify([...core.heard])); } catch (e) { /* private mode: the ticks just reset */ } };

  let toastTimer = 0;
  const toast = (text) => { const t = $('kd-toast'); t.textContent = text; t.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 4200); };
  core.on('toast', toast);
  core.on('status', ({ text, kind }) => { const s = $('kd-save'); s.textContent = text; s.className = 'kd-save ' + (kind || ''); });

  // ---- the job
  let state;
  try { state = await core.request('state', undefined, 'GET'); } catch (err) { toast(err.message); $('kd-save').textContent = 'Could not load'; return; }
  core.load(state);
  $('kd-src-label').textContent = state.order.source_lang.toUpperCase();
  $('kd-tgt-label').textContent = state.order.target_lang.toUpperCase();
  $('kd-time-total').textContent = coreMod.fmtClock(state.order.duration_ms);
  core.emit('status', { text: 'Saved', kind: '' });
  if (!store.media.has_video) $('kd-work').classList.add('novideo');

  // ---- parts
  const setPlayIcon = (playing) => { $('kd-play').innerHTML = iconsMod.svg(playing ? 'pause' : 'play', 20); if (!playing) cards.clearFollow(); };
  const hearNow = (ms) => {
    const seg = store.segments.find((s) => s.type !== 'gap' && ms >= s.start && ms <= s.end);
    if (seg && !core.heard.has(seg.id)) { core.heard.add(seg.id); cards.markHeard(seg.id); saveHeard(); }
  };
  const player = playerMod.createPlayer(core, $('kd-video'), $('kd-voices'), $('kd-bed'), $('kd-vocals'), {
    onTime: (ms) => {
      $('kd-time-now').textContent = coreMod.fmtClock(ms);
      $('kd-progress-bar').style.width = (ms / Math.max(1, store.order.duration_ms) * 100) + '%';
      timeline.draw(); timeline.ensureVisible(ms, true);
      if (player.isPlaying()) hearNow(ms);
      cards.follow(ms, player.isPlaying());
    },
    onState: setPlayIcon,
    onDuration: (ms) => { if (!store.order.duration_ms) store.order.duration_ms = ms; },
  });
  const act = (path, body, opts) => core.act(path, body, opts);
  const sel = () => store.selected && core.byId(store.selected);
  const withSel = (fn) => () => { const s = sel(); if (s) return fn(s); toast('Click a line first.'); };

  const actions = {
    select(id, scroll) { store.selected = id; cards.select(id, scroll); timeline.draw(); },
    textarea: (id) => cards.textarea(id),
    saveText: (id, text) => act(`segment/${id}/text`, { text }),
    async resynth(id) {                                  // the words in the box right now are the ones spoken
      const text = await cards.settle(id);
      return act(`segment/${id}/resynth`, text === null ? undefined : { text }, { audio: true });
    },
    async merge(id, direction) { await cards.flushAll(); return act(`segment/${id}/merge`, { direction }); },
    async split(id) {
      const ta = cards.textarea(id); if (!ta) return toast('Put the cursor where the line should split.');
      await cards.flushAll(); return act(`segment/${id}/split`, { position: ta.selectionStart });
    },
    flag: (id, on) => act(`segment/${id}/flag`, { on }),
    retain: (id) => act(`segment/${id}/retain`),
    restore: (id) => act(`segment/${id}/restore`),
    remove: (id) => act(`segment/${id}/delete`),
    speaker: (id, speaker_id) => act(`segment/${id}/speaker`, { speaker_id }),
    renameSpeaker: (speaker, name) => act(`speaker/${speaker}/name`, { name }),
    insert(id, tag) {
      const ta = cards.textarea(id); if (!ta) return;
      const at = ta.selectionStart, text = ta.value;
      ta.value = `${text.slice(0, at).trimEnd()} ${tag} ${text.slice(at).trimStart()}`.replace(/\s+/g, ' ').trim();
      ta.dataset.dirty = '1'; ta.dispatchEvent(new Event('input')); ta.focus();
    },
    replace: (body) => act('replace', body),
    voice: (speaker, kind, key) => act(`speaker/${speaker}/voice`, { kind, key }),
    voices: (items) => act('voice-recommendations', { items }),
    tune: (speaker, values) => act(`speaker/${speaker}/tune`, values),
    clone: (speaker) => act(`speaker/${speaker}/clone`, undefined, { audio: true }),
    async resynthStale(speaker) {                       // a batch at a time, until none are left
      let reply, before = Infinity;                     // stops when a batch gets nowhere (a line the voice keeps refusing)
      do { if (reply) before = reply.remaining; reply = await act('resynth-stale', { speaker_id: speaker }, { audio: true }); }
      while (reply && reply.remaining > 0 && reply.remaining < before);
      return reply;
    },
    level: async (level) => { await core.request('level', { level }); state = await core.request('state', undefined, 'GET'); core.load(state); },
    mergeSpeaker: (speaker, into) => act(`speaker/${speaker}/merge`, { into }),
    subtitles: (speaker, on) => act(`speaker/${speaker}/subtitles`, { on }),
    seek: (ms) => player.seek(ms),
  };
  const cards = cardsMod.createCards(core, $('kd-lines'), actions);
  const timeline = timelineMod.createTimeline(core, $('kd-canvas'), {
    onSeek: (ms) => player.seek(ms),
    onSelect: (id) => { actions.select(id, true); },
    onWindow: (id, start, end) => act(`segment/${id}/window`, { start_ms: start, end_ms: end }),
    onRetain: (start, end) => act('retained', { start_ms: start, end_ms: end }),
    onVolume: (id, db) => act(`segment/${id}/volume`, { db }, { audio: true }),
    onBackground: (start, end, db) => act('background', { start_ms: start, end_ms: end, db }, { audio: true }),
    onPick: (start, end) => pickBackground(start, end),
    onZoom: (v) => { $('kd-zoom').value = v; },
  });
  const pop = popMod.createPopovers(core, $('kd-pop'), actions, keysMod);

  // ---- playback speed, as in Ereri: the menu in the bar, or [ and ]
  const rateBox = $('kd-rate');
  const setRate = (r) => { rateBox.value = String(player.setRate(r)); };
  rateBox.addEventListener('change', () => setRate(Number(rateBox.value)));

  // ---- Ereri's text tools, on the line being edited. Tags (<pause />, {e:soft}, [MUSIC]) are never changed.
  const outsideTags = (text, fn) => text.split(/(<[^>]*>|\{[^}]*\}|\[[^\]]*\])/).map((part, i) => (i % 2 ? part : fn(part))).join('');
  const flipCase = (c) => (c === c.toUpperCase() ? c.toLowerCase() : c.toUpperCase());
  const TOOLS = {
    caseFirst: (v) => { let done = false; return outsideTags(v, (t) => (done ? t : t.replace(/\p{L}/u, (c) => { done = true; return flipCase(c); }))); },
    caseAll: (v) => { const words = v.replace(/<[^>]*>|\{[^}]*\}|\[[^\]]*\]/g, ''); return outsideTags(v, (t) => (words === words.toUpperCase() ? t.toLowerCase() : t.toUpperCase())); },
    capitals: (v) => outsideTags(v, (t) => t.toUpperCase()),
    quote: (v) => (v.startsWith('"') ? v.slice(1) : `"${v}`),
    cutOff: (v) => (/--\s*$/.test(v) ? v.replace(/\s*--\s*$/, '') : `${v.trimEnd()}--`),
    inaudible: (v, at) => (v.includes('[inaudible]') ? v.replace(/\s*\[inaudible\]\s*/, ' ').trim() : `${v.slice(0, at).trimEnd()} [inaudible] ${v.slice(at).trimStart()}`.trim()),
    crosstalk: (v) => (/^>>\s*/.test(v) ? v.replace(/^>>\s*/, '') : `>> ${v}`),
  };
  const textTool = (name) => withSel((s) => cards.transform(s.id, TOOLS[name]));

  // ---- macros 1 to 10 (Ctrl+1 ... Ctrl+0): the same ones Ereri keeps for this job, in this browser
  const macroKey = `kauli_macros_${store.orderId}`;
  core.macros = () => { try { const m = JSON.parse(localStorage.getItem(macroKey) || '[]'); return Array.isArray(m) ? m : []; } catch (e) { return []; } };
  core.saveMacros = (list) => { try { localStorage.setItem(macroKey, JSON.stringify(list)); } catch (e) { /* private mode */ } };
  function macro(e) {
    const n = e.code === 'Digit0' ? 9 : Number(e.code.slice(5)) - 1, m = core.macros()[n];
    const text = m && (typeof m === 'string' ? m : m.text);
    if (!text) { toast(`Macro ${n + 1} is empty. Set it under Macros.`); return; }
    const s = sel(); if (s) actions.insert(s.id, text);
  }

  // ---- jump between lines that need a look (flagged by a person, or by Kauli)
  const flagJump = (delta) => {
    const lines = store.segments.filter((s) => s.type !== 'gap');
    const at = Math.max(-1, lines.findIndex((s) => s.id === store.selected));
    for (let k = 1; k <= lines.length; k += 1) {
      const s = lines[(at + delta * k + lines.length * 2) % lines.length];
      if (s.flagged || s.flags.length) { actions.select(s.id, true); cards.focus(s.id); return; }
    }
    toast('No flagged lines.');
  };

  // ---- history, playback, panels
  const history = async (kind) => { await cards.flushAll(); const r = await act(kind, undefined, { audio: true }); if (r) toast(`${kind === 'undo' ? 'Undid' : 'Redid'}: ${r.label}`); };
  const refreshHistory = () => {
    $('kd-undo').disabled = !store.history.can_undo; $('kd-redo').disabled = !store.history.can_redo;
    $('kd-undo').title = store.history.can_undo ? `Undo: ${store.history.undo_label} (Ctrl+Z)` : 'Nothing to undo';
    $('kd-redo').title = store.history.can_redo ? `Redo: ${store.history.redo_label} (Ctrl+Shift+Z)` : 'Nothing to redo';
  };
  core.on('history', refreshHistory);
  core.on('segments', () => timeline.draw());
  core.on('audio-changed', async (mix) => {
    store.media.has_stems = true; player.reload();
    if (!Array.isArray(mix)) return loadPeaks(['voices', 'bed']);
    for (const track of ['voices', 'bed']) {                       // only the stretches the edit remade
      for (const [a, b] of mix) {
        let part = null;
        try { part = await core.request(`peaks?track=${track}&bps=20&from_ms=${a}&to_ms=${b}`, undefined, 'GET'); } catch (e) { part = null; }
        if (!part || !timeline.patchPeaks(track, part)) { await loadPeaks([track]); break; }
      }
    }
  });

  async function loadPeaks(tracks) {
    await Promise.all(tracks.map(async (t) => { try { timeline.setPeaks(t, await core.request(`peaks?track=${t}&bps=20`, undefined, 'GET')); } catch (e) { /* no waveform just means a plain block */ } }));
  }

  $('kd-play').addEventListener('click', () => player.toggle());
  const back5 = () => player.playFrom(Math.max(0, player.timeMs() - 5000));   // hear the last few seconds again
  $('kd-back5').addEventListener('click', back5);
  $('kd-progress').addEventListener('click', (e) => { const r = e.currentTarget.getBoundingClientRect(); player.seek((e.clientX - r.left) / r.width * store.order.duration_ms); });
  $('kd-undo').addEventListener('click', () => history('undo'));
  $('kd-redo').addEventListener('click', () => history('redo'));
  $('kd-zoom').addEventListener('input', (e) => timeline.setZoom(Number(e.target.value)));
  $('kd-volume').addEventListener('click', () => toggleVolume());
  document.querySelectorAll('[data-pop]').forEach((b) => b.addEventListener('click', () => pop.open(b.dataset.pop)));
  const showMute = (b, on) => { b.setAttribute('aria-pressed', String(on)); b.innerHTML = iconsMod.svg(on ? 'mute' : 'volume', 16); };
  document.querySelectorAll('[data-mute]').forEach((b) => b.addEventListener('click', () => {
    const on = b.getAttribute('aria-pressed') !== 'true';
    showMute(b, on); player.mute(b.dataset.mute, on);
    if (!on && !player.isPlaying()) player.play();                 // unmuting a track is asking to hear it
  }));
  showMute(document.querySelector('[data-mute="source"]'), true);   // the original is silent until it is unmuted
  function toggleVolume() {
    store.volumeMode = !store.volumeMode; $('kd-volume').setAttribute('aria-pressed', String(store.volumeMode));
    toast(store.volumeMode ? 'Volume mode: drag a dub up or down, or drag across the background' : 'Volume mode off'); timeline.draw();
  }
  // A stretch dragged across the background: offer to take out the speech that can still be heard there.
  const pickBar = document.createElement('div');
  pickBar.className = 'kd-pick'; pickBar.hidden = true; pickBar.setAttribute('role', 'dialog');
  $('kd-timeline').append(pickBar);
  function unpick() { store.bgPick = null; pickBar.hidden = true; pickBar.textContent = ''; timeline.draw(); }
  function pickBackground(a, b) {
    if (b - a < 200) return unpick();
    store.bgPick = { a, b }; pickBar.textContent = ''; pickBar.hidden = false; timeline.draw();
    const label = document.createElement('span');
    label.textContent = `Speech still in the background here (${((b - a) / 1000).toFixed(1)}s)?`;
    const button = (text, fn, cls = 'kd-btn') => { const el = document.createElement('button'); el.type = 'button'; el.className = cls; el.textContent = text; el.addEventListener('click', fn); return el; };
    pickBar.append(label, button('Remove the speech', async (event) => {
      event.target.disabled = true; event.target.textContent = 'Removing… up to a minute';
      await act('background/clean', { start_ms: a, end_ms: b }, { audio: true });
      unpick();
    }, 'kd-btn primary'), button('Cancel', unpick));
  }

  // Alt+T marks where a background level starts and ends: press once at the start, move the playhead, press again at the end
  function markBackground() {
    if (store.bgMark == null) { store.bgMark = store.playheadMs; toast('Start marked. Move on and press Alt+T again.'); timeline.draw(); return; }
    const a = Math.round(Math.min(store.bgMark, store.playheadMs)), b = Math.round(Math.max(store.bgMark, store.playheadMs));
    store.bgMark = null; timeline.draw();
    if (b - a < 200) return toast('Too short. Mark again further on.');
    if (!store.volumeMode) toggleVolume();
    act('background', { start_ms: a, end_ms: b, db: -6 }, { audio: true });
  }

  // ---- the video sits beside the lines; drag its bar to float it anywhere, drag its corner to resize
  (() => {
    const box = $('kd-video-box'), bar = $('kd-video-handle');
    bar.addEventListener('pointerdown', (e) => {
      const r = box.getBoundingClientRect(), dx = e.clientX - r.left, dy = e.clientY - r.top;
      box.classList.add('free'); box.style.width = r.width + 'px'; box.style.left = r.left + 'px'; box.style.top = r.top + 'px';
      bar.setPointerCapture(e.pointerId);
      const go = (ev) => { box.style.left = Math.max(0, ev.clientX - dx) + 'px'; box.style.top = Math.max(0, ev.clientY - dy) + 'px'; };
      const stop = () => { bar.removeEventListener('pointermove', go); bar.removeEventListener('pointerup', stop); };
      bar.addEventListener('pointermove', go); bar.addEventListener('pointerup', stop);
    });
  })();

  // ---- the original's voices and its background are told apart by the server; the page says so, and takes them when ready
  const sepNote = $('kd-sep-note');
  const showSeparation = () => {
    const s = store.media.separation;
    sepNote.hidden = !['working', 'failed'].includes(s);
    sepNote.textContent = s === 'working' ? 'Separating the voices from the music\u2026' : (store.media.separation_note || '');
  };
  async function watchSeparation() {
    showSeparation();
    while (store.media.separation === 'working') {
      await new Promise((resolve) => setTimeout(resolve, 8000));
      try { const r = await core.request('separation', undefined, 'GET'); store.media.separation = r.state; store.media.separation_note = r.note; } catch (e) { return; }
    }
    showSeparation();
    if (store.media.separation === 'ready') {
      player.separated(); await loadPeaks(['source', 'bed', 'voices']);
      toast('The voices and the music are separate now. Each plays on its own.');
    }
  }

  // ---- a YouTube video plays from our own copy once the system has made it; this switches to YouTube's player and back
  const sourceBtn = $('kd-source');
  const syncSource = () => {
    sourceBtn.hidden = !(store.media.youtube && store.media.copy === 'ready');
    $('kd-copy-note').hidden = store.media.copy !== 'saving';
    $('kd-source-label').textContent = player.current() === 'youtube' ? 'Play our copy' : 'Play from YouTube';
  };
  sourceBtn.addEventListener('click', async () => {
    sourceBtn.disabled = true;
    const want = player.current() === 'youtube' ? 'copy' : 'youtube', now = await player.source(want);
    if (now !== want) toast('YouTube would not play this video here.');
    sourceBtn.disabled = false; syncSource();
  });

  // ---- return, finish and message (the same order routes Ereri uses)
  document.querySelectorAll('[data-dialog]').forEach((b) => b.addEventListener('click', async () => {
    if (b.dataset.dialog === 'kd-dlg-finish') await finishDialog();
    $(b.dataset.dialog).showModal();
  }));
  document.querySelectorAll('.kd-dialog [data-close]').forEach((b) => b.addEventListener('click', () => b.closest('dialog').close()));
  async function finishDialog() {
    await cards.flushAll();
    const lines = store.segments.filter((s) => s.type !== 'gap');
    const need = lines.filter((s) => !s.retain && s.flags.some((f) => f.code === 'stale' || f.code === 'missing_audio')).length;
    const unheard = lines.filter((s) => !s.retain && !core.heard.has(s.id)).length;
    const warn = $('kd-finish-warn'), soft = $('kd-finish-heard'), row = $('kd-finish-force-row'), force = $('kd-finish-force');
    warn.hidden = row.hidden = !need; force.checked = false;
    warn.textContent = need ? `${need} line${need === 1 ? ' needs' : 's need'} resynthesis.` : '';
    const flagged = lines.filter((s) => s.flagged).length;
    const notes = [unheard && `${unheard} line${unheard === 1 ? '' : 's'} not played yet in this browser.`,
      flagged && `${flagged} line${flagged === 1 ? ' is' : 's are'} flagged.`].filter(Boolean);
    soft.hidden = !notes.length; soft.textContent = notes.join(' ');
    const lock = () => { $('kd-finish-go').disabled = $('kd-finish-next').disabled = !!need && !force.checked; };
    force.onchange = lock; lock();
  }
  const returnForm = $('kd-return-form');
  if (returnForm) returnForm.addEventListener('submit', () => {          // an urgent return also emails the team straight away
    if ($('kd-return-urgent').checked) navigator.sendBeacon(`/staff/kedapp/${store.orderId}/api/urgent`,
      new Blob([JSON.stringify({ text: $('kd-return-note').value })], { type: 'application/json' }));
  });
  $('kd-message-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const text = $('kd-message-body').value.trim(); if (!text) return;
    const body = `[${$('kd-message-cat').value}] ${$('kd-message-subject').value.trim()}\n${text}`;
    const res = await fetch(`/staff/orders/${store.orderId}/messages`, { method: 'POST', redirect: 'manual',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: new URLSearchParams({ body, visibility: 'internal' }) });
    if (res.ok || res.type === 'opaqueredirect') {
      if ($('kd-message-cat').value === 'Something stops me working') core.request('urgent', { text }).catch(() => {});
      $('kd-message-body').value = ''; $('kd-dlg-message').close(); toast('Message sent to the team.');
    } else toast('The message could not be sent. Try again.');
  });

  // ---- keyboard
  const step = (delta) => { const ids = cards.order(), i = ids.indexOf(store.selected), id = ids[Math.max(0, Math.min(ids.length - 1, i + delta))]; if (id) { actions.select(id, true); cards.focus(id); } };
  keysMod.installShortcuts({
    play: () => player.toggle(), undo: () => history('undo'), redo: () => history('redo'),
    find: () => pop.open('find', true), volume: toggleVolume, keys: () => pop.open('keys'), splitBg: markBackground,
    zoomIn: () => timeline.setZoom(Math.min(100, Number($('kd-zoom').value) + 8)), zoomOut: () => timeline.setZoom(Math.max(0, Number($('kd-zoom').value) - 8)),
    resynth: withSel((s) => actions.resynth(s.id)),
    mergeNext: withSel((s) => actions.merge(s.id, 'next')), mergePrev: withSel((s) => actions.merge(s.id, 'previous')),
    split: withSel((s) => actions.split(s.id)), retain: withSel((s) => actions.retain(s.id)),
    flag: withSel((s) => actions.flag(s.id, !s.flagged)),
    playSegment: withSel((s) => player.playRange(s.start, s.end)),
    createBelow: withSel((s) => act(`segment/${s.id}/create`, { below: true })), createAbove: withSel((s) => act(`segment/${s.id}/create`, { below: false })),
    next: () => step(1), prev: () => step(-1),
    toStart: withSel((s) => player.seek(s.start)), toEnd: withSel((s) => player.seek(s.end)),
    nudgeFwd: withSel((s) => act(`segment/${s.id}/nudge`, { delta_ms: 100 })), nudgeBack: withSel((s) => act(`segment/${s.id}/nudge`, { delta_ms: -100 })),
    trimFwd: withSel((s) => act(`segment/${s.id}/trim`, { delta_ms: 100 })), trimBack: withSel((s) => act(`segment/${s.id}/trim`, { delta_ms: -100 })),
    seekBack: () => player.seek(Math.max(0, store.playheadMs - 2000)), back5,
    seekFwd: () => player.seek(Math.min(store.order.duration_ms || store.playheadMs + 2000, store.playheadMs + 2000)),
    slower: () => setRate(player.rate() - 0.25), faster: () => setRate(player.rate() + 0.25),
    playFrom: withSel((s) => player.playFrom(s.start)),
    saveNow: async () => { await cards.flushAll(); },
    retranslate: withSel(async (s) => { await cards.flushAll(); return act(`segment/${s.id}/retranslate`, undefined, { audio: true }); }),
    speaker: withSel((s) => cards.editSpeaker(s.id)),
    nextFlag: () => flagJump(1), prevFlag: () => flagJump(-1),
    bookmark: withSel((s) => cards.toggleBookmark(s.id)),
    caseFirst: textTool('caseFirst'), caseAll: textTool('caseAll'), capitals: textTool('capitals'), quote: textTool('quote'),
    cutOff: textTool('cutOff'), inaudible: textTool('inaudible'), crosstalk: textTool('crosstalk'), macro,
  });

  // ---- go
  setPlayIcon(false); cards.render(); refreshHistory(); timeline.resize(); timeline.fit(); await player.attach(); syncSource(); watchSeparation();
  core.heard.forEach((id) => cards.markHeard(id));
  await loadPeaks(['source', 'voices', 'bed']);
  window.addEventListener('beforeunload', () => { cards.flushAll(); });
})();
