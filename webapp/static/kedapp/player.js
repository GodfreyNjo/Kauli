// Playback: the original video (or audio) is the clock; the dub's voices and the original-sound bed play in step with it.
// Each of the three can be muted on its own, as the three rows of the timeline offer.

export function createPlayer(core, video, voices, bed, hooks) {
  const { store } = core;
  let raf = 0, stopAt = null;
  const stems = [voices, bed];

  function sync(force) {
    const t = video.currentTime;
    for (const el of stems) if (el.src && (force || Math.abs(el.currentTime - t) > 0.2)) el.currentTime = t;
  }

  function tick() {
    store.playheadMs = video.currentTime * 1000;
    hooks.onTime(store.playheadMs);
    if (stopAt !== null && store.playheadMs >= stopAt) { pause(); return; }
    sync(false);
    if (!video.paused) raf = requestAnimationFrame(tick);
  }

  async function play() {
    sync(true);
    await Promise.allSettled([video.play(), ...stems.filter((e) => e.src).map((e) => e.play())]);
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(tick);
    hooks.onState(true);
  }

  function pause() {
    stopAt = null;
    video.pause(); stems.forEach((e) => e.pause());
    cancelAnimationFrame(raf);
    hooks.onState(false);
    tick();
  }

  function seek(ms) {
    video.currentTime = Math.max(0, ms / 1000);
    sync(true);
    store.playheadMs = Math.max(0, ms);
    hooks.onTime(store.playheadMs);
  }

  return {
    toggle: () => (video.paused ? play() : pause()),
    play, pause, seek,
    playRange(from, to) { seek(from); stopAt = to; return play(); },
    isPlaying: () => !video.paused,
    // The dub's files changed: load the new ones and carry on from the same moment.
    reload() {
      const t = video.currentTime, playing = !video.paused, stamp = Date.now();
      for (const [el, name] of [[voices, 'voices'], [bed, 'bed']]) {
        el.src = `${store.media[name]}?v=${stamp}`;
        el.load();
        el.currentTime = t;
      }
      if (playing) play();
    },
    mute(which, muted) {
      ({ source: video, voices, bed }[which]).muted = muted;
    },
    attach() {
      video.src = store.media.video;
      if (store.media.has_stems) {
        voices.src = store.media.voices; bed.src = store.media.bed;
      }
      video.muted = true;                                        // the original is silent by default: the editor listens to the dub
      video.addEventListener('loadedmetadata', () => hooks.onDuration(video.duration * 1000));
      video.addEventListener('ended', pause);
    },
  };
}
