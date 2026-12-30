/* Mini-player (overlay). Fala com o Python por window.pywebview.api (app/api.py: overlay_*);
   o Python chama load(), toggle(), seekBy(), go(), flash()... daqui (overlay.js(...)). */
const $ = (id) => document.getElementById(id);
const api = () => window.pywebview.api;
const video = $("video");
const ICONS = {
  play: '<path d="M7 4l13 8-13 8z"/>', pause: '<rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/>',
  sound: '<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M17 9a4 4 0 0 1 0 6"/>', muted: '<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M17 9l5 6M22 9l-5 6"/>',
};
let hotkeyNames = [];  // nomes dos atalhos globais (app/overlay.py: HOTKEYS), na ordem de ov.k1..ov.k9.
// Não use nomes globais "keys" nem "value": o pywebview declara "var keys"/"var value" ao rodar código na página e quebraria.

let item = null;      // o que está tocando: {key, rid, title, poster, src, kind, stream, duration}
let offset = 0;       // streaming: o servidor manda a partir de "offset" segundos, então o vídeo começa do zero
let subIndex = -1;    // legenda ativa (-1 = desligada)
let first = true;

function clock(s) {
  s = Math.floor(s || 0);
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, ss = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}
const now = () => offset + video.currentTime;
const total = () => (item && item.stream ? item.duration : video.duration) || 0;

let flashTimer;
function flash(text, ms = 1500) {  // texto, ou mensagem do Python (chave de tradução)
  $("flash").textContent = tr(text);
  $("flash").classList.add("show");
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => $("flash").classList.remove("show"), ms);
}

const keyName = (k) => k.replace("{space}", t("key.space"));
function renderKeys() {
  $("keys").replaceChildren(...hotkeyNames.map((k, i) => {
    const line = document.createElement("div");
    line.append(Object.assign(document.createElement("kbd"), { textContent: keyName(k) }), ` ${t("ov.k" + (i + 1))}`);
    return line;
  }));
}
function overlayLanguage(lang) {  // chamado pelo Python quando o idioma muda na janela principal
  setLanguage(lang);
  renderKeys();
}

/* ---------- carregar o item atual da fila (também chamado pelo Python) ---------- */
async function load() {
  const s = await api().overlay_item();
  item = s.item;
  if (first) {
    first = false;
    overlayLanguage(s.lang);
    $("opacity").value = s.opacity;
    $("auto").checked = s.auto;
    $("through").classList.toggle("on", s.through);
    hotkeyNames = s.keys;
    renderKeys();
    if (s.taken.length) flash(t("ov.taken", { keys: s.taken.map(keyName).join(", ") }), 5000);
  }
  $("title").textContent = $("title").title = item.title;
  $("count").textContent = s.count > 1 ? `${s.index + 1}/${s.count}` : "";
  $("prev").hidden = $("next").hidden = s.count < 2;
  $("prev").disabled = s.index === 0;
  $("next").disabled = s.index === s.count - 1;
  const music = item.kind === "audio";
  document.body.classList.toggle("music", music);
  api().overlay_mode(music ? "music" : "video");
  $("cover").style.backgroundImage = item.poster ? `url("${item.poster}")` : "";
  video.poster = music ? "" : item.poster || "";
  video.querySelectorAll("track").forEach((t) => t.remove());
  subIndex = -1;
  $("cc").hidden = true;
  if (item.stream) {
    startStream(s.pos);
  } else {
    offset = 0;
    video.src = item.src;
    video.addEventListener("loadedmetadata", () => { video.currentTime = s.pos || 0; video.play(); drawChapters(); }, { once: true });
    if (!music) loadSubtitles(item.key);
  }
  chapters = [];
  chapter = -1;
  drawChapters();
  if (!item.stream) {
    const key = item.key;
    api().chapters(key).then((list) => { if (item && item.key === key) { chapters = list; drawChapters(); } });
  }
}
window.addEventListener("pywebviewready", load);

function startStream(at) {  // pular num stream = pedir de novo ao servidor a partir de "at"
  offset = Math.max(0, Math.floor(at || 0));
  video.src = `${item.src}&t=${offset}`;
  video.play();
}

function seekTo(t) {
  t = Math.max(0, Math.min(total() || t, t));
  if (item.stream) startStream(t);
  else video.currentTime = t;
}
function seekBy(s) {
  seekTo(now() + s);
  flash(s > 0 ? `+${s} s` : `−${-s} s`);
}

function position() {  // [onde está, duração]: o Python decide se assistiu até o fim
  return [now(), total()];
}

async function go(delta) {
  if (await api().overlay_go(delta, position())) return load();
  flash(t(delta > 0 ? "ov.end" : "ov.start"));
}
function queued(n) {  // itens novos entraram na fila (ex.: "assistir ao terminar")
  api().overlay_item().then((s) => {
    $("count").textContent = s.count > 1 ? `${s.index + 1}/${s.count}` : "";
    $("prev").hidden = $("next").hidden = s.count < 2;
    $("next").disabled = s.index === s.count - 1;
  });
}
video.addEventListener("ended", () => go(1));

/* ---------- legendas embutidas no arquivo ---------- */
async function loadSubtitles(key) {
  const tracks = await api().subtitles(key);
  if (!item || item.key !== key) return;  // trocou de item enquanto extraía
  for (const sub of tracks) {
    const track = Object.assign(document.createElement("track"), {
      kind: "subtitles", label: tr(sub.label), srclang: sub.lang, src: URL.createObjectURL(new Blob([sub.vtt], { type: "text/vtt" })),
    });
    track.addEventListener("load", () => {  // sobe as frases umas linhas: assim não ficam atrás dos controles
      for (const cue of track.track.cues) cue.line = -4;
    });
    video.append(track);
  }
  $("cc").hidden = !tracks.length;
}
$("cc").onclick = () => {
  const list = video.textTracks;
  subIndex = subIndex + 1 >= list.length ? -1 : subIndex + 1;  // desligada -> 1ª -> 2ª -> ... -> desligada
  for (let i = 0; i < list.length; i++) list[i].mode = i === subIndex ? "showing" : "disabled";
  $("cc").classList.toggle("on", subIndex >= 0);
  flash(subIndex >= 0 ? t("ov.sub", { label: list[subIndex].label }) : t("ov.subsOff"));
};

/* ---------- controles ---------- */
function toggle() { video.paused ? video.play() : video.pause(); }
video.onclick = toggle;
$("play").onclick = toggle;
$("prev").onclick = () => go(-1);
$("next").onclick = () => go(1);
video.onplay = video.onpause = () => {
  document.body.classList.toggle("paused", video.paused);
  $("play-icon").innerHTML = video.paused ? ICONS.play : ICONS.pause;
};
/* Capítulos: risquinhos na barra de posição e o nome do capítulo aparece quando ele começa. */
let chapters = [], chapter = -1;
function drawChapters() {
  const stops = total() ? chapters.slice(1).map((c) => {
    const x = (c.start / total() * 100).toFixed(2);
    return `transparent ${x}%, rgba(0, 0, 0, .85) ${x}%, rgba(0, 0, 0, .85) calc(${x}% + 2px), transparent calc(${x}% + 2px)`;
  }) : [];
  $("seek").style.setProperty("--ticks", stops.length ? `linear-gradient(90deg, ${stops.join(", ")})` : "none");
}

let seeking = false;
video.ontimeupdate = () => {
  const current = chapters.findLastIndex((c) => c.start <= now() + .5);
  if (current !== chapter) {
    chapter = current;
    if (chapters[current]?.title) flash(chapters[current].title, 2500);
  }
  const p = total() ? now() / total() : 0;
  if (!seeking) $("seek").value = p * 1000;
  $("seek").style.setProperty("--fill", p * 100 + "%");
  $("time").textContent = `${clock(now())} / ${clock(total())}`;
};
$("seek").oninput = () => {
  seeking = true;
  if (!item.stream) video.currentTime = $("seek").value / 1000 * total();  // stream: só ao soltar (cada pulo é um pedido)
};
$("seek").onchange = () => {
  if (item.stream) seekTo($("seek").value / 1000 * total());
  seeking = false;
};
$("volume").oninput = () => { video.volume = $("volume").value / 100; video.muted = false; };
$("mute").onclick = () => { video.muted = !video.muted; };
video.onvolumechange = () => { $("mute-icon").innerHTML = video.muted || !video.volume ? ICONS.muted : ICONS.sound; };
video.onplay(); video.onvolumechange();

function showOpacity(p) { $("opacity").value = p; flash(t("ov.opacityFlash", { p })); }
function showThrough(on, quiet) {
  $("through").classList.toggle("on", on);
  if (!quiet) flash(t(on ? "ov.throughOn" : "ov.throughOff"), on ? 3500 : 1500);
}

$("close").onclick = () => api().overlay_close(position());
$("back").onclick = () => api().overlay_back(position());
$("corner").onclick = () => api().overlay_corner();
$("through").onclick = () => api().overlay_through(true);  // com ele ligado não há clique: desliga pelo atalho
$("help-btn").onclick = () => $("help").classList.toggle("show");
$("auto").onchange = () => api().overlay_auto($("auto").checked);
$("opacity").oninput = () => api().overlay_opacity(Number($("opacity").value));
setInterval(() => { if (item && !video.paused) api().overlay_save(position()); }, 10000);  // não perde o ponto se o app fechar

/* Arrastar (barra de cima) e redimensionar (alça). A janela não tem borda nem recebe foco (para não roubar o
   teclado do jogo), então o JS acompanha o mouse e o Python move a janela. Coordenadas em pixels reais. */
let drag = null, busy = false;
function begin(e, mode) {
  if (e.button !== 0 || e.target.closest("button")) return;
  e.preventDefault();
  e.currentTarget.setPointerCapture(e.pointerId);
  drag = { mode, x: e.screenX, y: e.screenY, rect: null };
  api().overlay_rect().then((r) => { if (drag) drag.rect = r; });
}
function move(e) {
  if (!drag || !drag.rect || busy) return;
  const k = window.devicePixelRatio, dx = (e.screenX - drag.x) * k, dy = (e.screenY - drag.y) * k;
  const [x, y, w, h] = drag.rect;
  busy = true;  // uma chamada por vez: o Python recebe sempre o retângulo absoluto, então nada se perde
  const call = drag.mode === "move" ? api().overlay_place(x + dx, y + dy, w, h) : api().overlay_place(x, y, w + dx, h + dy);
  call.finally(() => (busy = false));
}
for (const [id, mode] of [["top", "move"], ["grip", "resize"]]) {
  $(id).addEventListener("pointerdown", (e) => begin(e, mode));
  $(id).addEventListener("pointermove", move);
  $(id).addEventListener("pointerup", () => (drag = null));
}
