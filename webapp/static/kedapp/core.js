// KeDApp core: the page's one copy of the job, a small event bus, and the calls to the editing API.
// Every other module receives this through main.js, so nothing here is imported twice under two addresses.

export const fmtClock = (ms) => {
  const s = Math.max(0, Math.round(ms / 1000));
  return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
};
export const fmtStamp = (ms) => {
  const m = Math.floor(ms / 60000), s = Math.floor(ms / 1000) % 60;
  return String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0') + ':' + String(Math.round(ms % 1000)).padStart(3, '0');
};

export function createCore(orderId) {
  const bus = new EventTarget();
  const emit = (name, detail) => bus.dispatchEvent(new CustomEvent(name, { detail }));
  const on = (name, fn) => bus.addEventListener(name, (e) => fn(e.detail));

  const store = {
    orderId, order: {}, level: {}, segments: [], speakers: [], bg: [], profile: {}, media: {}, history: {},
    selected: null, playheadMs: 0, volumeMode: false, busy: 0,
  };
  let index = new Map();                       // lines by id: a long job has hundreds, looked up many times a second
  const byId = (id) => index.get(id);
  const sortSegments = () => {
    store.segments.sort((a, b) => a.start - b.start || a.source_start - b.source_start);
    index = new Map(store.segments.map((s) => [s.id, s]));
  };

  async function request(path, body, method = 'POST') {
    const res = await fetch(`/staff/kedapp/${orderId}/api/${path}`, {
      method, headers: { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.ok === false) throw new Error(data.error || data.detail || 'That did not work. Try again.');
    return data;
  }

  function load(state) {
    Object.assign(store, { order: state.order, level: state.level, segments: state.segments, speakers: state.speakers,
      bg: state.bg_regions, bgClean: state.bg_clean || [], profile: state.profile, media: state.media, history: state.history });
    sortSegments();
    emit('loaded');
  }

  // Fold a change reply into the page: touched lines replace or join, removed lines go.
  function merge(reply) {
    const touched = [];
    const at = new Map(store.segments.map((s, i) => [s.id, i]));
    for (const seg of reply.segments || []) {
      if (at.has(seg.id)) store.segments[at.get(seg.id)] = seg; else store.segments.push(seg);
      touched.push(seg.id);
    }
    const gone = reply.removed || [];
    if (gone.length) { const out = new Set(gone); store.segments = store.segments.filter((s) => !out.has(s.id)); }
    if (gone.includes(store.selected)) store.selected = null;
    if (reply.speakers) store.speakers = reply.speakers;
    if (reply.bg_regions) store.bg = reply.bg_regions;
    if (reply.bg_clean) store.bgClean = reply.bg_clean;
    if (reply.history) store.history = reply.history;
    sortSegments();
    emit('segments', { touched, gone });
    emit('history');
  }

  // Run one change: show "Saving", send it, fold in the reply, show "Saved" or why not.
  async function act(path, body, { audio = false } = {}) {
    store.busy += 1;
    emit('status', { text: audio ? 'Resynthesizing' : 'Saving', kind: 'busy' });
    let reply = null;
    let failed = false;
    try {
      reply = await request(path, body);
      merge(reply);
      (reply.notices || []).forEach((n) => emit('toast', n));
      // The server says which stretches of the dub it remade ("all", or [start, end] pairs); with no word, a change that
      // was meant to make sound counts as all of it.
      const mix = reply.mix === undefined ? (audio ? 'all' : []) : reply.mix;
      if (mix === 'all' || mix.length) emit('audio-changed', mix);
    } catch (err) {
      failed = true;
      emit('toast', err.message);
    } finally {
      store.busy -= 1;
    }
    if (!store.busy) emit('status', failed ? { text: 'Not saved', kind: 'bad' } : { text: 'Saved', kind: '' });
    return reply;
  }

  return { store, bus, emit, on, byId, request, load, merge, act };
}
