// Playback: the original (a video file, or the YouTube video it came from) is the clock; the dub's voices and the
// original-sound bed play in step with it. Each of the three can be muted on its own, as the rows of the timeline offer.
// A video that came from YouTube plays from our own copy once the system has made one, and from YouTube until then; with
// a copy, the editor can still choose YouTube's player. If YouTube cannot show a video (the owner switched embedding off,
// or YouTube is unreachable) the file is used instead, so playback never depends on YouTube.

const YT_WAIT_MS = 5000;
let youtubeApi = null;

function loadYouTube() {                                    // load YouTube's player script once; resolves false if it cannot
  if (youtubeApi) return youtubeApi;
  youtubeApi = new Promise((resolve) => {
    if (window.YT && window.YT.Player) return resolve(true);
    const previous = window.onYouTubeIframeAPIReady;
    window.onYouTubeIframeAPIReady = () => { if (previous) previous(); resolve(true); };
    const tag = document.createElement('script');
    tag.src = 'https://www.youtube.com/iframe_api'; tag.onerror = () => resolve(false);
    document.head.appendChild(tag);
    setTimeout(() => resolve(false), YT_WAIT_MS);
  });
  return youtubeApi;
}

const elementClock = (el) => ({
  time: () => el.currentTime, seek: (s) => { el.currentTime = s; }, play: () => el.play(), pause: () => el.pause(),
  paused: () => el.paused, mute: (m) => { el.muted = m; },
});

const youtubeClock = (yt) => ({
  time: () => yt.getCurrentTime() || 0, seek: (s) => yt.seekTo(s, true), play: () => { yt.playVideo(); return Promise.resolve(); },
  pause: () => yt.pauseVideo(), paused: () => ![1, 3].includes(yt.getPlayerState()),         // 1 playing, 3 buffering
  mute: (m) => (m ? yt.mute() : yt.unMute()),
});

export function createPlayer(core, video, voices, bed, hooks) {
  const { store } = core;
  const stems = [voices, bed];
  let clock = elementClock(video), raf = 0, stopAt = null, ytPlayer = null, kind = 'copy', wired = false, sourceMuted = true;

  function sync(force) {
    const t = clock.time();
    for (const el of stems) if (el.src && (force || Math.abs(el.currentTime - t) > 0.2)) el.currentTime = t;
  }

  function tick() {
    store.playheadMs = clock.time() * 1000;
    hooks.onTime(store.playheadMs);
    if (stopAt !== null && store.playheadMs >= stopAt) { pause(); return; }
    sync(false);
    if (!clock.paused()) raf = requestAnimationFrame(tick);
  }

  async function play() {
    sync(true);
    await Promise.allSettled([clock.play(), ...stems.filter((e) => e.src).map((e) => e.play())]);
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(tick);
    hooks.onState(true);
  }

  function pause() {
    stopAt = null;
    clock.pause(); stems.forEach((e) => e.pause());
    cancelAnimationFrame(raf);
    hooks.onState(false);
    tick();
  }

  function seek(ms) {
    clock.seek(Math.max(0, ms / 1000));
    sync(true);
    store.playheadMs = Math.max(0, ms);
    hooks.onTime(store.playheadMs);
  }

  // YouTube's player lives in its own wrapper, which is emptied and rebuilt each time, so it can be shown, left and shown again
  function closeYouTube() {
    const wrap = document.getElementById('kd-yt-wrap');
    if (ytPlayer && ytPlayer.destroy) { try { ytPlayer.destroy(); } catch (e) { /* already gone */ } }
    ytPlayer = null;
    wrap.hidden = true; wrap.innerHTML = '<div id="kd-yt"></div>';
  }

  function useFile() {
    closeYouTube();
    clock = elementClock(video); kind = 'copy';
    video.hidden = false;
    if (!video.src) video.src = store.media.video;
    video.muted = sourceMuted;                                  // the original is silent until the editor unmutes it
    if (!wired) {
      wired = true;
      video.addEventListener('loadedmetadata', () => hooks.onDuration(video.duration * 1000));
      video.addEventListener('ended', pause);
    }
  }

  async function useYouTube() {
    if (!store.media.youtube || !(await loadYouTube())) return false;
    return new Promise((resolve) => {
      const wrap = document.getElementById('kd-yt-wrap'), host = document.getElementById('kd-yt');
      let answered = false;
      wrap.hidden = false; video.hidden = true;
      const giveUp = () => { if (answered) return; answered = true; closeYouTube(); video.hidden = false; resolve(false); };
      ytPlayer = new window.YT.Player(host, {
        videoId: store.media.youtube,
        playerVars: { controls: 0, disablekb: 1, rel: 0, modestbranding: 1, playsinline: 1, origin: location.origin },
        events: {
          onReady: () => {
            if (answered) return;
            answered = true; clock = youtubeClock(ytPlayer); kind = 'youtube'; clock.mute(sourceMuted);
            hooks.onDuration(ytPlayer.getDuration() * 1000); resolve(true);
          },
          onError: () => {                                       // before ready: use the file; after: the video was pulled or blocked
            if (!answered) return giveUp();
            pause(); useFile();
            core.emit('toast', 'YouTube would not play this video here, so our copy plays instead.');
          },
          onStateChange: (e) => { if (e.data === 0) pause(); },       // 0: the video ended
        },
      });
      setTimeout(giveUp, YT_WAIT_MS);
    });
  }

  return {
    toggle: () => (clock.paused() ? play() : pause()),
    play, pause, seek,
    playRange(from, to) { seek(from); stopAt = to; return play(); },
    isPlaying: () => !clock.paused(),
    current: () => kind,
    // The dub's files changed: load the new ones and carry on from the same moment.
    reload() {
      const t = clock.time(), playing = !clock.paused(), stamp = Date.now();
      for (const [el, name] of [[voices, 'voices'], [bed, 'bed']]) {
        el.src = `${store.media[name]}?v=${stamp}`;
        el.load();
        el.currentTime = t;
      }
      if (playing) play();
    },
    mute(which, muted) {
      if (which === 'source') { sourceMuted = muted; clock.mute(muted); }
      else ({ voices, bed })[which].muted = muted;
    },
    // Change where the picture plays from ('copy' or 'youtube'), carrying on from the same moment. Returns where it ended up.
    async source(want) {
      const t = clock.time(), playing = !clock.paused();
      pause();
      if (want === 'youtube') { if (!(await useYouTube())) useFile(); } else useFile();
      clock.mute(sourceMuted);
      seek(t * 1000);
      if (playing) play();
      return kind;
    },
    async attach() {
      if (store.media.has_stems) { voices.src = store.media.voices; bed.src = store.media.bed; }
      const copyReady = store.media.copy === 'ready';
      if (store.media.youtube && !copyReady && (await useYouTube())) return clock;
      useFile();
      return clock;
    },
  };
}
