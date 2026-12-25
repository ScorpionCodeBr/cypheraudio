"use strict";
/* CypherAudio VOX — offline player. Vanilla JS, no dependencies, no network.
   Works from a local file: demo tones are generated with WebAudio, a chosen
   audio file plays from the device, and position/bookmarks stay in
   localStorage on this device only. */

var STRINGS = {
  pt: {
    skip: "Ir direto ao tocador",
    slogan: "conhecimento que ninguém pode calar",
    sister: "LIV guarda os livros; VOX fala — para você aprender ouvindo, mesmo sem internet.",
    badgeOffline: "Funciona sem internet", badgeNoAccount: "Sem conta",
    badgePosition: "Sua posição fica neste aparelho",
    bookmarkGroup: "Guardar o trecho",
    nowPlaying: "Tocando agora", speed: "Velocidade", bookmark: "Marcar ponto",
    sleep: "Temporizador", sleepOff: "Desligado", sleepMin: " min",
    sleepLabel: "Temporizador para dormir: pausa sozinho depois do tempo escolhido",
    sleepSet: "Temporizador ligado: vou pausar em ",
    sleepCancelled: "Temporizador desligado.",
    sleepLeft: "pausa em ",
    sleepPaused: function (left) { return "temporizador pausado · faltam " + left + " de escuta"; },
    sleepDone: "Temporizador: pausei para você descansar. Sua posição ficou guardada neste aparelho.",
    shortcuts: "Teclado: espaço toca/pausa · setas ← → voltam/avançam · setas ↑ ↓ mudam a velocidade.",
    openTitle: "Ouvir um arquivo seu",
    openText: "Escolha um áudio do aparelho. Ele fica no aparelho: nada é enviado, nenhuma conta é pedida, e funciona sem internet.",
    chooseAudio: "Escolher áudio", chooseTranscript: "Transcrição (.vtt, opcional)",
    demo: "Ouvir a demonstração", chapters: "Capítulos", bookmarks: "Pontos marcados",
    bookmarkEmpty: "Nenhum ponto marcado ainda. Toque em “Marcar ponto” para voltar a um trecho.",
    transcript: "Transcrição",
    transcriptHint: "Busque uma palavra e toque no trecho para ir direto àquele minuto.",
    footer: "VOX funciona offline e guarda sua posição só neste aparelho.",
    demoTitle: "Demonstração VOX", fileChapter: "Arquivo inteiro",
    play: "Tocar", pause: "Pausar", prev: "Capítulo anterior", next: "Próximo capítulo",
    back: "Voltar 15 segundos", forward: "Avançar 30 segundos",
    seek: "Posição na obra", speedLabel: "Velocidade de reprodução",
    bookmarkLabel: "Marcar este ponto", chapterWord: "Capítulo",
    searchLabel: "Buscar na transcrição", searchPlaceholder: "Buscar na transcrição…",
    audioLabel: "Escolher arquivo de áudio", transcriptLabel: "Escolher arquivo de transcrição",
    currentTime: "Tempo atual", totalTime: "Duração total",
    resumed: "Continuando de onde você parou: ",
    saved: "Ponto marcado em ", removed: "Ponto removido.",
    demoReady: "Demonstração pronta: toque no botão grande para ouvir os capítulos de tons.",
    demoPlaying: "Tocando a demonstração.",
    fileReady: "Arquivo pronto: ", transcriptReady: "Transcrição carregada com ",
    cuesWord: " trechos.", transcriptTooLarge: "Transcrição grande demais para este aparelho; escolha um arquivo menor.",
    pendingTranscript: " Ela será usada no próximo áudio que você escolher.", noCues: "Nenhum trecho encontrado para essa busca.",
    cuesFound: " trecho(s) encontrado(s). Toque para ir ao minuto.",
    cuesBounded: function (shown, total) { return "Mostrando os primeiros " + shown + " de " + total + " trechos — busque uma palavra para chegar ao resto."; },
    cuesBoundedFound: function (shown, total) { return "Mostrando os primeiros " + shown + " de " + total + " trechos encontrados — refine a busca para chegar ao resto."; },
    cuesWindow: function (from, to, total) { return "Mostrando os trechos " + from + "–" + to + " de " + total + " trechos — a lista acompanha o que você está ouvindo; busque uma palavra para chegar a qualquer trecho."; },
    noTranscript: "Sem transcrição para esta obra. Você pode escolher um arquivo .vtt acima.",
    ended: "Fim da obra. Obrigado por ouvir.",
    deleteBookmark: "Remover ponto marcado em ", goTo: "Ir para ",
    chapterOf: " de ",
    audioError: "Não consegui tocar esse arquivo. Escolha um áudio válido (MP3, Ogg, WAV, FLAC, M4A, AAC ou WebM).",
    cueBeyondEnd: "Esse trecho está em ", cueBeyondEndMid: ", depois do fim deste áudio (",
    cueBeyondEndEnd: "): não há áudio ali para tocar. A transcrição pode não combinar com este áudio — o VOX não inventa o pedaço que falta."
  },
  en: {
    skip: "Skip to the player",
    slogan: "knowledge no one can silence",
    sister: "LIV keeps the books; VOX speaks them — so you can learn by listening, even offline.",
    badgeOffline: "Works offline", badgeNoAccount: "No account",
    badgePosition: "Your position stays on this device",
    bookmarkGroup: "Keep this passage",
    nowPlaying: "Now playing", speed: "Speed", bookmark: "Bookmark",
    sleep: "Sleep timer", sleepOff: "Off", sleepMin: " min",
    sleepLabel: "Sleep timer: pauses by itself after the time you choose",
    sleepSet: "Sleep timer on: I will pause in ",
    sleepCancelled: "Sleep timer off.",
    sleepLeft: "pauses in ",
    sleepPaused: function (left) { return "timer paused · " + left + " of listening left"; },
    sleepDone: "Sleep timer: I paused so you can rest. Your position is saved on this device.",
    shortcuts: "Keyboard: space plays/pauses · ← → arrows skip · ↑ ↓ arrows change speed.",
    openTitle: "Listen to your own file",
    openText: "Pick an audio file from this device. It stays on the device: nothing is sent, no account is asked, and it works without internet.",
    chooseAudio: "Choose audio", chooseTranscript: "Transcript (.vtt, optional)",
    demo: "Play the demo", chapters: "Chapters", bookmarks: "Bookmarks",
    bookmarkEmpty: "No bookmarks yet. Tap “Bookmark” to return to a passage.",
    transcript: "Transcript",
    transcriptHint: "Search for a word and tap a passage to jump straight to that minute.",
    footer: "VOX works offline and keeps your position only on this device.",
    demoTitle: "VOX demo", fileChapter: "Whole file",
    play: "Play", pause: "Pause", prev: "Previous chapter", next: "Next chapter",
    back: "Back 15 seconds", forward: "Forward 30 seconds",
    seek: "Position in the work", speedLabel: "Playback speed",
    bookmarkLabel: "Bookmark this point", chapterWord: "Chapter",
    searchLabel: "Search the transcript", searchPlaceholder: "Search the transcript…",
    audioLabel: "Choose an audio file", transcriptLabel: "Choose a transcript file",
    currentTime: "Current time", totalTime: "Total duration",
    resumed: "Resuming where you left off: ",
    saved: "Bookmarked at ", removed: "Bookmark removed.",
    demoReady: "Demo ready: tap the big button to hear the tone chapters.",
    demoPlaying: "Playing the demo.",
    fileReady: "File ready: ", transcriptReady: "Transcript loaded with ",
    cuesWord: " passages.", transcriptTooLarge: "That transcript is too large for this device; choose a smaller file.",
    pendingTranscript: " It will be used with the next audio file you choose.", noCues: "No passage matches that search.",
    cuesFound: " passage(s) found. Tap to jump to that minute.",
    cuesBounded: function (shown, total) { return "Showing the first " + shown + " of " + total + " passages — search a word to reach the rest."; },
    cuesBoundedFound: function (shown, total) { return "Showing the first " + shown + " of " + total + " passages found — narrow the search to reach the rest."; },
    cuesWindow: function (from, to, total) { return "Showing passages " + from + "–" + to + " of " + total + " passages — the list follows what you are hearing; search a word to reach any passage."; },
    noTranscript: "No transcript for this work. You can choose a .vtt file above.",
    ended: "End of the work. Thanks for listening.",
    deleteBookmark: "Remove bookmark at ", goTo: "Go to ",
    chapterOf: " of ",
    audioError: "I could not play that file. Choose a valid audio file (MP3, Ogg, WAV, FLAC, M4A, AAC, or WebM).",
    cueBeyondEnd: "That passage is at ", cueBeyondEndMid: ", past the end of this audio (",
    cueBeyondEndEnd: "): there is no audio there to play. The transcript may not match this audio — VOX does not invent the missing piece."
  }
};

/* Demo work: gentle generated tones, one pitch per chapter, so anyone can
   try every control with no files at all. Nothing is downloaded. */
var DEMO_CHAPTERS = [
  { seconds: 45, freq: 220.00,
    pt: "Por que ouvir", en: "Why listen" },
  { seconds: 60, freq: 261.63,
    pt: "Conhecimento que viaja de aparelho em aparelho", en: "Knowledge that travels device to device" },
  { seconds: 60, freq: 329.63,
    pt: "Sem conta, sem servidor, sem pressa", en: "No account, no server, no hurry" },
  { seconds: 45, freq: 392.00,
    pt: "LIV guarda, VOX fala", en: "LIV keeps, VOX speaks" }
];
var DEMO_CUES = [
  { start: 0,   pt: "Bem-vindo ao VOX: conhecimento que ninguém pode calar.",
                 en: "Welcome to VOX: knowledge no one can silence." },
  { start: 15,  pt: "Ouvir é aprender enquanto a vida acontece: no ônibus, na cozinha, no trabalho.",
                 en: "Listening is learning while life happens: on the bus, in the kitchen, at work." },
  { start: 30,  pt: "Cada capítulo é um arquivo pequeno, que continua de onde parou.",
                 en: "Each chapter is a small file that resumes where it stopped." },
  { start: 45,  pt: "Uma obra pode passar de aparelho em aparelho, sem depender de um servidor.",
                 en: "A work can pass from device to device, without depending on a server." },
  { start: 75,  pt: "Quem guarda um capítulo ajuda outra pessoa a ouvir.",
                 en: "Whoever keeps a chapter helps someone else listen." },
  { start: 105, pt: "Nenhuma conta é pedida. Sua posição fica só neste aparelho.",
                 en: "No account is asked. Your position stays only on this device." },
  { start: 135, pt: "Busque uma palavra na transcrição e vá direto àquele minuto.",
                 en: "Search a word in the transcript and jump straight to that minute." },
  { start: 165, pt: "LIV guarda os livros. VOX fala. O conhecimento continua.",
                 en: "LIV keeps the books. VOX speaks. The knowledge goes on." }
];

/* Caps for untrusted local files and stored state: a cheap phone
   must not be asked to hold or render unbounded transcript DOM. */
var MAX_TRANSCRIPT_BYTES = 5 * 1024 * 1024;
var MAX_CUES = 5000;
/* Cycle 77: with no search running, a transcript longer than one
   window is drawn as a window around the passage being heard, not
   pinned to the opening passages forever. transcriptWindowStart is
   the first drawn passage; the window moves only when the heard
   passage leaves it. transcriptRendering guards the one redraw
   markCurrentCue may ask for: renderTranscript ends by marking, and
   that closing mark must never ask again. */
var transcriptWindowStart = 0;
var transcriptRendering = false;
/* Passages drawn at once; the search still sees them all, and the
   line above the list says the true total either way. The same
   ceiling as the shelf player's transcript: 5,000 buttons stood
   about a thousand phone screens tall, took seconds a keystroke
   on a cheap phone emulated at CPU 4x, and the playing-second
   marker walked every one of them several times a second. */
var TRANSCRIPT_CAP = 250;
var MAX_CUE_CHARS = 500;
var MAX_BOOKMARKS = 500;
var SPEED_OPTIONS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2, 2.5, 3];

function $(id) { return document.getElementById(id); }
var els = {};
["playBtn","seekBar","speedSelect","chapterList","transcriptList","transcriptSearch",
 "transcriptCount","audioFile","transcriptFile","demoBtn","bookmarkBtn","bookmarkList",
 "bookmarkEmpty","currentTime","totalTime","workTitle","chapterTitle","status",
 "langPt","langEn","prevChapterBtn","nextChapterBtn","backBtn","forwardBtn","audioEl",
 "sleepSelect","sleepLeft","chaptersCard"
].forEach(function (id) { els[id] = $(id); });

var state = {
  lang: "pt", mode: "demo", workId: "demo-vox", workTitle: "",
  chapters: [], cues: [], playing: false, speed: 1,
  demoPosition: 0, demoLastTick: 0, rafId: 0, seeking: false,
  audioCtx: null, osc: null, oscGain: null, oscFreq: 0,
  fileUrl: "", bookmarks: [], lastSave: 0,
  loaded: false, resumePending: false, applyingResume: false,
  sleepRemaining: null, sleepLastTick: 0, sleepTimerId: 0,
  mediaChapter: -1, mediaSecond: -1
};

function t(key) { return STRINGS[state.lang][key] || key; }
function fmt(sec) {
  if (!isFinite(sec) || sec < 0) sec = 0;
  sec = Math.floor(sec);
  var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  var mm = h > 0 && m < 10 ? "0" + m : String(m);
  var ss = s < 10 ? "0" + s : String(s);
  return (h > 0 ? h + ":" : "") + mm + ":" + ss;
}
function totalDuration() {
  if (state.mode === "file") {
    var d = els.audioEl.duration;
    return isFinite(d) ? d : 0;
  }
  return state.chapters.reduce(function (sum, c) { return sum + c.seconds; }, 0);
}
function chapterStarts() {
  var starts = [], at = 0;
  state.chapters.forEach(function (c) { starts.push(at); at += c.seconds; });
  return starts;
}
function chapterAt(position) {
  var starts = chapterStarts(), idx = 0;
  for (var i = 0; i < starts.length; i++) if (position >= starts[i]) idx = i;
  return idx;
}
function getPosition() {
  return state.mode === "file" ? (els.audioEl.currentTime || 0) : state.demoPosition;
}
function clampPosition(p) {
  var total = totalDuration();
  if (p < 0) p = 0;
  if (total > 0 && p > total) p = total;
  return p;
}

/* ---------- resume position + bookmarks (localStorage, per work) ---------- */
function resumeKey() { return "vox:resume:" + state.workId; }
function bookmarkKey() { return "vox:bookmarks:" + state.workId; }
function saveResume(force) {
  if (!state.loaded || state.resumePending || state.applyingResume) return;
  var now = Date.now();
  if (!force && now - state.lastSave < 2000) return;
  state.lastSave = now;
  try {
    localStorage.setItem(resumeKey(), JSON.stringify({
      position: getPosition(), speed: state.speed, updated: now
    }));
  } catch (e) { /* storage unavailable: playback still works */ }
}
function loadResume() {
  try {
    var raw = localStorage.getItem(resumeKey());
    return raw ? JSON.parse(raw) : null;
  } catch (e) { return null; }
}
function saveBookmarks() {
  try { localStorage.setItem(bookmarkKey(), JSON.stringify(state.bookmarks)); }
  catch (e) { /* ignore */ }
}
function loadBookmarks() {
  try {
    var raw = localStorage.getItem(bookmarkKey());
    var parsed = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(parsed)) parsed = [];
    /* Stored state is untrusted: keep only finite, sane positions. */
    state.bookmarks = parsed.filter(function (b) {
      return typeof b === "number" && Number.isFinite(b) && b >= 0;
    }).slice(0, MAX_BOOKMARKS);
  } catch (e) { state.bookmarks = []; }
}

/* ---------- demo tone engine (WebAudio oscillator) ---------- */
function ensureAudioCtx() {
  if (!state.audioCtx) {
    var Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return null;
    state.audioCtx = new Ctx();
    state.oscGain = state.audioCtx.createGain();
    state.oscGain.gain.value = 0;
    state.oscGain.connect(state.audioCtx.destination);
  }
  if (state.audioCtx.state === "suspended") state.audioCtx.resume();
  return state.audioCtx;
}
function startTone(freq) {
  var ctx = ensureAudioCtx();
  if (!ctx) return;
  stopTone(true);
  var osc = ctx.createOscillator();
  osc.type = "sine";
  osc.frequency.value = freq;
  var harm = ctx.createOscillator();
  harm.type = "triangle";
  harm.frequency.value = freq * 2;
  var harmGain = ctx.createGain();
  harmGain.gain.value = 0.25;
  osc.connect(state.oscGain);
  harm.connect(harmGain);
  harmGain.connect(state.oscGain);
  osc.start(); harm.start();
  state.osc = { osc: osc, harm: harm };
  state.oscFreq = freq;
  var now = ctx.currentTime;
  state.oscGain.gain.cancelScheduledValues(now);
  state.oscGain.gain.setTargetAtTime(0.07, now, 0.08);
}
function stopTone(immediate) {
  if (!state.osc || !state.audioCtx) { state.osc = null; return; }
  var ctx = state.audioCtx, pair = state.osc;
  state.osc = null; state.oscFreq = 0;
  var now = ctx.currentTime;
  state.oscGain.gain.cancelScheduledValues(now);
  state.oscGain.gain.setTargetAtTime(0, now, immediate ? 0.01 : 0.06);
  window.setTimeout(function () {
    try { pair.osc.stop(); } catch (e) {}
    try { pair.harm.stop(); } catch (e) {}
  }, immediate ? 60 : 250);
}
function syncToneToChapter() {
  if (state.mode !== "demo" || !state.playing) return;
  var ch = state.chapters[chapterAt(state.demoPosition)];
  if (ch && ch.freq !== state.oscFreq) startTone(ch.freq);
}
function demoTick(nowMs) {
  if (!state.playing || state.mode !== "demo") return;
  var dt = Math.min(0.25, (nowMs - state.demoLastTick) / 1000 || 0);
  state.demoLastTick = nowMs;
  state.demoPosition = clampPosition(state.demoPosition + dt * state.speed);
  syncToneToChapter();
  renderProgress();
  saveResume(false);
  if (state.demoPosition >= totalDuration() && totalDuration() > 0) {
    pause(); setStatus(t("ended")); return;
  }
  state.rafId = window.requestAnimationFrame(demoTick);
}

/* ---------- transport ---------- */
function play() {
  if (getPosition() >= totalDuration() && totalDuration() > 0) setPosition(0);
  state.playing = true;
  if (state.mode === "file") {
    els.audioEl.playbackRate = state.speed;
    var p = els.audioEl.play();
    if (p && p.catch) p.catch(function () {
      state.playing = false; renderPlay(); setStatus(t("audioError"));
    });
  } else {
    var ch = state.chapters[chapterAt(state.demoPosition)];
    if (ch) startTone(ch.freq);
    state.demoLastTick = performance.now();
    cancelAnimationFrame(state.rafId);
    state.rafId = window.requestAnimationFrame(demoTick);
  }
  renderPlay();
}
function pause() {
  state.playing = false;
  if (state.mode === "file") els.audioEl.pause();
  else { stopTone(false); cancelAnimationFrame(state.rafId); }
  saveResume(true);
  renderPlay();
}
function togglePlay() { state.playing ? pause() : play(); }
function setPosition(p) {
  p = clampPosition(p);
  if (state.mode === "file") {
    try { els.audioEl.currentTime = p; } catch (e) {}
  } else {
    state.demoPosition = p;
    syncToneToChapter();
  }
  renderProgress();
  saveResume(true);
}
function skip(delta) { setPosition(getPosition() + delta); }
function goChapter(idx) {
  var starts = chapterStarts();
  if (idx < 0) idx = 0;
  if (idx >= starts.length) idx = starts.length - 1;
  if (starts.length) setPosition(starts[idx] + 0.01);
}
function setSpeed(v) {
  state.speed = v;
  els.speedSelect.value = String(v);
  if (state.mode === "file") els.audioEl.playbackRate = v;
  saveResume(true);
}
function setStatus(msg) { els.status.textContent = msg || ""; }

/* ---------- lock-screen / headset controls (Media Session) ----------
   On a cheap Android the phone stays in a pocket while hands work:
   the system notification and lock screen show the work and chapter,
   and play/pause, seek and chapter jumps work without unlocking.
   Everything is guarded: a browser without Media Session (or one
   that rejects an action name) simply keeps the in-page controls. */
function mediaSession() {
  try {
    return ("mediaSession" in navigator &&
            typeof MediaMetadata !== "undefined")
      ? navigator.mediaSession : null;
  } catch (e) { return null; }
}
function updateMediaMetadata() {
  var ms = mediaSession();
  if (!ms) return;
  var idx = chapterAt(getPosition()), ch = state.chapters[idx];
  state.mediaChapter = idx;
  var album = (ch && hasChapters())
    ? t("chapterWord") + " " + (idx + 1) + t("chapterOf") +
      state.chapters.length + " — " + chapterTitle(ch)
    : "CypherAudio VOX";
  var meta = {
    title: els.workTitle.textContent || t("demoTitle"),
    artist: "CypherAudio VOX",
    album: album
  };
  /* Artwork paths only exist when served; the single-file player
     (file:) must not point at files that are not there. */
  if (window.location.protocol !== "file:") {
    meta.artwork = [
      { src: "icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "icon-512.png", sizes: "512x512", type: "image/png" }
    ];
  }
  try { ms.metadata = new MediaMetadata(meta); } catch (e) {}
}
function updateMediaPosition(force) {
  var ms = mediaSession();
  if (!ms || typeof ms.setPositionState !== "function") return;
  var total = totalDuration(), pos = getPosition();
  if (!(total > 0) || !isFinite(pos)) return;
  var second = Math.floor(pos);
  if (!force && second === state.mediaSecond) return;
  state.mediaSecond = second;
  try {
    ms.setPositionState({
      duration: total,
      playbackRate: state.speed,
      position: Math.min(Math.max(pos, 0), total)
    });
  } catch (e) {}
}
function syncMediaPlaybackState() {
  var ms = mediaSession();
  if (!ms) return;
  try { ms.playbackState = state.playing ? "playing" : "paused"; }
  catch (e) {}
  updateMediaPosition(true);
}
function initMediaSession() {
  var ms = mediaSession();
  if (!ms || typeof ms.setActionHandler !== "function") return;
  function on(action, handler) {
    try { ms.setActionHandler(action, handler); } catch (e) {}
  }
  on("play", function () { play(); });
  on("pause", function () { pause(); });
  /* Stop keeps the place: pause() saves the resume position, and
     zeroing after it overwrote that save with 0:00. */
  on("stop", function () { pause(); });
  on("seekbackward", function (details) {
    skip(-((details && details.seekOffset) || 15));
  });
  on("seekforward", function (details) {
    skip((details && details.seekOffset) || 30);
  });
  on("seekto", function (details) {
    if (details && isFinite(details.seekTime)) setPosition(details.seekTime);
  });
  on("previoustrack", function () {
    var starts = chapterStarts(), pos = getPosition(), idx = chapterAt(pos);
    if (pos - starts[idx] > 3) goChapter(idx); else goChapter(idx - 1);
  });
  on("nexttrack", function () { goChapter(chapterAt(getPosition()) + 1); });
  updateMediaMetadata();
  syncMediaPlaybackState();
}

/* ---------- sleep timer ----------
   Counts only while something is playing: pausing by hand freezes the
   countdown instead of letting it expire into silence, and resuming
   continues it. At zero the player pauses and the resume position is
   saved by pause(), so tomorrow starts where tonight stopped. The
   timer is session-only and never persisted across a reload. */
function renderSleep() {
  /* Frozen is named frozen, as in the shelf player: the countdown
     only runs while audio plays. */
  els.sleepLeft.textContent = state.sleepRemaining === null ? ""
    : !state.playing ? t("sleepPaused")(fmt(Math.ceil(state.sleepRemaining)))
    : t("sleepLeft") + fmt(Math.ceil(state.sleepRemaining));
}
function disarmSleep() {
  state.sleepRemaining = null;
  if (state.sleepTimerId) window.clearInterval(state.sleepTimerId);
  state.sleepTimerId = 0;
  els.sleepSelect.value = "0";
  renderSleep();
}
function sleepTick() {
  var now = Date.now();
  if (state.playing && state.sleepRemaining !== null) {
    state.sleepRemaining -= (now - state.sleepLastTick) / 1000;
  }
  state.sleepLastTick = now;
  if (state.sleepRemaining !== null && state.sleepRemaining <= 0) {
    disarmSleep();
    pause();
    setStatus(t("sleepDone"));
    return;
  }
  renderSleep();
}
function armSleep(minutes) {
  if (!isFinite(minutes) || minutes <= 0) {
    var wasArmed = state.sleepRemaining !== null;
    disarmSleep();
    if (wasArmed) setStatus(t("sleepCancelled"));
    return;
  }
  state.sleepRemaining = minutes * 60;
  state.sleepLastTick = Date.now();
  if (!state.sleepTimerId) {
    state.sleepTimerId = window.setInterval(sleepTick, 500);
  }
  renderSleep();
  setStatus(t("sleepSet") + fmt(state.sleepRemaining) + ".");
}

/* ---------- rendering ---------- */
function renderPlay() {
  els.playBtn.innerHTML = state.playing ? "&#10074;&#10074;" : "&#9654;";
  els.playBtn.setAttribute("aria-label", state.playing ? t("pause") : t("play"));
  els.playBtn.setAttribute("aria-pressed", state.playing ? "true" : "false");
  document.body.classList.toggle("playing", state.playing);
  syncMediaPlaybackState();
}
function renderProgress() {
  var pos = getPosition(), total = totalDuration();
  /* While a finger drags the bar, the clock it is pointing at is
     the drag's, not the still-playing second: timeupdate kept
     repainting the old place over it. */
  if (!state.seeking) {
    els.currentTime.textContent = fmt(pos);
    els.currentTime.setAttribute("aria-label", t("currentTime") + ": " + fmt(pos));
    els.seekBar.setAttribute("aria-valuetext", fmt(pos) + " / " + fmt(total));
  }
  els.totalTime.textContent = fmt(total);
  els.totalTime.setAttribute("aria-label", t("totalTime") + ": " + fmt(total));
  if (!state.seeking && total > 0) {
    els.seekBar.value = String(Math.round((pos / total) * 1000));
  }
  var idx = chapterAt(pos), ch = state.chapters[idx];
  els.chapterTitle.textContent = (ch && hasChapters())
    ? t("chapterWord") + " " + (idx + 1) +
      t("chapterOf") + state.chapters.length + " — " + chapterTitle(ch)
    : "";
  var items = els.chapterList.children;
  for (var i = 0; i < items.length; i++) {
    var btn = items[i].firstChild;
    if (btn) {
      btn.classList.toggle("is-current", i === idx);
      if (i === idx) btn.setAttribute("aria-current", "true");
      else btn.removeAttribute("aria-current");
    }
  }
  markCurrentCue(pos);
  if (idx !== state.mediaChapter) updateMediaMetadata();
  updateMediaPosition(false);
}
/* Chapters only when the work has them. The demo really has four;
   the person's own file carries no chapter metadata here, so it
   used to meet a "Capítulos" section with one fake row, "Capítulo
   1 de 1 — Arquivo inteiro", and a next-chapter button that did
   nothing at all. A whole file is a whole file: no section, no
   dead buttons, no invented chapter on the lock screen either. */
function hasChapters() { return state.chapters.length > 1; }
function chapterTitle(ch) {
  if (state.mode === "demo") return ch[state.lang] || ch.pt;
  return t("fileChapter");
}
function renderChapters() {
  els.chapterList.innerHTML = "";
  var show = hasChapters();
  if (els.chaptersCard) els.chaptersCard.hidden = !show;
  els.prevChapterBtn.hidden = !show;
  els.nextChapterBtn.hidden = !show;
  if (!show) { renderProgress(); return; }
  var starts = chapterStarts();
  state.chapters.forEach(function (ch, i) {
    var li = document.createElement("li");
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chapter-btn";
    btn.setAttribute("aria-label", t("chapterWord") + " " + (i + 1) + ": " +
      chapterTitle(ch) + ", " + fmt(ch.seconds));
    btn.innerHTML = "";
    var num = document.createElement("span"); num.className = "num"; num.textContent = String(i + 1);
    var title = document.createElement("span"); title.className = "title"; title.textContent = chapterTitle(ch);
    var dur = document.createElement("span"); dur.className = "dur"; dur.textContent = fmt(ch.seconds);
    btn.appendChild(num); btn.appendChild(title); btn.appendChild(dur);
    btn.addEventListener("click", function () { goChapter(i); if (!state.playing) play(); });
    li.appendChild(btn);
    els.chapterList.appendChild(li);
    void starts;
  });
  renderProgress();
}
function renderBookmarks() {
  els.bookmarkList.innerHTML = "";
  els.bookmarkEmpty.style.display = state.bookmarks.length ? "none" : "";
  state.bookmarks.slice().sort(function (a, b) { return a - b; }).forEach(function (pos) {
    var li = document.createElement("li");
    li.className = "bookmark-row";
    var jump = document.createElement("button");
    jump.type = "button"; jump.className = "bookmark-jump";
    jump.setAttribute("aria-label", t("goTo") + fmt(pos));
    var star = document.createElement("span"); star.textContent = "★";
    var label = document.createElement("span"); label.textContent = fmt(pos);
    jump.appendChild(star); jump.appendChild(label);
    jump.addEventListener("click", function () { setPosition(pos); if (!state.playing) play(); });
    var del = document.createElement("button");
    del.type = "button"; del.className = "bookmark-del"; del.textContent = "×";
    del.setAttribute("aria-label", t("deleteBookmark") + fmt(pos));
    del.addEventListener("click", function () {
      state.bookmarks = state.bookmarks.filter(function (b) { return b !== pos; });
      saveBookmarks(); renderBookmarks(); setStatus(t("removed"));
    });
    li.appendChild(jump); li.appendChild(del);
    els.bookmarkList.appendChild(li);
  });
}
function cueText(cue) {
  if (cue.pt || cue.en) return cue[state.lang] || cue.pt || cue.en;
  return cue.text || "";
}
function escapeHtml(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}
function foldText(s) {
  /* Portuguese search must not demand accents: "onibus" finds "ônibus",
     exactly as the transcript search already behaves. */
  return s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}
function renderTranscript() {
  var query = foldText(els.transcriptSearch.value.trim());
  els.transcriptList.innerHTML = "";
  if (!state.cues.length) {
    transcriptWindowStart = 0;
    els.transcriptCount.textContent = t("noTranscript");
    return;
  }
  var total = state.cues.length;
  /* No search and more passages than one window: draw the window
     around the passage being heard (cycle 77). The window stays
     where it is while the heard passage is inside it; when the
     heard passage leaves it, the window re-centres with the heard
     passage about 60 passages in. With a search, the first matches
     are drawn exactly as before. */
  var windowed = !query && total > TRANSCRIPT_CAP;
  var winStart = 0, winEnd = total;
  if (windowed) {
    /* The passage being heard: the last one whose start the
       position has reached, or -1 before the first passage. */
    var heard = -1, heardPos = getPosition();
    state.cues.forEach(function (cue, i) {
      if (heardPos >= cue.start) heard = i;
    });
    if (heard < transcriptWindowStart ||
        heard >= transcriptWindowStart + TRANSCRIPT_CAP) {
      transcriptWindowStart = heard < 0 ? 0
        : Math.min(Math.max(heard - 60, 0), total - TRANSCRIPT_CAP);
    }
    winStart = transcriptWindowStart;
    winEnd = Math.min(winStart + TRANSCRIPT_CAP, total);
  } else if (!query) {
    transcriptWindowStart = 0;
  }
  var matched = 0;
  transcriptRendering = true;
  state.cues.forEach(function (cue, i) {
    var text = cueText(cue);
    if (query) {
      if (foldText(text).indexOf(query) === -1) return;
      matched++;
      /* Counted, never lost: past the ceiling a passage is not
         drawn, but it stays in the true total and in every search. */
      if (matched > TRANSCRIPT_CAP) return;
    } else if (i < winStart || i >= winEnd) {
      return;
    }
    var li = document.createElement("li");
    var btn = document.createElement("button");
    btn.type = "button"; btn.className = "cue"; btn.dataset.cueIndex = String(i);
    btn.setAttribute("aria-label", t("goTo") + fmt(cue.start) + " — " + text);
    var at = document.createElement("span"); at.className = "at"; at.textContent = fmt(cue.start);
    var body = document.createElement("span");
    if (query) {
      var folded = foldText(text), atIdx = folded.indexOf(query);
      if (atIdx !== -1 && folded.length === text.length) {
        body.innerHTML = escapeHtml(text.slice(0, atIdx)) + "<mark>" +
          escapeHtml(text.slice(atIdx, atIdx + query.length)) + "</mark>" +
          escapeHtml(text.slice(atIdx + query.length));
      } else {
        body.textContent = text;
      }
    } else {
      body.textContent = text;
    }
    btn.appendChild(at); btn.appendChild(body);
    btn.addEventListener("click", function () {
      /* A passage past the real end (a longer edition, a wrong
         file) used to clamp to the last instant in silence, as if
         that were the passage. Say where it claims to be and where
         the audio ends, and move nothing. */
      var total = totalDuration();
      if (total > 0 && cue.start >= total) {
        els.transcriptCount.textContent = t("cueBeyondEnd") + fmt(cue.start) +
          t("cueBeyondEndMid") + fmt(total) + t("cueBeyondEndEnd");
        return;
      }
      setPosition(cue.start + 0.01);
      if (!state.playing) play();
    });
    li.appendChild(btn);
    els.transcriptList.appendChild(li);
  });
  els.transcriptCount.textContent = windowed
    ? t("cuesWindow")(winStart + 1, winEnd, total)
    : matched > TRANSCRIPT_CAP
      ? t(query ? "cuesBoundedFound" : "cuesBounded")(TRANSCRIPT_CAP, matched)
      : query ? (matched ? matched + t("cuesFound") : t("noCues")) : "";
  markCurrentCue(getPosition());
  transcriptRendering = false;
}
function markCurrentCue(pos) {
  var current = -1;
  state.cues.forEach(function (cue, i) { if (pos >= cue.start) current = i; });
  /* The heard passage left the drawn window: redraw once around
     it. renderTranscript ends by calling this again, but by then
     the heard passage is inside the new window (and the rendering
     guard is up), so this cannot loop. A running search keeps its
     own first-matches list, exactly as before. */
  if (!transcriptRendering && current >= 0 &&
      state.cues.length > TRANSCRIPT_CAP &&
      !foldText(els.transcriptSearch.value.trim()) &&
      (current < transcriptWindowStart ||
       current >= transcriptWindowStart + TRANSCRIPT_CAP)) {
    renderTranscript();
    return;
  }
  var nodes = els.transcriptList.querySelectorAll(".cue");
  nodes.forEach(function (node) {
    var isCurrent = Number(node.dataset.cueIndex) === current;
    node.classList.toggle("is-current", isCurrent);
    if (isCurrent) node.setAttribute("aria-current", "true");
    else node.removeAttribute("aria-current");
  });
}

/* ---------- transcript parsing (WebVTT / SRT, local file only) ---------- */
function parseTimestamp(s) {
  var parts = s.trim().replace(",", ".").split(":");
  var sec = 0;
  parts.forEach(function (p) { sec = sec * 60 + parseFloat(p || "0"); });
  return isFinite(sec) ? sec : 0;
}
function parseTranscript(text) {
  var cues = [], blocks = text.replace(/\r\n/g, "\n").split(/\n\n+/);
  blocks.forEach(function (block) {
    var lines = block.split("\n").filter(function (l) { return l.trim() !== ""; });
    var timeIdx = -1;
    for (var i = 0; i < lines.length; i++) {
      if (lines[i].indexOf("-->") !== -1) { timeIdx = i; break; }
    }
    if (timeIdx === -1) return;
    var range = lines[timeIdx].split("-->");
    var start = parseTimestamp(range[0]);
    var end = range[1] ? parseTimestamp(range[1].trim().split(/\s+/)[0]) : start;
    var joined = lines.slice(timeIdx + 1).join(" ");
    /* No tag can start past the last ">"; without this bound a cue
       of repeated "<" rescans itself from every opener. */
    var cut = joined.lastIndexOf(">") + 1;
    var body = (cut ? joined.slice(0, cut).replace(/<[^>]*>/g, "")
      + joined.slice(cut) : joined).trim();
    if (body && Number.isFinite(start)) {
      cues.push({ start: start, end: end, text: body.slice(0, MAX_CUE_CHARS) });
    }
  });
  return cues.sort(function (a, b) { return a.start - b.start; })
    .slice(0, MAX_CUES);
}

/* ---------- loading works ---------- */
function applyResume() {
  state.applyingResume = true;
  var saved = loadResume();
  if (!saved || typeof saved !== "object") saved = null;
  if (saved && typeof saved.speed === "number" && Number.isFinite(saved.speed)) {
    /* Clamp poisoned stored speed to the offered options. */
    var clamp = Math.min(3, Math.max(0.5, saved.speed));
    var options = SPEED_OPTIONS, nearest = options[0];
    options.forEach(function (o) {
      if (Math.abs(o - clamp) < Math.abs(nearest - clamp)) nearest = o;
    });
    setSpeed(nearest);
  }
  var resumed = false;
  if (saved && Number.isFinite(saved.position) &&
      saved.position > 5 && saved.position < totalDuration() - 2) {
    setPosition(saved.position);
    setStatus(t("resumed") + fmt(saved.position) + ".");
    resumed = true;
  } else {
    setPosition(0);
  }
  state.applyingResume = false;
  state.resumePending = false;
  saveResume(true);
  return resumed;
}
function loadDemo(announce) {
  pause();
  state.mode = "demo";
  state.workId = "demo-vox";
  state.chapters = DEMO_CHAPTERS.slice();
  state.cues = DEMO_CUES.slice();
  els.workTitle.textContent = t("demoTitle");
  state.mediaChapter = -1;
  updateMediaMetadata();
  loadBookmarks();
  renderChapters(); renderBookmarks(); renderTranscript();
  state.loaded = true;
  var resumed = applyResume();
  if (announce && !resumed) setStatus(t("demoReady"));
  renderProgress();
  return resumed;
}
function fileWorkId(file) {
  return "file:" + file.name + ":" + file.size + ":" + (file.lastModified || 0);
}
function loadAudioFile(file) {
  if (!file) return;
  pause();
  if (state.fileUrl) URL.revokeObjectURL(state.fileUrl);
  state.mode = "file";
  state.workId = fileWorkId(file);
  state.fileUrl = URL.createObjectURL(file);
  state.chapters = [{ seconds: 0 }];
  if (state.cues === DEMO_CUES || state.workId === "demo-vox") state.cues = [];
  state.cues = state.pendingCues || [];
  state.pendingCues = null;
  els.workTitle.textContent = file.name.replace(/\.[^.]+$/, "");
  state.mediaChapter = -1;
  updateMediaMetadata();
  state.loaded = true;
  state.resumePending = true;
  els.audioEl.src = state.fileUrl;
  loadBookmarks();
  renderChapters(); renderBookmarks(); renderTranscript();
  setStatus(t("fileReady") + file.name + ".");
}
els.audioEl.addEventListener("loadedmetadata", function () {
  if (state.mode !== "file") return;
  state.chapters = [{ seconds: els.audioEl.duration || 0 }];
  renderChapters();
  applyResume();
  renderProgress();
});
els.audioEl.addEventListener("timeupdate", function () {
  if (state.mode !== "file") return;
  renderProgress();
  saveResume(false);
});
els.audioEl.addEventListener("error", function () {
  if (state.mode !== "file") return;
  state.playing = false; renderPlay(); setStatus(t("audioError"));
});
els.audioEl.addEventListener("ended", function () {
  state.playing = false; renderPlay(); setStatus(t("ended")); saveResume(true);
});

/* ---------- language ---------- */
function applyLanguage(lang) {
  state.lang = lang === "en" ? "en" : "pt";
  document.documentElement.lang = state.lang === "en" ? "en" : "pt-BR";
  document.querySelectorAll("[data-i18n]").forEach(function (node) {
    node.textContent = t(node.getAttribute("data-i18n"));
  });
  els.langPt.classList.toggle("is-active", state.lang === "pt");
  els.langEn.classList.toggle("is-active", state.lang === "en");
  els.langPt.setAttribute("aria-pressed", state.lang === "pt" ? "true" : "false");
  els.langEn.setAttribute("aria-pressed", state.lang === "en" ? "true" : "false");
  els.seekBar.setAttribute("aria-label", t("seek"));
  els.speedSelect.setAttribute("aria-label", t("speedLabel"));
  els.bookmarkBtn.setAttribute("aria-label", t("bookmarkLabel"));
  els.prevChapterBtn.setAttribute("aria-label", t("prev"));
  els.nextChapterBtn.setAttribute("aria-label", t("next"));
  els.backBtn.setAttribute("aria-label", t("back"));
  els.forwardBtn.setAttribute("aria-label", t("forward"));
  els.transcriptSearch.setAttribute("aria-label", t("searchLabel"));
  els.transcriptSearch.placeholder = t("searchPlaceholder");
  els.sleepSelect.setAttribute("aria-label", t("sleepLabel"));
  Array.prototype.forEach.call(els.sleepSelect.options || [], function (opt) {
    opt.textContent = opt.value === "0" ? t("sleepOff") : opt.value + t("sleepMin");
  });
  renderSleep();
  els.audioFile.setAttribute("aria-label", t("audioLabel"));
  els.transcriptFile.setAttribute("aria-label", t("transcriptLabel"));
  if (state.mode === "demo") els.workTitle.textContent = t("demoTitle");
  try { localStorage.setItem("vox:lang", state.lang); } catch (e) {}
  renderPlay(); renderChapters(); renderBookmarks(); renderTranscript();
  updateMediaMetadata();
}

/* ---------- events ---------- */
els.playBtn.addEventListener("click", togglePlay);
els.backBtn.addEventListener("click", function () { skip(-15); });
els.forwardBtn.addEventListener("click", function () { skip(30); });
els.prevChapterBtn.addEventListener("click", function () {
  var starts = chapterStarts(), pos = getPosition(), idx = chapterAt(pos);
  if (pos - starts[idx] > 3) goChapter(idx); else goChapter(idx - 1);
});
els.nextChapterBtn.addEventListener("click", function () {
  goChapter(chapterAt(getPosition()) + 1);
});
els.speedSelect.addEventListener("change", function () {
  setSpeed(parseFloat(els.speedSelect.value) || 1);
});
els.sleepSelect.addEventListener("change", function () {
  armSleep(parseFloat(els.sleepSelect.value) || 0);
});
els.seekBar.addEventListener("input", function () {
  state.seeking = true;
  var total = totalDuration();
  if (total > 0) els.currentTime.textContent = fmt((Number(els.seekBar.value) / 1000) * total);
});
els.seekBar.addEventListener("change", function () {
  var total = totalDuration();
  state.seeking = false;
  if (total > 0) setPosition((Number(els.seekBar.value) / 1000) * total);
});
els.bookmarkBtn.addEventListener("click", function () {
  var pos = Math.round(getPosition() * 10) / 10;
  if (state.bookmarks.indexOf(pos) === -1 &&
      state.bookmarks.length < MAX_BOOKMARKS) state.bookmarks.push(pos);
  saveBookmarks(); renderBookmarks();
  setStatus(t("saved") + fmt(pos) + ".");
});
var transcriptSearchTimer = null;
els.transcriptSearch.addEventListener("input", function () {
  clearTimeout(transcriptSearchTimer);
  /* The same 150ms pause as the shelf player's searches: a common
     word in a long transcript redrew its passages per keystroke.
     The field as it stands is what fires, so no keystroke is lost,
     and clearing answers at once. */
  if (!els.transcriptSearch.value) renderTranscript();
  else transcriptSearchTimer = setTimeout(renderTranscript, 150);
});
els.audioFile.addEventListener("change", function () {
  loadAudioFile(els.audioFile.files && els.audioFile.files[0]);
  els.audioFile.value = "";
});
els.transcriptFile.addEventListener("change", function () {
  var file = els.transcriptFile.files && els.transcriptFile.files[0];
  if (!file) return;
  if (file.size > MAX_TRANSCRIPT_BYTES) {
    els.transcriptFile.value = "";
    setStatus(t("transcriptTooLarge"));
    return;
  }
  var reader = new FileReader();
  reader.onload = function () {
    var cues = parseTranscript(String(reader.result || ""));
    if (state.mode === "file") state.cues = cues; else state.pendingCues = cues;
    if (state.mode === "file") renderTranscript();
    setStatus(t("transcriptReady") + cues.length + t("cuesWord") +
      (state.mode === "file" ? "" : t("pendingTranscript")));
  };
  reader.readAsText(file);
  els.transcriptFile.value = "";
});
els.demoBtn.addEventListener("click", function () {
  var resumed = loadDemo(false);
  play();
  if (!resumed) setStatus(t("demoPlaying"));
});
els.langPt.addEventListener("click", function () { applyLanguage("pt"); });
els.langEn.addEventListener("click", function () { applyLanguage("en"); });
document.addEventListener("keydown", function (event) {
  var target = event.target;
  var tag = target && target.tagName ? target.tagName.toLowerCase() : "";
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  if (tag === "input" || tag === "select" || tag === "textarea") return;
  if (event.key === " " && tag !== "button" && tag !== "a") {
    event.preventDefault(); togglePlay();
  } else if (event.key === "ArrowLeft") {
    event.preventDefault(); skip(event.shiftKey ? -30 : -10);
  } else if (event.key === "ArrowRight") {
    event.preventDefault(); skip(event.shiftKey ? 30 : 10);
  } else if (event.key === "ArrowUp" || event.key === "ArrowDown") {
    event.preventDefault();
    var options = SPEED_OPTIONS;
    var i = options.indexOf(state.speed);
    i = event.key === "ArrowUp" ? Math.min(options.length - 1, i + 1) : Math.max(0, i - 1);
    setSpeed(options[i]);
  }
});
window.addEventListener("beforeunload", function () { saveResume(true); });
document.addEventListener("visibilitychange", function () {
  if (document.hidden) saveResume(true);
});

/* Installable/offline when served over the web; skipped for local files,
   where the five files already sit on the device. */
if ("serviceWorker" in navigator && window.location.protocol !== "file:") {
  window.addEventListener("load", function () {
    navigator.serviceWorker.register("sw.js").catch(function () {});
  });
}

/* ---------- start ---------- */
var savedLang = "pt";
try { savedLang = localStorage.getItem("vox:lang") || "pt"; } catch (e) {}
state.lang = savedLang === "en" ? "en" : "pt";
loadDemo(false);
applyLanguage(state.lang);
initMediaSession();
if (!els.status.textContent) setStatus(t("demoReady"));
