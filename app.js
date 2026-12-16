"use strict";
/* VOX shelf player: play happens inside this page. No external requests
   beyond this site's own shelf.json and audio files. */
const STR = {
  pt: {
    eyebrow: "Prateleira livre de música",
    slogan: "conhecimento que ninguém pode calar",
    lede: "A LIV guarda os livros. O VOX fala — e agora também toca. Aperte o play e ouça aqui mesmo, nesta página: sem baixar arquivo, sem abrir outro aplicativo, sem conta.",
    heroNote: "Cada gravação desta prateleira é domínio público pleno ou CC0 — sem direito de intérprete nem de orquestra —, com fonte e licença mostradas na própria faixa.",
    shelf: "Na prateleira",
    howTitle: "Guardar e passar adiante, sem servidor",
    how1t: "Ouça aqui",
    how1: "O play toca dentro desta página. Pausa, progresso, velocidade e capítulos ficam no tocador abaixo.",
    how2t: "Guarde no aparelho",
    how2: "Baixe a faixa que quiser guardar. O arquivo é seu, livre, e o código de verificação (hash) está em cada card.",
    how3t: "Passe de aparelho em aparelho",
    how3: "Com o VOX instalado, obras viajam em pacotes verificados de um aparelho para outro — sem conta, sem servidor no meio, mesmo sem internet.",
    footer: "LIV guarda, VOX fala. Nenhuma conta, nenhum rastreio: esta página não chama nenhum serviço de fora.",
    choose: "Escolha uma música na prateleira",
    speed: "Velocidade",
    download: "Baixar",
    listen: "Ouvir aqui",
    pause: "Pausar",
    play: "Tocar",
    count: (n, mins) => n + " músicas livres · " + mins + " min no total",
    loadError: "Não consegui carregar a prateleira agora. Confira a conexão e recarregue a página.",
    by: "com",
    license: "Licença da gravação",
    source: "fonte",
    hash: "verificação",
    prev: "Faixa anterior",
    next: "Próxima faixa",
    seek: "Posição na música",
  },
  en: {
    eyebrow: "A free music shelf",
    slogan: "knowledge no one can silence",
    lede: "LIV keeps the books. VOX speaks — and now it plays, too. Press play and listen right here, on this page: no file to download, no other app to open, no account.",
    heroNote: "Every recording on this shelf is full public domain or CC0 — no performer or orchestra rights — with its source and license shown on the track itself.",
    shelf: "On the shelf",
    howTitle: "Keep it and pass it on, with no server",
    how1t: "Listen here",
    how1: "Play happens inside this page. Pause, progress, speed, and chapters live in the player below.",
    how2t: "Keep it on your device",
    how2: "Download any track you want to keep. The file is yours, free, and its verification code (hash) is on every card.",
    how3t: "Pass it device to device",
    how3: "With VOX installed, works travel in verified bundles from one device to another — no account, no server in between, even offline.",
    footer: "LIV keeps, VOX speaks. No account, no tracking: this page calls no outside service.",
    choose: "Choose a track from the shelf",
    speed: "Speed",
    download: "Download",
    listen: "Listen here",
    pause: "Pause",
    play: "Play",
    count: (n, mins) => n + " free tracks · " + mins + " min in total",
    loadError: "I could not load the shelf right now. Check your connection and reload the page.",
    by: "with",
    license: "Recording license",
    source: "source",
    hash: "verification",
    prev: "Previous track",
    next: "Next track",
    seek: "Position in the track",
  },
};

let lang = "pt";
let tracks = [];
let current = -1;
const audio = document.getElementById("audio");
const $ = (id) => document.getElementById(id);

function fmt(s) {
  if (!isFinite(s) || s < 0) s = 0;
  const m = Math.floor(s / 60);
  const r = Math.floor(s % 60);
  return m + ":" + String(r).padStart(2, "0");
}
function title(t) { return lang === "pt" ? (t.title_pt || t.title_en) : (t.title_en || t.title_pt); }
function notes(t) { return lang === "pt" ? (t.notes_pt || "") : (t.notes_en || ""); }
function attribution(t) { return lang === "pt" ? (t.attribution_pt || "") : (t.attribution_en || ""); }
function initials(name) {
  return (name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
}
function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function applyLang() {
  const d = STR[lang];
  document.documentElement.lang = lang === "pt" ? "pt-BR" : "en";
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const k = el.getAttribute("data-i18n");
    if (typeof d[k] === "string") el.textContent = d[k];
  });
  $("langPt").classList.toggle("is-active", lang === "pt");
  $("langEn").classList.toggle("is-active", lang === "en");
  $("langPt").setAttribute("aria-pressed", String(lang === "pt"));
  $("langEn").setAttribute("aria-pressed", String(lang === "en"));
  $("prevBtn").setAttribute("aria-label", d.prev);
  $("nextBtn").setAttribute("aria-label", d.next);
  $("seek").setAttribute("aria-label", d.seek);
  renderShelf();
  updateNow();
}

function renderShelf() {
  const d = STR[lang];
  const box = $("shelf");
  box.innerHTML = "";
  const totalMin = Math.round(tracks.reduce((a, t) => a + (t.duration_seconds || 0), 0) / 60);
  $("shelfCount").textContent = tracks.length ? d.count(tracks.length, totalMin) : "";
  tracks.forEach((t, i) => {
    const card = document.createElement("article");
    card.className = "card" + (i === current ? " is-playing" : "");
    card.id = "card-" + t.id;
    const chapters = (t.chapters || []).filter((c) => (c.start_seconds || 0) > 0);
    card.innerHTML =
      '<div class="card-top"><div class="cover" aria-hidden="true">' + esc(initials(t.composer)) + "</div>" +
      "<div><h3>" + esc(title(t)) + "</h3>" +
      '<p class="composer">' + esc(t.composer) + "</p>" +
      '<p class="performer">' + esc(t.performer || "") + " · " + fmt(t.duration_seconds) + "</p></div></div>" +
      (notes(t) ? '<p class="notes">' + esc(notes(t)) + "</p>" : "") +
      (chapters.length
        ? '<div class="chapters">' + chapters.map((c) =>
            '<button type="button" class="chip" data-chapter="' + i + ":" + c.start_seconds + '">' +
            esc(lang === "pt" ? c.title_pt : c.title_en) + " · " + fmt(c.start_seconds) + "</button>").join("") + "</div>"
        : "") +
      '<p class="meta">' + esc(d.license) + ": " + esc(t.license) +
      (t.source_page ? ' · <a href="' + esc(t.source_page) + '" rel="noopener">' + esc(d.source) + "</a>" : "") +
      "<br>" + esc(attribution(t)) +
      "<br>" + esc(d.hash) + ": " + esc((t.sha256 || "").slice(0, 16)) + "…</p>" +
      '<div class="card-actions">' +
      '<button type="button" class="btn-play" data-play="' + i + '" aria-label="' + esc(d.listen) + ": " + esc(title(t)) + '">' +
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>' +
      "<span>" + esc(d.listen) + '</span><span class="eq" aria-hidden="true"><span></span><span></span><span></span><span></span></span></button>' +
      '<a class="btn-dl" href="' + esc(t.file) + '" download>' + esc(d.download) + "</a></div>";
    box.appendChild(card);
  });
  box.querySelectorAll("[data-play]").forEach((b) =>
    b.addEventListener("click", () => playTrack(Number(b.getAttribute("data-play")))));
  box.querySelectorAll("[data-chapter]").forEach((b) =>
    b.addEventListener("click", () => {
      const [i, s] = b.getAttribute("data-chapter").split(":");
      playTrack(Number(i), Number(s));
    }));
}

function updateNow() {
  const d = STR[lang];
  if (current < 0 || !tracks[current]) {
    $("nowTitle").textContent = d.choose;
    $("nowSub").textContent = "";
    return;
  }
  const t = tracks[current];
  $("nowTitle").textContent = title(t);
  $("nowSub").textContent = t.composer + (t.performer ? " · " + t.performer : "");
  $("playerInitials").textContent = initials(t.composer);
  const dl = $("downloadNow");
  dl.href = t.file;
  dl.hidden = false;
}

function setPlayingUI(playing) {
  $("iconPlay").hidden = playing;
  $("iconPause").hidden = !playing;
  $("playBtn").setAttribute("aria-pressed", String(playing));
  $("playBtn").setAttribute("aria-label", playing ? STR[lang].pause : STR[lang].play);
  document.querySelectorAll(".card").forEach((c, i) =>
    c.classList.toggle("is-playing", i === current && playing));
}

/* Play inside this page: same <audio> element, no download, no new tab. */
function playTrack(i, startAt) {
  const t = tracks[i];
  if (!t) return;
  if (i !== current) {
    current = i;
    audio.src = t.file;
    audio.playbackRate = Number($("speed").value);
    updateNow();
    renderShelf();
  }
  if (typeof startAt === "number" && startAt > 0) {
    const seekTo = () => { audio.currentTime = startAt; audio.removeEventListener("loadedmetadata", seekTo); };
    if (audio.readyState >= 1) audio.currentTime = startAt;
    else audio.addEventListener("loadedmetadata", seekTo);
  }
  audio.play().catch(() => setPlayingUI(false));
}

$("playBtn").addEventListener("click", () => {
  if (current < 0) { if (tracks.length) playTrack(0); return; }
  if (audio.paused) audio.play().catch(() => setPlayingUI(false));
  else audio.pause();
});
$("prevBtn").addEventListener("click", () => {
  if (!tracks.length) return;
  playTrack(current <= 0 ? tracks.length - 1 : current - 1);
});
$("nextBtn").addEventListener("click", () => {
  if (!tracks.length) return;
  playTrack(current < 0 || current >= tracks.length - 1 ? 0 : current + 1);
});
$("speed").addEventListener("change", (e) => { audio.playbackRate = Number(e.target.value); });
$("seek").addEventListener("input", (e) => {
  if (isFinite(audio.duration) && audio.duration > 0) {
    audio.currentTime = (Number(e.target.value) / 1000) * audio.duration;
  }
});
audio.addEventListener("play", () => setPlayingUI(true));
audio.addEventListener("pause", () => setPlayingUI(false));
audio.addEventListener("ended", () => {
  if (current >= 0 && current < tracks.length - 1) playTrack(current + 1);
  else setPlayingUI(false);
});
audio.addEventListener("loadedmetadata", () => { $("totTime").textContent = fmt(audio.duration); });
audio.addEventListener("timeupdate", () => {
  $("curTime").textContent = fmt(audio.currentTime);
  if (isFinite(audio.duration) && audio.duration > 0) {
    $("seek").value = String(Math.round((audio.currentTime / audio.duration) * 1000));
    $("totTime").textContent = fmt(audio.duration);
  }
});
document.addEventListener("keydown", (e) => {
  if (/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) return;
  if (e.code === "Space") { e.preventDefault(); $("playBtn").click(); }
  if (e.key === "ArrowRight") audio.currentTime = Math.min(audio.duration || 0, audio.currentTime + 15);
  if (e.key === "ArrowLeft") audio.currentTime = Math.max(0, audio.currentTime - 15);
});
$("langPt").addEventListener("click", () => { lang = "pt"; applyLang(); });
$("langEn").addEventListener("click", () => { lang = "en"; applyLang(); });

fetch("shelf.json")
  .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then((data) => {
    tracks = Array.isArray(data) ? data : (data.tracks || []);
    applyLang();
  })
  .catch(() => {
    const err = $("shelfError");
    err.textContent = STR[lang].loadError;
    err.hidden = false;
    applyLang();
  });
