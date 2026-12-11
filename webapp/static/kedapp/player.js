// Playback. The dub's voices are the clock when there is a dub: sound is what the editor is waiting to hear, so it never
// waits for the picture. The picture (a video file, or the YouTube video it came from), the original-sound bed and the
// original's voices follow it and are pulled back into step if they drift. Each sound can be muted on its own, as the rows
// of the timeline offer. A video that came from YouTube plays from our own copy once the system has made one, and from
// YouTube until then; with a copy, the editor can still choose YouTube's player. If YouTube cannot show a video (the owner
// switched embedding off, or YouTube is unreachable) the file is used instead, so playback never depends on YouTube.

const YT_WAIT_MS = 5000;
const PICTURE_DRIFT_S = { copy: 0.35, youtube: 0.9 };       // how far the picture may lag the sound before it is moved
const PICTURE_RESYNC_MS = 1200;                              // and it is moved no more often than this, so it can keep up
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

export function createPlayer(core, video, voices, bed, vocals, hooks) {
  const { store } = core;
  const stems = [voices, bed, vocals];
  let clock = elementClock(video), raf = 0, stopAt = null, ytPlayer = null, kind = 'copy', wired = false;
  let sourceMuted = true, playing = false, quietUntil = 0, lastPictureSeek = 0, rate = 1;

  // Playback speed, as in Ereri: every sound and the picture together, voices at their own pitch.
  function applyRate() {
    for (const el of [voices, bed, vocals, video]) { el.defaultPlaybackRate = rate; el.playbackRate = rate; el.preservesPitch = true; }
    if (ytPlayer && ytPlayer.setPlaybackRate) { try { ytPlayer.setPlaybackRate(rate); } catch (e) { /* YouTube keeps its own */ } }
  }

  // With the original's voices on their own track the picture itself stays silent; without it, the picture carries them.
  const pictureMuted = () => store.media.separation === 'ready' || sourceMuted;

  // The sound that sets the time: the dub's voices when there are any, else the picture.
  const lead = () => (store.media.has_stems && voices.src ? voices : null);
  const now = () => (lead() ? lead().currentTime : clock.time());

  // The picture has controls of its own (YouTube's player, a click on the video). When the editor pauses or plays there, it
  // is the same as pressing the button here: everything follows. Changes the player makes itself are not mistaken for that.
  const quiet = () => { quietUntil = Date.now() + 500; };
  function fromPicture(what) {
    if (Date.now() < quietUntil) return;
    if (what === 'pause' && playing) pause();
    if (what === 'play' && !playing) play();
  }

  // Bring everything to the time of the lead sound. A sound that is already close is left alone: moving it makes the
  // browser fetch it again, which is exactly the wait this avoids.
  function sync(force) {
    const t = now(), sound = lead();
    for (const el of stems) if (el !== sound && el.src && (force || Math.abs(el.currentTime - t) > 0.2)) el.currentTime = t;
    if (!sound) return;
    const late = Math.abs(clock.time() - t) > PICTURE_DRIFT_S[kind];
    if (force || (late && Date.now() - lastPictureSeek > PICTURE_RESYNC_MS)) { clock.seek(t); lastPictureSeek = Date.now(); }
  }

  function tick() {
    store.playheadMs = now() * 1000;
    hooks.onTime(store.playheadMs);
    if (stopAt !== null && store.playheadMs >= stopAt) { pause(); return; }
    if (!playing) return;
    sync(false);
    raf = requestAnimationFrame(tick);
  }

  // Start everything at once and do not wait for any of it: the voices first, then the rest. Whatever is slower to start
  // (the picture, YouTube) catches up to the sound.
  function play() {
    quiet(); playing = true;
    sync(false);
    for (const el of stems) if (el.src) el.play().catch(() => {});
    Promise.resolve(clock.play()).catch(() => {});
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(tick);
    hooks.onState(true);
    return Promise.resolve();
  }

  function pause() {
    quiet(); playing = false;
    stopAt = null;
    stems.forEach((e) => e.pause()); clock.pause();
    cancelAnimationFrame(raf);
    hooks.onState(false);
    tick();
  }

  function seek(ms) {
    quiet();
    const t = Math.max(0, ms / 1000), sound = lead();
    if (sound) sound.currentTime = t; else clock.seek(t);
    sync(true);
    store.playheadMs = t * 1000;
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
    video.muted = pictureMuted();                               // the original is silent until the editor unmutes it
    if (!wired) {
      wired = true;
      video.addEventListener('loadedmetadata', () => hooks.onDuration(video.duration * 1000));
      video.addEventListener('ended', () => { if (!lead()) pause(); });
      video.addEventListener('pause', () => fromPicture('pause'));
      video.addEventListener('play', () => fromPicture('play'));
      video.addEventListener('click', () => (playing ? pause() : play()));
      voices.addEventListener('ended', pause);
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
            answered = true; clock = youtubeClock(ytPlayer); kind = 'youtube'; clock.mute(pictureMuted()); applyRate();
            hooks.onDuration(ytPlayer.getDuration() * 1000); resolve(true);
          },
          onError: () => {                                       // before ready: use the file; after: the video was pulled or blocked
            if (!answered) return giveUp();
            pause(); useFile();
            core.emit('toast', 'YouTube would not play this video here, so our copy plays instead.');
          },
          onStateChange: (e) => {                                   // 0 ended, 1 playing, 2 paused
            if (e.data === 0) { if (!lead()) pause(); } else if (e.data === 2) fromPicture('pause'); else if (e.data === 1) fromPicture('play');
          },
        },
      });
      setTimeout(giveUp, YT_WAIT_MS);
    });
  }

  // A sound file changed on the server: load the new one and put it back where it was, as soon as it can be placed.
  function reloadSound(el, url, t) {
    el.src = url;
    el.addEventListener('loadedmetadata', () => { el.currentTime = t; el.playbackRate = rate; if (playing) el.play().catch(() => {}); }, { once: true });
    el.load();
  }

  return {
    toggle: () => (playing ? pause() : play()),
    play, pause, seek,
    playRange(from, to) { seek(from); stopAt = to; return play(); },
    playFrom(from) { seek(from); stopAt = null; return play(); },
    setRate(r) { rate = Math.max(0.5, Math.min(2, Math.round(r * 4) / 4)); applyRate(); return rate; },
    rate: () => rate,
    timeMs: () => now() * 1000,                                   // where the sound is right now, not where it was last drawn
    isPlaying: () => playing,
    current: () => kind,
    // The dub's files changed: load the new ones and carry on from the same moment.
    reload() {
      const t = now(), stamp = Date.now();
      reloadSound(voices, `${store.media.voices}?v=${stamp}`, t);
      reloadSound(bed, `${store.media.bed}?v=${stamp}`, t);
    },
    mute(which, muted) {
      if (which === 'source') { sourceMuted = muted; vocals.muted = muted; clock.mute(pictureMuted()); }
      else ({ voices, bed })[which].muted = muted;
    },
    // Change where the picture plays from ('copy' or 'youtube'), carrying on from the same moment. Returns where it ended up.
    async source(want) {
      const t = now(), wasPlaying = playing;
      pause();
      if (want === 'youtube') { if (!(await useYouTube())) useFile(); } else useFile();
      clock.mute(pictureMuted());
      seek(t * 1000);
      if (wasPlaying) play();
      return kind;
    },
    // The original's voices and the background were told apart: the voices get their own track, and the bed is remade.
    separated() {
      reloadSound(vocals, `${store.media.vocals}?v=${Date.now()}`, now());
      vocals.muted = sourceMuted;
      clock.mute(true);
      this.reload();
    },
    async attach() {
      if (store.media.has_stems) { voices.src = store.media.voices; bed.src = store.media.bed; }
      if (store.media.separation === 'ready') { vocals.src = store.media.vocals; vocals.muted = sourceMuted; }
      const copyReady = store.media.copy === 'ready';
      if (store.media.youtube && !copyReady && (await useYouTube())) return clock;
      useFile();
      return clock;
    },
  };
}
