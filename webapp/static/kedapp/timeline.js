// The timeline: a ruler, the background, the original voices (top) and the dubbed voices (bottom), drawn on one canvas.
// The original is read-only; dubbed lines can be moved, stretched and levelled, exactly as an editor drags waveforms.

const RULER = 22, BED = 24, LANE = 48, EDGE = 7;
const SILENCE = 0.05;               // a bar under this share of its block's loudest moment is drawn as a pause
const SMEAR = 0.5;                  // how much of a loud bar its neighbours keep: a dip inside a word is bridged, a real pause (about
                                    // 0.4 s or more at the default zoom) still shows as a short, close cut, as in 3Play
const READABLE_PPS = 60;            // pixels per second at which blocks are long enough to see where the pauses are
const STEPS = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800, 3600];
const Y = { bed: RULER, source: RULER + BED, target: RULER + BED + LANE };

export function createTimeline(core, canvas, hooks) {
  const { store } = core;
  const ctx = canvas.getContext('2d');
  const css = getComputedStyle(document.documentElement);
  const tones = new Map();                                 // read once: reading a style for every block of every frame is slow
  const tone = (name) => { if (!tones.has(name)) tones.set(name, css.getPropertyValue(name).trim() || '#999'); return tones.get(name); };
  new MutationObserver(() => tones.clear()).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'class'] });
  const peaks = { source: null, voices: null, bed: null };
  let pps = 40, scrollMs = 0, width = 0, drag = null, hover = null, dpr = 1;

  const msToX = (ms) => (ms - scrollMs) / 1000 * pps;
  const xToMs = (x) => scrollMs + x / pps * 1000;
  let total = 0;                                           // worked out again only when the lines change
  const totalMs = () => total || (total = store.segments.reduce((m, s) => Math.max(m, s.end), Math.max(store.order.duration_ms || 0, 1000)));
  core.on('segments', () => { total = 0; });
  core.on('loaded', () => { total = 0; });
  const laneAt = (y) => (y < Y.bed ? 'ruler' : y < Y.source ? 'bed' : y < Y.target ? 'source' : y < Y.target + LANE ? 'target' : null);

  function resize() {
    const rect = canvas.getBoundingClientRect();
    dpr = window.devicePixelRatio || 1;
    width = rect.width;
    canvas.width = Math.round(rect.width * dpr);
    canvas.height = Math.round(rect.height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    draw();
  }

  function colors(seg) {
    const c = seg.color % 6;
    return { fill: tone(`--kd-c${c}-fill`), line: tone(`--kd-c${c}-line`), wave: tone(`--kd-c${c}-wave`) };
  }

  function drawRuler() {
    ctx.fillStyle = tone('--kd-bg'); ctx.fillRect(0, 0, width, RULER);
    const step = STEPS.find((s) => s * pps >= 80) || 3600;
    ctx.fillStyle = tone('--kd-muted'); ctx.strokeStyle = tone('--kd-line'); ctx.font = '11px system-ui'; ctx.textBaseline = 'middle';
    for (let t = Math.floor(scrollMs / 1000 / step) * step; msToX(t * 1000) < width; t += step) {
      const x = msToX(t * 1000);
      ctx.beginPath(); ctx.moveTo(x, RULER - 6); ctx.lineTo(x, RULER); ctx.stroke();
      ctx.fillText(`${String(Math.floor(t / 60)).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`, x + 3, RULER / 2);
    }
  }

  // A waveform across [from, to]: a bar every 2 pixels, each as tall as the loudest moment it covers (so it looks the same
  // zoomed in or out). With `stretch`, the block's own loudest moment reaches the top of the lane, so quiet blocks fill it too.
  const gains = new WeakMap();                           // waveform -> block window -> its stretch (kept until the waveform is replaced)
  function stretchGain(data, from, to, peakIn) {
    const key = `${from}:${to}`, perBlock = gains.get(data) || gains.set(data, new Map()).get(data);
    if (!perBlock.has(key)) perBlock.set(key, 1 / Math.max(peakIn(Math.floor(from / 1000 * data.bps), Math.ceil(to / 1000 * data.bps)), 0.05));
    return perBlock.get(key);
  }

  function drawWave(data, y, h, from, to, color, stretch = false) {
    if (!data || !data.peaks.length) return;
    const bars = data.peaks, bps = data.bps, mid = y + h / 2;
    const peakIn = (a, b) => { let v = 0; for (let i = a; i < b; i++) v = Math.max(v, bars[i] || 0); return v; };
    const gain = stretch ? stretchGain(data, from, to, peakIn) : 1;
    ctx.fillStyle = color;
    const step = stretch ? 3 : 2;                          // thin bars with a small, even gap, as in a transcription tool
    const x0 = Math.max(0, Math.floor(msToX(from))), x1 = Math.min(width, Math.ceil(msToX(to)));
    const level = [];
    for (let x = x0; x < x1; x += step) {
      const a = Math.floor(xToMs(x) / 1000 * bps);
      level.push(Math.min(1, peakIn(a, Math.max(a + 1, Math.ceil(xToMs(x + step) / 1000 * bps))) * gain));
    }
    if (stretch) {                                         // let each bar carry a little of its neighbours, so one quiet
      for (let i = 1; i < level.length; i++) level[i] = Math.max(level[i], level[i - 1] * SMEAR);    // instant in the middle
      for (let i = level.length - 2; i >= 0; i--) level[i] = Math.max(level[i], level[i + 1] * SMEAR); // of a word is not a gap
    }
    level.forEach((v, i) => {
      const x = x0 + i * step;
      if (stretch) { ctx.globalAlpha = 0.5; ctx.fillRect(x, mid, 1, 1); ctx.globalAlpha = 1; }    // the dotted line a pause leaves
      if (stretch && v < SILENCE) return;
      const bh = Math.max(2, Math.pow(v, 0.7) * h * (stretch ? 0.8 : 1));
      ctx.fillRect(x, mid - bh / 2, 1, bh);
    });
  }

  function block(seg, from, to, y, kind) {
    const x = msToX(from), w = Math.max(3, msToX(to) - x);
    if (x > width || x + w < 0) return;
    const c = colors(seg);
    const selected = store.selected === seg.id && kind === 'target';
    // a pale body so the wave stands out, with the speaker's colour as a header strip and an outline
    ctx.strokeStyle = selected ? tone('--kd-accent') : c.line; ctx.lineWidth = selected ? 2.5 : 1; ctx.setLineDash(seg.retain ? [4, 3] : []);
    ctx.beginPath(); ctx.roundRect(x, y + 3, w, LANE - 6, 5);
    ctx.fillStyle = tone('--kd-panel'); ctx.fill();
    ctx.save(); ctx.clip();
    ctx.fillStyle = seg.retain ? tone('--kd-bg') : c.fill; ctx.globalAlpha = 0.45; ctx.fillRect(x, y + 3, w, LANE - 6); ctx.globalAlpha = 1;
    ctx.fillRect(x, y + 3, w, 13);
    ctx.restore();
    ctx.beginPath(); ctx.roundRect(x, y + 3, w, LANE - 6, 5); ctx.stroke(); ctx.setLineDash([]);
    ctx.save(); ctx.beginPath(); ctx.rect(x, y, w, LANE); ctx.clip();
    drawWave(kind === 'source' ? peaks.source : peaks.voices, y + 17, LANE - 34, from, to, c.wave, true);   // between the name and the words
    ctx.fillStyle = tone('--kd-ink'); ctx.font = '600 10px system-ui'; ctx.textBaseline = 'top';
    ctx.fillText(seg.retain ? 'ORIGINAL' : (seg.speaker_name || seg.speaker), x + 4, y + 5);
    if (w > 70) { ctx.font = '10px system-ui'; ctx.fillText((kind === 'source' ? seg.source_text : seg.written).slice(0, Math.floor(w / 5.5)), x + 4, y + LANE - 14); }
    if (kind === 'target' && seg.flagged && w > 24) {                       // an editor's flag: a small red pennant
      ctx.fillStyle = '#d6246e'; ctx.fillRect(x + w - 15, y + 4, 1.5, 12);
      ctx.beginPath(); ctx.moveTo(x + w - 14, y + 4); ctx.lineTo(x + w - 5, y + 7.500); ctx.lineTo(x + w - 14, y + 11); ctx.fill();
    }
    if (kind === 'target' && seg.flags.length) { ctx.fillStyle = tone('--kd-warn'); ctx.fillRect(x, y + 3, w, 3); }
    if (kind === 'target' && store.volumeMode) volumeBar(seg, x, y, w);
    ctx.restore();
  }

  function volumeBar(seg, x, y, w) {
    const level = (seg.volume_db + 30) / 42, h = (LANE - 8) * level;
    ctx.fillStyle = 'rgba(8,120,200,0.25)'; ctx.fillRect(x, y + LANE - 4 - h, w, h);
    ctx.fillStyle = tone('--kd-ink'); ctx.font = '600 10px system-ui'; ctx.textBaseline = 'top';
    ctx.fillText(`VOLUME: ${seg.volume_db}dB`, x + 4, y + 18);
  }

  function drawBed() {
    ctx.fillStyle = tone('--kd-bg'); ctx.fillRect(0, Y.bed, width, BED);
    drawWave(peaks.bed, Y.bed - 14, BED + 20, scrollMs, scrollMs + width / pps * 1000, 'rgba(232,119,46,0.55)');
    for (const r of store.bg) {
      const x = msToX(r.start_ms), w = msToX(r.end_ms) - x;
      ctx.fillStyle = 'rgba(232,119,46,0.18)'; ctx.fillRect(x, Y.bed, w, BED);
      ctx.fillStyle = tone('--kd-ink'); ctx.font = '600 10px system-ui'; ctx.textBaseline = 'top';
      ctx.fillText(`${r.db}dB`, x + 4, Y.bed + 3);
    }
    for (const r of store.bgClean || []) {                      // speech was removed again here
      const x = msToX(r.start_ms), w = msToX(r.end_ms) - x;
      ctx.fillStyle = 'rgba(31,157,110,0.20)'; ctx.fillRect(x, Y.bed, w, BED);
      ctx.fillStyle = tone('--kd-ink'); ctx.font = '600 10px system-ui'; ctx.textBaseline = 'bottom';
      ctx.fillText('speech removed', x + 4, Y.bed + BED - 2);
    }
    const picked = drag && (drag.kind === 'region' || drag.kind === 'clean') ? drag : store.bgPick;
    if (picked) {
      ctx.fillStyle = 'rgba(8,120,200,0.25)'; ctx.fillRect(msToX(Math.min(picked.a, picked.b)), Y.bed, Math.abs(msToX(picked.b) - msToX(picked.a)), BED);
    }
  }

  // Pointer moves come faster than the screen is drawn: draw once for the next frame, whatever happened before it.
  let queued = 0;
  function later() { if (!queued) queued = requestAnimationFrame(() => { queued = 0; draw(); }); }

  function draw() {
    if (!width) return;
    ctx.clearRect(0, 0, width, canvas.height / dpr);
    drawRuler(); drawBed();
    ctx.fillStyle = tone('--kd-panel'); ctx.fillRect(0, Y.source, width, LANE * 2);
    for (const seg of store.segments) {
      if (seg.type === 'gap') continue;
      block(seg, seg.source_start, seg.source_end, Y.source, 'source');
      const d = drag && drag.id === seg.id ? drag : null;
      block(seg, d ? d.start : seg.start, d ? d.end : seg.end, Y.target, 'target');
    }
    if (drag && drag.kind === 'retain') {
      ctx.fillStyle = 'rgba(8,120,200,0.2)'; ctx.fillRect(msToX(Math.min(drag.a, drag.b)), Y.source, Math.abs(msToX(drag.b) - msToX(drag.a)), LANE);
    }
    if (hover && hover.lane === 'source' && !hover.seg && !drag) plusHint(hover.x);
    if (store.bgMark != null) {
      ctx.strokeStyle = tone('--kd-accent'); ctx.setLineDash([4, 3]); ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.moveTo(msToX(store.bgMark), Y.bed); ctx.lineTo(msToX(store.bgMark), Y.source); ctx.stroke(); ctx.setLineDash([]);
    }
    const px = msToX(store.playheadMs);
    ctx.strokeStyle = '#d6246e'; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(px, 0); ctx.lineTo(px, Y.target + LANE); ctx.stroke();
    thumb();
  }

  // the "+" that shows where a stretch of original sound can be added (double-click, or drag across the row)
  function plusHint(x) {
    const y = Y.source + LANE / 2;
    ctx.fillStyle = tone('--kd-accent'); ctx.beginPath(); ctx.arc(x, y, 11, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(x - 5, y); ctx.lineTo(x + 5, y); ctx.moveTo(x, y - 5); ctx.lineTo(x, y + 5); ctx.stroke();
  }

  function thumb() {
    const el = document.getElementById('kd-tl-thumb'), track = document.getElementById('kd-tl-scroll');
    if (!el || !track) return;
    const total = totalMs(), view = width / pps * 1000, w = track.clientWidth;
    const size = Math.max(30, Math.min(w, w * view / total));
    el.style.width = size + 'px';
    el.style.left = (view >= total ? 0 : (w - size) * Math.min(1, scrollMs / (total - view))) + 'px';
  }

  function hit(x, y) {
    const lane = laneAt(y);
    if (lane !== 'target') return { lane };
    const ms = xToMs(x), seg = store.segments.find((s) => s.type !== 'gap' && ms >= s.start - EDGE / pps * 1000 && ms <= s.end + EDGE / pps * 1000);
    if (!seg) return { lane };
    const edge = Math.abs(x - msToX(seg.start)) <= EDGE ? 'left' : Math.abs(x - msToX(seg.end)) <= EDGE ? 'right' : 'body';
    return { lane, seg, edge };
  }

  function localPoint(e) {
    const r = canvas.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  function down(e) {
    const { x, y } = localPoint(e), h = hit(x, y), ms = xToMs(x);
    canvas.setPointerCapture(e.pointerId);
    if (h.seg) {
      hooks.onSelect(h.seg.id);
      drag = { kind: h.edge, id: h.seg.id, x0: x, start: h.seg.start, end: h.seg.end, db: h.seg.volume_db, y0: y, moved: false };
      if (store.volumeMode) drag.kind = 'volume';
    } else if (h.lane === 'source' && !store.volumeMode) drag = { kind: 'retain', a: ms, b: ms, x0: x, moved: false };
    else if (h.lane === 'bed') {                       // dragging levels it in volume mode, else picks a stretch to clean
      drag = { kind: store.volumeMode ? 'region' : 'clean', a: ms, b: ms, x0: x, moved: false };
      if (!store.volumeMode) hooks.onSeek(ms);
    } else { drag = { kind: 'seek', x0: x, moved: false }; hooks.onSeek(ms); }
    draw();
  }

  function move(e) {
    const { x, y } = localPoint(e);
    if (!drag) { hover = { ...hit(x, y), x }; later(); canvas.style.cursor = hover.edge === 'body' ? 'grab' : hover.edge ? 'ew-resize' : hover.lane === 'source' ? 'crosshair' : 'default'; return; }
    if (Math.abs(x - drag.x0) > 3 || (drag.y0 !== undefined && Math.abs(y - drag.y0) > 3)) drag.moved = true;
    const dms = (x - drag.x0) / pps * 1000;
    if (drag.kind === 'body') { const seg = core.byId(drag.id); drag.start = seg.start + dms; drag.end = seg.end + dms; }
    if (drag.kind === 'left') drag.start = Math.min(core.byId(drag.id).start + dms, drag.end - 200);
    if (drag.kind === 'right') drag.end = Math.max(core.byId(drag.id).end + dms, drag.start + 200);
    if (drag.kind === 'retain' || drag.kind === 'region' || drag.kind === 'clean') drag.b = xToMs(x);
    if (drag.kind === 'volume') drag.db = Math.max(-30, Math.min(12, Math.round((core.byId(drag.id).volume_db - (y - drag.y0) * 0.2) * 2) / 2));
    later();
  }

  function up() {
    const d = drag; drag = null;
    if (!d || !d.moved) { draw(); return; }
    const seg = d.id ? core.byId(d.id) : null;
    if (['body', 'left', 'right'].includes(d.kind) && seg) hooks.onWindow(seg.id, Math.round(Math.max(0, d.start)), Math.round(d.end));
    if (d.kind === 'volume' && seg) hooks.onVolume(seg.id, d.db);
    if (d.kind === 'retain') hooks.onRetain(Math.round(Math.min(d.a, d.b)), Math.round(Math.max(d.a, d.b)));
    if (d.kind === 'region') hooks.onBackground(Math.round(Math.min(d.a, d.b)), Math.round(Math.max(d.a, d.b)), -10);
    if (d.kind === 'clean') hooks.onPick(Math.round(Math.max(0, Math.min(d.a, d.b))), Math.round(Math.max(d.a, d.b)));
    draw();
  }

  function wheel(e) {
    if (e.ctrlKey || e.metaKey) { e.preventDefault(); zoomAround(e.deltaY < 0 ? 1.2 : 1 / 1.2, localPoint(e).x); return; }
    if (e.deltaX || e.shiftKey) { e.preventDefault(); scrollTo(scrollMs + (e.deltaX || e.deltaY) / pps * 1000); }
  }

  function zoomAround(factor, x) {
    const anchor = xToMs(x);
    pps = Math.max(6, Math.min(600, pps * factor));
    scrollMs = Math.max(0, anchor - x / pps * 1000);
    draw(); hooks.onZoom(zoomValue());
  }

  const zoomValue = () => Math.round(Math.log2(pps / 6) / Math.log2(100) * 100);
  function setZoom(value) {
    const center = scrollMs + width / pps * 500;
    pps = 6 * Math.pow(100, value / 100);
    scrollMs = Math.max(0, center - width / pps * 500);
    draw();
  }

  function scrollTo(ms) { scrollMs = Math.max(0, Math.min(ms, totalMs() - width / pps * 1000 * 0.2)); draw(); }
  function ensureVisible(ms, follow) {
    const view = width / pps * 1000;
    if (ms < scrollMs || ms > scrollMs + view * (follow ? 0.9 : 1)) scrollTo(ms - view * 0.2);
  }

  function dragThumb(e) {
    const track = document.getElementById('kd-tl-scroll'), rect = track.getBoundingClientRect();
    const place = (ev) => scrollTo((ev.clientX - rect.left) / rect.width * totalMs() - width / pps * 500);
    place(e);
    const stop = () => { window.removeEventListener('pointermove', place); window.removeEventListener('pointerup', stop); };
    window.addEventListener('pointermove', place); window.addEventListener('pointerup', stop);
  }

  canvas.addEventListener('pointerdown', down);
  canvas.addEventListener('pointermove', move);
  canvas.addEventListener('pointerup', up);
  canvas.addEventListener('wheel', wheel, { passive: false });
  canvas.addEventListener('pointerleave', () => { hover = null; draw(); });
  canvas.addEventListener('dblclick', (e) => {
    const { x, y } = localPoint(e), h = hit(x, y);
    if (h.lane === 'source' && !store.volumeMode) hooks.onRetain(Math.round(xToMs(x)), Math.round(xToMs(x)) + 2000);
  });
  document.getElementById('kd-tl-scroll').addEventListener('pointerdown', dragThumb);
  new ResizeObserver(resize).observe(canvas);

  // A short recording fits across the timeline; a long one opens at a readable size and scrolls, because blocks squeezed
  // to a few pixels hide where the speech stops and starts.
  function fit() {
    pps = Math.max(READABLE_PPS, Math.min(160, width / Math.max(totalMs() / 1000, 1)));
    scrollMs = 0; draw(); hooks.onZoom(zoomValue());
  }

  return {
    draw, resize, setZoom, fit, ensureVisible, zoomValue,
    setPeaks(track, data) { peaks[track] = data; draw(); },
    // A stretch of a waveform the server remade: put it in place. False when the scale changed and the whole is needed.
    patchPeaks(track, part) {
      const old = peaks[track];
      if (!old || old.bps !== part.bps || old.top === undefined || Math.abs(old.top - part.top) > 1e-9) return false;
      const bars = old.peaks.slice();
      part.peaks.forEach((v, i) => { bars[part.start + i] = v; });
      peaks[track] = { ...old, peaks: bars };
      draw();
      return true;
    },
  };
}
