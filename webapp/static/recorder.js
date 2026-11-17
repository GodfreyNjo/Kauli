/* Record & Process: record in the browser, then process the take like any other file (the way the leading services do it).
   Settings first: the microphone and/or the sound of a tab or screen ("System audio", e.g. a call or a video that is playing), and which
   microphone. "Start recording" then makes the order window step aside and puts a small bar in front (stop, pause, time, level, discard)
   so the person can carry on in another tab. When they stop, the take is added to the upload list as an ordinary file (through
   window.kauliAddFiles, set by client_wizard.js), can be played back, and "Process this" moves on to the next step. Everything after that
   (price, languages, submit) is the same as for any file. Needs MediaRecorder and a microphone or tab-audio sharing; where the browser
   has none of them the control stays hidden. Only sound is recorded: video of the screen is never kept.
   When the take is stopped, a small "saving" window shows while it is added, and the order is submitted as it was set up (the
   progress window then follows it). The window opens on the settings (which sound, which microphone, the language and the service, and a few advanced switches); when the
   microphone is refused, a help window shows the browser steps to allow it. */
(function () {
  "use strict";
  var kT = window.kauliT || function (s, v) { return s; };
  var media = navigator.mediaDevices;
  var box = document.getElementById("mk-rec");
  var button = document.getElementById("rec-toggle");
  if (!box || !button || !window.MediaRecorder || !media || !media.getUserMedia) return;

  var $ = function (id) { return document.getElementById(id); };
  var label = $("rec-label"), clock = $("rec-time"), note = $("rec-note"), pauseButton = $("rec-pause");
  var meter = $("rec-meter"), level = $("rec-level"), done = $("rec-done"), preview = $("rec-preview");
  var optMic = $("opt-mic"), optSystem = $("opt-system"), deviceSelect = $("rec-device"), deviceWrap = $("rec-dev-wrap"), hint = $("rec-hint");
  var pill = $("rec-pill"), pillTime = $("pill-time"), pillLevel = $("pill-level"), pillPause = $("pill-pause");
  var langSelect = $("rec-lang"), serviceSelect = $("rec-service"), perm = $("rec-perm"), saving = $("rec-saving");
  var savingSince = 0, leaving = false;
  var MAX_SECONDS = 2 * 60 * 60;                         // a recording stops by itself after two hours
  var TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];
  var Context = window.AudioContext || window.webkitAudioContext;
  var recorder = null, streams = [], chunks = [], timer = null, frame = null, meterContext = null, mixContext = null, analyser = null;
  var segmentStart = 0, banked = 0, previewUrl = null;   // banked: milliseconds recorded before the current stretch (after a pause)
  var useMic = true, useSystem = false, discarding = false;

  box.hidden = false;
  if (!media.getDisplayMedia) optSystem.hidden = true;   // phones and some browsers cannot share a tab's sound
  // arriving from "record it from your browser instead" (a YouTube link our servers could not fetch): the sound of the tab, not the room
  if (media.getDisplayMedia && new URLSearchParams(location.search).get("system") === "1") { useSystem = true; useMic = false; }

  function say(text) { note.textContent = text || ""; }
  function pad(n) { return String(n).padStart(2, "0"); }
  function clockText(seconds) { return Math.floor(seconds / 60) + ":" + pad(Math.floor(seconds % 60)); }
  function extensionFor(mime) { return mime.indexOf("mp4") >= 0 ? "m4a" : mime.indexOf("ogg") >= 0 ? "ogg" : "webm"; }
  function elapsedSeconds() { return (banked + (recorder && recorder.state === "recording" ? Date.now() - segmentStart : 0)) / 1000; }
  function tellWindow(state) { document.dispatchEvent(new CustomEvent("kauli-rec", { detail: { state: state } })); }

  function nameFor(extension) {
    var d = new Date();
    return "recording-" + d.getFullYear() + pad(d.getMonth() + 1) + pad(d.getDate()) + "-" + pad(d.getHours()) + pad(d.getMinutes()) + "." + extension;
  }

  // ---- the settings: two switches and the choice of microphone
  function drawSwitch(el, on) {
    el.classList.toggle("is-on", on);
    el.setAttribute("aria-pressed", on ? "true" : "false");
    el.querySelector("b").textContent = on ? kT("ON") : kT("OFF");
  }
  function drawSettings() {
    drawSwitch(optMic, useMic); drawSwitch(optSystem, useSystem);
    deviceWrap.hidden = !useMic;
    hint.hidden = !useSystem;
  }
  function refreshDevices() {
    if (!media.enumerateDevices) return;
    media.enumerateDevices().then(function (list) {
      var mics = list.filter(function (d) { return d.kind === "audioinput"; });
      var keep = deviceSelect.value;
      deviceSelect.innerHTML = "";
      deviceSelect.appendChild(new Option(mics.length ? kT("Default microphone") : kT("No microphones available"), ""));
      mics.forEach(function (d, i) { deviceSelect.appendChild(new Option(d.label || kT("Microphone {n}", { n: i + 1 }), d.deviceId)); });
      deviceSelect.value = keep && mics.some(function (d) { return d.deviceId === keep; }) ? keep : "";
      deviceSelect.disabled = !mics.length;
    }).catch(function () { /* the default microphone is enough */ });
  }
  // ---- language and service: the same two choices as on the order form, shown here so the person can set them before recording
  function bindLanguage() {
    var form = $("source-lang-select");
    if (!langSelect || !form) return;
    langSelect.innerHTML = form.innerHTML;
    langSelect.value = form.value;
    langSelect.addEventListener("change", function () { form.value = langSelect.value; form.dispatchEvent(new Event("change", { bubbles: true })); });
    form.addEventListener("change", function () { langSelect.value = form.value; });
  }
  function bindService() {
    var radios = [].slice.call(document.querySelectorAll('input[name="service_level"]'));
    if (!serviceSelect || !radios.length) return;
    radios.forEach(function (r) {
      var name = r.closest("label") ? r.closest("label").querySelector("strong") : null;
      serviceSelect.appendChild(new Option(name ? name.textContent.trim() : r.value, r.value));
    });
    var pick = function () { var on = radios.filter(function (r) { return r.checked; })[0]; if (on) serviceSelect.value = on.value; };
    pick();
    radios.forEach(function (r) { r.addEventListener("change", pick); });
    serviceSelect.addEventListener("change", function () {
      var r = radios.filter(function (x) { return x.value === serviceSelect.value; })[0];
      if (r && !r.disabled) { r.checked = true; r.dispatchEvent(new Event("change", { bubbles: true })); }
    });
  }
  bindLanguage();
  bindService();

  // ---- leaving the recorder: back to the order form, where a finished take is waiting in the list
  // the take is submitted as the order it was set up for (the language and service chosen in the recorder window); the order's own
  // progress window then follows it. Nothing is charged here: if payment is due, the payment window comes first.
  function submitTake() {
    var form = $("order-form");
    if (!form || leaving) return;
    setTimeout(function () { if (form.requestSubmit) form.requestSubmit(); }, 0);
  }
  function leaveRecorder() { document.dispatchEvent(new CustomEvent("kauli-rec-leave")); }          // the order window goes back to its form
  if ($("rec-x")) $("rec-x").addEventListener("click", leaveRecorder);

  // ---- the help window for a refused microphone
  function showPermission() { if (perm && perm.showModal && !perm.open) perm.showModal(); }
  [].forEach.call(document.querySelectorAll("[data-perm-close]"), function (b) { b.addEventListener("click", function () { if (perm) perm.close(); }); });

  optMic.addEventListener("click", function () { useMic = !useMic; drawSettings(); });
  optSystem.addEventListener("click", function () { useSystem = !useSystem; drawSettings(); });
  if (media.addEventListener) media.addEventListener("devicechange", refreshDevices);
  drawSettings();
  refreshDevices();

  // ---- what the person sees while idle, and while recording
  function showIdle() {
    button.setAttribute("aria-pressed", "false");
    button.classList.remove("is-recording");
    label.textContent = done.hidden ? kT("Start recording") : kT("Record another");
    clock.hidden = true;
    meter.hidden = true;
    pauseButton.hidden = true;
    pill.hidden = true;
    pillPause.classList.remove("is-paused");
  }

  function showLevel() {                                  // the loudness of the last instant, as the width of a bar
    if (!analyser) return;
    var samples = new Uint8Array(analyser.fftSize);
    analyser.getByteTimeDomainData(samples);
    var peak = 0;
    for (var i = 0; i < samples.length; i++) peak = Math.max(peak, Math.abs(samples[i] - 128));
    var width = Math.min(100, Math.round((peak / 128) * 160)) + "%";
    level.style.width = width; pillLevel.style.width = width;
    frame = requestAnimationFrame(showLevel);
  }

  function closeContext(c) { if (c) { try { c.close(); } catch (e) { /* already closed */ } } }
  function stopMeter() {
    if (frame) cancelAnimationFrame(frame);
    frame = null;
    closeContext(meterContext); closeContext(mixContext);
    meterContext = mixContext = analyser = null;
    level.style.width = "0"; pillLevel.style.width = "0";
  }

  function startMeter(s) {
    if (!Context) return;
    meterContext = new Context();
    analyser = meterContext.createAnalyser();
    analyser.fftSize = 512;
    meterContext.createMediaStreamSource(s).connect(analyser);
    showLevel();
  }

  function tick() {
    var seconds = elapsedSeconds();
    clock.textContent = pillTime.textContent = clockText(seconds);
    if (seconds >= MAX_SECONDS) stop();
  }

  function showTake(file, seconds) {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = URL.createObjectURL(file);
    preview.src = previewUrl;
    done.hidden = false;
    say(kT("Recorded {time}. Play it back, or continue.", { time: clockText(seconds) }));
  }

  function releaseStreams() {
    streams.forEach(function (s) { s.getTracks().forEach(function (t) { t.stop(); }); });
    streams = [];
  }

  function finishTake() {
    releaseStreams();
    clearInterval(timer);
    stopMeter();
    var seconds = banked / 1000;
    var mime = (recorder && recorder.mimeType) || "audio/webm";
    var wasDiscarded = discarding;
    discarding = false;
    showIdle();
    tellWindow("idle");
    if (wasDiscarded) { chunks = []; say(kT("Recording discarded.")); return; }
    if (!chunks.length || seconds < 1) { say(kT("Nothing was recorded. Try again.")); return; }
    var file = new File(chunks, nameFor(extensionFor(mime)), { type: mime.split(";")[0], lastModified: Date.now() });
    file.kauliSeconds = seconds;                          // a browser recording has no length in its header, so the page keeps it
    chunks = [];
    if (window.kauliAddFiles) window.kauliAddFiles([file]);
    showTake(file, seconds);
    showIdle();                                           // the label now says "Record another"
    leaveRecorder();                                      // the take is in the list: back to the order form ...
    submitTake();                                         // ... and on to processing, as set up in the recorder window
  }

  // ---- the "saving" window: shown from the moment the take is stopped until it is in the list, never just a flash
  function showSaving() {
    if (!saving || !saving.showModal || saving.open) return;
    savingSince = Date.now();
    saving.showModal();
  }
  function hideSaving() {
    if (!saving || !saving.open) return;
    setTimeout(function () { if (saving.open) saving.close(); }, Math.max(0, 800 - (Date.now() - savingSince)));
  }
  function finish() {
    try { finishTake(); } finally { hideSaving(); }
  }
  if (saving) {
    var closeSaving = saving.querySelector("[data-saving-close]");
    if (closeSaving) closeSaving.addEventListener("click", function () { saving.close(); });
  }

  // ---- getting the sound: a tab's or screen's own audio (asked first, while the click still counts) and the microphone
  function captureSystem() {
    return media.getDisplayMedia({ video: true, audio: true }).then(function (s) {
      if (!s.getAudioTracks().length) {
        s.getTracks().forEach(function (t) { t.stop(); });
        throw new Error("no-system-sound");
      }
      return s;
    }, function (error) { error.kauliSystem = true; throw error; });      // a cancelled share is not a refused microphone
  }

  function captureMic() {
    var on = function (id) { var el = $(id); return !el || el.checked; };              // the advanced switches (all on by default)
    var wanted = { echoCancellation: on("adv-echo"), noiseSuppression: on("adv-noise"), autoGainControl: on("adv-gain") };
    if (deviceSelect.value) wanted.deviceId = { exact: deviceSelect.value };
    return media.getUserMedia({ audio: wanted }).then(function (s) { refreshDevices(); return s; });
  }

  function explain(error) {
    if (error && error.message === "no-system-sound") return kT("No sound was shared. Choose a tab and tick Share audio, or turn off System audio.");
    if (error && error.name === "NotAllowedError" && useSystem && !useMic) return kT("Sharing was cancelled. Try again and choose a tab to share.");
    return kT("We could not use your microphone. Allow it in your browser, then try again.");
  }

  function begin(sources) {
    streams = sources.filter(Boolean);
    var recordStream;
    if (streams.length > 1 && Context) {                  // both on: one recording with the two sounds mixed
      mixContext = new Context();
      var mixed = mixContext.createMediaStreamDestination();
      streams.forEach(function (s) { mixContext.createMediaStreamSource(new MediaStream(s.getAudioTracks())).connect(mixed); });
      recordStream = mixed.stream;
    } else {
      recordStream = new MediaStream(streams[0].getAudioTracks());
    }
    var type = TYPES.filter(function (t) { return MediaRecorder.isTypeSupported(t); })[0];
    recorder = type ? new MediaRecorder(recordStream, { mimeType: type }) : new MediaRecorder(recordStream);
    chunks = [];
    banked = 0;
    discarding = false;
    recorder.ondataavailable = function (e) { if (e.data && e.data.size) chunks.push(e.data); };
    recorder.onstop = finish;
    streams.forEach(function (s) {                        // "Stop sharing" in the browser ends the recording too
      s.getTracks().forEach(function (t) { t.addEventListener("ended", function () { stop(); }); });
    });
    recorder.start(1000);
    segmentStart = Date.now();
    timer = setInterval(tick, 250);
    startMeter(recordStream);
    done.hidden = true;
    button.setAttribute("aria-pressed", "true");
    button.classList.add("is-recording");
    label.textContent = kT("Stop");
    pauseButton.hidden = false;
    pauseButton.textContent = kT("Pause");
    clock.hidden = false;
    meter.hidden = false;
    clock.textContent = pillTime.textContent = "0:00";
    pill.hidden = false;
    tellWindow("recording");
  }

  function start() {
    if (!useMic && !useSystem) { say(kT("Turn on the microphone or system audio first.")); return; }
    say("");
    var system = useSystem && media.getDisplayMedia ? captureSystem() : Promise.resolve(null);
    system.then(function (sys) {
      var mic = useMic ? captureMic() : Promise.resolve(null);
      return mic.then(function (m) { return [sys, m]; }, function (error) {
        if (sys) sys.getTracks().forEach(function (t) { t.stop(); });
        throw error;
      });
    }).then(begin).catch(function (error) {
      say(explain(error));
      var refused = error && (error.name === "NotAllowedError" || error.name === "SecurityError") && !error.kauliSystem;
      if (refused) showPermission();                      // the browser is blocking the microphone: show how to allow it
    });
  }

  function stop() {
    if (!recorder || recorder.state === "inactive") return;
    banked = elapsedSeconds() * 1000;                    // count the stretch that is ending, then stop
    if (!discarding) showSaving();
    recorder.stop();
  }

  function discard() {
    if (!recorder || recorder.state === "inactive") return;
    discarding = true;
    stop();
  }

  function togglePause() {
    if (!recorder) return;
    if (recorder.state === "recording") {
      banked += Date.now() - segmentStart;
      recorder.pause();
      pauseButton.textContent = kT("Resume");
      pillPause.classList.add("is-paused");
      pillPause.setAttribute("aria-label", kT("Resume"));
      say(kT("Paused."));
    } else if (recorder.state === "paused") {
      segmentStart = Date.now();
      recorder.resume();
      pauseButton.textContent = kT("Pause");
      pillPause.classList.remove("is-paused");
      pillPause.setAttribute("aria-label", kT("Pause"));
      say("");
    }
  }

  button.addEventListener("click", function () {
    if (recorder && recorder.state !== "inactive") stop(); else start();
  });
  pauseButton.addEventListener("click", togglePause);
  pillPause.addEventListener("click", togglePause);
  $("pill-stop").addEventListener("click", stop);
  $("pill-discard").addEventListener("click", discard);
  $("rec-continue").addEventListener("click", function () {
    var next = $("wizard-next");
    if (next) next.click();
  });
  window.addEventListener("pagehide", function () { leaving = true; if (recorder && recorder.state !== "inactive") stop(); });
})();
