/* Janela principal. Fala com o app por window.pywebview.api (src-tauri/src/api.rs);
   o app chama as funções "vindas do app" daqui (ui::js(...)). Textos: js/i18n.js (t, tr).
   Mensagens vindas do app são chaves de tradução; cada linha guarda as suas para retraduzir ao trocar o idioma. */
const QUALITIES = ["Melhor", "1080p", "720p", "480p", "M4A", "MP3"];  // "Melhor" também é o valor salvo: só o rótulo traduz
const VIDEO_EXT = /\.(mp4|webm|mkv|mov)$/i;
const URL_RE = /https?:\/\/[^\s"'<>]+/g;
const IS_URL = /^https?:\/\//;
const MEDIA_EXT = /\.(mp4|webm|mkv|mov|m4a|mp3|opus|ogg|flac|wav)$/i;  // o resto (GIF, foto) não toca no player
const SHRINK = [[10, "Discord"], [16, "WhatsApp"], 25, 50, 100];  // MB (e para onde vai mandar)
const $ = (id) => document.getElementById(id);
const api = () => window.pywebview.api;
const row = (id) => $("row" + id);
const checked = (id) => $(id).checked;

$("quality").innerHTML = QUALITIES.map((q, i) =>
  `<input type="radio" name="q" id="q${i}" value="${q}" ${i ? "" : "checked"}><label class="btn frame" for="q${i}"${i ? "" : ' data-i18n="quality.best"'}>${q}</label>`
).join("");
applyI18n();
const qualityLabel = (q) => (q === "Melhor" ? t("quality.best") : q);

function showFolder(path) {
  $("folder").textContent = path;
  $("folder").title = path;
}

let lastNotice = "";
function notify(message) {
  lastNotice = message;
  $("status").textContent = tr(message);
}

function el(tag, attrs = {}, ...children) {  // cria elemento sem innerHTML (títulos vêm de fora)
  const node = document.createElement(tag);
  Object.assign(node, attrs);
  node.append(...children.filter((c) => c != null));
  return node;
}

const fmtSize = (b) => b >= 1e9 ? `~${number(b / 1e9)} GB` : `~${Math.max(1, Math.round(b / 1e6))} MB`;
function clock(s) {
  s = Math.floor(s || 0);
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, ss = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}

/* ---------- Baixar ---------- */
async function start(urls) {
  const fromBox = !urls;
  urls = urls || $("links").value.split("\n").map((s) => s.trim()).filter(Boolean);
  if (!urls.length) return notify("msg.pasteFirst");
  // linha que não é link vira busca: baixa o primeiro resultado do YouTube (engine/downloads.py: run_job)
  const items = urls.map((line) => ({ id: crypto.randomUUID(), url: IS_URL.test(line) ? line : "ytsearch1:" + line, label: line }));
  items.forEach((it) => addRow(it.id, it.label));  // antes de enfileirar: o app pode responder na hora
  const error = await api().download(items, {
    quality: document.querySelector("[name=q]:checked").value, playlist: checked("playlist"), subs: checked("subs"),
    sponsor: checked("sponsor"), chapters: checked("chapters"), normalize: checked("normalize"), watch: checked("watch"),
    from: $("from").value, to: $("to").value, layout: $("layout").value,
  });
  if (error) {
    items.forEach((it) => row(it.id).remove());
    return notify(error);
  }
  notify("");
  if (fromBox) {
    $("links").value = $("from").value = $("to").value = "";
    clearPreview();
  }
  filter();
}

function externalLinks(urls) {  // vindos do botão do navegador
  start(urls);
}

/* ---------- Linhas da fila ---------- */
function addRow(id, title) {
  const node = document.createElement("div");
  node.className = "row queued";
  node.id = "row" + id;
  node.dataset.url = title;
  node.innerHTML = `
    <button class="thumb" tabindex="-1" data-i18n-aria="row.play"><span class="seen"></span></button>
    <div class="title"></div>
    <button class="x" data-i18n-aria="row.remove">×</button>
    <div class="bar frame"><div class="fill"></div></div>
    <div class="status"><span class="verb"> <span class="dot">.</span><span class="dot">.</span><span class="dot">.</span></span><span class="size"></span><span class="detail"></span><span class="actions"></span></div>`;
  node.dataset.verb = "verb.queued";
  node._actions = STATE_ACTIONS.queued(id);
  applyI18n(node);
  renderRow(node);
  node.querySelector(".title").textContent = title;
  node.querySelector(".x").onclick = () => removeRow(id);
  node.querySelector(".thumb").onclick = () => play(id);
  $("queue").prepend(node);  // mais novo em cima
  return node;
}

function removeRow(id) {
  const node = row(id);
  if (node.matches(".done, .fail, .skipped")) api().forget([id]);  // tira do histórico; o arquivo fica
  else api().cancel(id);                                           // cancela e apaga os temporários
  node.remove();
  updateSeenNote();
}

/* Textos da linha a partir do que ela guarda (verbo, detalhe, tamanho e ações como chaves de tradução). */
function progressText({ pct, bps, n, of }) {
  const percent = `${Math.round(pct * 100)}%`;
  const speed = bps >= 1e6 ? `${number(bps / 1e6)} MB/s` : bps ? `${Math.round(bps / 1e3)} KB/s` : "";
  return (n ? t("progress.item", { n, of }) : "") + (speed ? t("progress.at", { pct: percent, speed }) : percent);
}
function renderRow(node) {
  const detail = node._detail;
  const text = Array.isArray(detail) && detail[0] === "progress" ? progressText(detail[1]) : trAll(detail);
  node.querySelector(".verb").firstChild.textContent = t(node.dataset.verb);
  node.querySelector(".size").textContent = node.matches(".done") && node._size ? formatSize(node._size) : "";
  const seen = node._seen || {};  // até onde assistiu: barrinha na miniatura; até o fim: "assistido"
  node.classList.toggle("watched", !!seen.watched);
  node.style.setProperty("--seen", seen.watched ? 1 : seen.dur ? Math.min(1, seen.pos / seen.dur) : 0);
  node.querySelector(".seen").dataset.badge = t("row.watched");
  node.querySelector(".detail").textContent = node.querySelector(".detail").title = text;
  node.querySelector(".actions").replaceChildren(...(node._actions || []).map((a) => typeof a === "string"
    ? el("span", { className: "muted", textContent: t(a) })
    : el("button", { className: "link", textContent: t(a[0]), onclick: a[1] })));
}

function setActions(id, actions) {  // ações: "chave" (texto) ou ["chave", função] (botão)
  row(id)._actions = actions;
  renderRow(row(id));
}

const STATE_ACTIONS = {  // ações enquanto não terminou
  queued: (id) => [["act.first", () => api().bump(id)], ["act.pause", () => api().pause(id)]],
  paused: (id) => [["act.resume", () => api().unpause(id)]],
  downloading: (id) => [["act.pause", () => api().pause(id)]],
};

/* chamadas vindas do app (a linha pode ter sido removida pelo "×" no meio do caminho) */
function rowState(id, state, verb, detail = "") {
  const node = row(id);
  if (!node) return;
  node.className = "row " + state;
  node.dataset.verb = verb;
  node._detail = detail;
  node.querySelector(".thumb").tabIndex = -1;
  if (state !== "paused") node.style.setProperty("--p", state === "done" ? 1 : 0);  // pausado: a barra fica onde parou
  const actions = STATE_ACTIONS[state === "progress" && verb === "verb.downloading" ? "downloading" : state];
  setActions(id, actions ? actions(id) : []);
}
function rowProgress(id, p, detail, verb = "verb.downloading") {
  const node = row(id);
  if (!node) return;
  if (!node.classList.contains("progress")) rowState(id, "progress", verb);
  node.style.setProperty("--p", p);
  node._detail = detail;
  renderRow(node);
  node.dataset.lastProgress = Date.now();
}

/* Download sem receber nada há um tempo: avisa (até lá, a linha mantém a última porcentagem e velocidade). */
const STALL_MS = 5000;
setInterval(() => {
  for (const node of document.querySelectorAll(".row.progress")) {
    const quiet = Date.now() - Number(node.dataset.lastProgress || Date.now());
    if (quiet > STALL_MS && node.dataset.verb === "verb.downloading") {
      node.querySelector(".detail").textContent = t("stall", { s: Math.round(quiet / 1000) });
    }
  }
}, 1000);
function rowInfo(id, title, thumb) {
  const node = row(id);
  if (!node) return;
  node.querySelector(".title").textContent = title;
  // vem da internet: só depois de a página carregar, senão uma miniatura lenta segura a ponte com o app
  const show = () => { node.querySelector(".thumb").style.backgroundImage = `url("${thumb}")`; };
  if (thumb) document.readyState === "complete" ? show() : window.addEventListener("load", show, { once: true });
  node.dataset.thumb = thumb || node.dataset.thumb || "";
}
function rowNew(id, title, thumb, verb) {  // item criado pelo app (resultado do "Reduzir", canal acompanhado)
  addRow(id, title);
  rowInfo(id, title, thumb);
  rowState(id, "busy", verb);
  filter();
}
function rowRemove(id) { row(id)?.remove(); }
function rowSeen(id, seen) {  // o app guardou até onde assistiu (player ou overlay)
  const node = row(id);
  if (!node) return;
  node._seen = seen;
  node.dataset.pos = seen.pos;
  renderRow(node);
  updateSeenNote();
}

function rowFinish(entry) {
  const id = entry.id;
  const node = row(id) || addRow(id, entry.title);
  node.dataset.url = entry.url;
  node.dataset.file = entry.file || "";
  node._size = entry.size;
  node._seen = { pos: entry.pos || 0, dur: entry.dur, watched: entry.watched };
  rowInfo(id, entry.title, entry.thumb);
  rowState(id, entry.state, "verb." + entry.state, entry.detail);
  node.dataset.pos = entry.pos || 0;
  if (entry.state === "done" && entry.file) {
    if (MEDIA_EXT.test(entry.file)) {
      node.classList.add("playable");
      node.querySelector(".thumb").tabIndex = 0;
    }
    setActions(id, fileActions(id, entry.file));
  } else if (entry.state === "fail") {
    setActions(id, [["act.retry", () => retry(id)]]);
  } else if (entry.state === "skipped") {
    setActions(id, [["act.force", () => retry(id, true)]]);
  }
  filter();
}

function fileActions(id, file) {
  const actions = [["act.copy", () => api().copy_file(id).then(notify)], ["act.reveal", () => api().reveal(id).then(notify)]];
  if (MEDIA_EXT.test(file)) actions.unshift(["act.overlay", () => api().open_overlay(id, Number(row(id).dataset.pos || 0)).then(notify)]);
  if (VIDEO_EXT.test(file) && !/\(\d+ MB\)( \S+ \d+-\d+)?\.mp4$/.test(file)) actions.push(["act.shrink", () => chooseSize(id, file)]);
  actions.push(["act.trash", () => ask(id, "trash.ask", "act.confirmTrash", () => trash([id]), () => fileActions(id, file))]);
  return actions;
}

function chooseSize(id, file) {  // troca as ações pelos tamanhos
  setActions(id, ["act.shrinkTo", ...SHRINK.map((size) => {
    const [mb, app] = [].concat(size);
    return [app ? `${mb} MB (${app})` : `${mb} MB`, () => shrink(id, mb, file)];
  }), ["act.cancel", () => setActions(id, fileActions(id, file))]]);
}

async function shrink(id, mb, file, split = false) {
  setActions(id, fileActions(id, file));
  const result = await api().compress(id, crypto.randomUUID(), mb, split);
  if (Number.isInteger(result?.split)) return askSplit(id, mb, file, result);
  notify(result);
}

/* Pergunta na própria linha (mensagem no lugar do detalhe, [sim] [Cancelar]); `restore`: as ações de antes. */
function ask(id, message, yes, onYes, restore) {
  const node = row(id), before = node._detail;
  const back = () => {
    node.classList.remove("asking");
    node._detail = before;
    setActions(id, restore());
  };
  node.classList.add("asking");
  node._detail = message;
  setActions(id, [[yes, () => { back(); onYes(); }], ["act.cancel", back]]);
}

function askSplit(id, mb, file, { split, minutes }) {  // não cabe nem apertando: explica e pergunta antes de dividir
  ask(id, ["shrink.ask", { mb, n: split, min: minutes }], "act.split", () => shrink(id, mb, file, true), () => fileActions(id, file));
}

async function trash(ids) {  // Lixeira (dá para recuperar) e some da lista
  await api().trash(ids);
  ids.forEach((id) => row(id)?.remove());
  updateSeenNote();
}

/* Aviso de quanto espaço os vídeos já assistidos ocupam, com "mandar todos para a Lixeira" (pergunta antes). */
let seenAsking = false;
function updateSeenNote() {
  const rows = [...document.querySelectorAll(".row.done.watched")].filter((node) => node._size);
  const size = formatSize(rows.reduce((sum, node) => sum + node._size, 0));
  seenAsking &&= rows.length > 0;
  $("seen-note").hidden = !rows.length;
  $("seen-text").textContent = seenAsking ? t("seen.ask", { n: rows.length, size }) : t("seen.note", { size });
  $("seen-trash").textContent = t(seenAsking ? "act.confirmTrash" : "seen.trash");
  $("seen-cancel").hidden = !seenAsking;
}
$("seen-trash").onclick = () => {
  if (!seenAsking) return (seenAsking = true), updateSeenNote();
  seenAsking = false;
  trash([...document.querySelectorAll(".row.done.watched")].map((node) => node.id.slice(3)));
};
$("seen-cancel").onclick = () => { seenAsking = false; updateSeenNote(); };

async function retry(id, force = false) {
  rowState(id, "queued", "verb.queued");
  await api().retry(id, force);
}

/* ---------- Prévia e busca ---------- */
let previewTimer, previewFor = "", previewShown = null;  // previewShown: para redesenhar ao trocar o idioma
$("links").addEventListener("input", () => {
  clearTimeout(previewTimer);
  previewTimer = setTimeout(updatePreview, 700);
});

function clearPreview() {
  previewFor = "";
  previewShown = null;
  $("preview").replaceChildren();
}

async function updatePreview() {
  const lines = $("links").value.split("\n").map((s) => s.trim()).filter(Boolean);
  const text = lines.length === 1 ? lines[0] : "";
  const searches = lines.length > 1 ? lines.filter((line) => !IS_URL.test(line)).length : 0;
  if (searches) {  // lista de músicas/vídeos por nome
    previewFor = "";
    previewShown = null;
    return $("preview").replaceChildren(el("p", { className: "muted", textContent: t("preview.lines", { n: searches }) }));
  }
  if (text === previewFor) return;
  if (!text || (!IS_URL.test(text) && text.length < 3)) return clearPreview();
  previewFor = text;
  const searching = !IS_URL.test(text);
  previewShown = null;
  $("preview").replaceChildren(el("p", { className: "muted", textContent: t(searching ? "preview.searching" : "preview.loading") }));
  try {
    const data = searching ? await api().search(text) : await api().preview(text);
    if (previewFor !== text) return;  // o texto mudou enquanto carregava
    previewShown = { searching, data };
    $("preview").replaceChildren(searching ? renderResults(data) : renderPreview(data));
  } catch (e) {
    if (previewFor !== text) return;
    $("preview").replaceChildren(el("p", { className: "muted",
      textContent: t(searching ? "preview.searchFailed" : "preview.failed") }));
  }
}

function pic(url) {
  const node = el("div", { className: "pic" });
  if (url) node.style.backgroundImage = `url("${url}")`;
  return node;
}

function renderPreview(info) {
  const card = el("div", { className: "card frame" }, pic(info.thumb), el("div", { className: "name", textContent: info.title || info.url }));
  if (info.kind === "playlist") {
    const count = info.count ? t("preview.videos", { n: info.count }) : t("preview.channelOrPlaylist");
    card.append(el("div", { className: "sub muted", textContent: [count, info.channel].filter(Boolean).join(", ") }),
                el("div", { className: "sub muted", textContent: t("preview.playlistHint") }));
    const button = el("button", { className: "btn frame small side", textContent: t("btn.follow") });
    button.onclick = () => follow(info.url, button);
    card.insertBefore(button, card.children[2]);
    return card;
  }
  const watch = el("button", { className: "btn frame small side", textContent: t("btn.watchNow"), title: t("btn.watchNowTip") });
  watch.onclick = () => watchNow(info.url, watch);
  const extra = info.chapters ? t("preview.chapters", { n: info.chapters }) : "";
  card.append(el("div", { className: "sub muted", textContent: `${info.channel || ""}${info.channel ? ", " : ""}${clock(info.duration)}${extra}` }));
  const sizes = el("div", { className: "sizes muted" });
  for (const q of QUALITIES) {
    const s = info.sizes[q];
    if (!s || !s.size) continue;
    const label = q === "Melhor" && s.height ? t("quality.bestH", { h: s.height }) : qualityLabel(q);
    sizes.append(el("span", {}, el("b", { textContent: label }), ` ${fmtSize(s.size)}`));
  }
  card.append(sizes);
  card.insertBefore(watch, card.children[2]);
  return card;
}

function renderResults(results) {
  if (!results.length) return el("p", { className: "muted", textContent: t("results.none") });
  return el("div", { className: "results" }, ...results.map((r) => {
    const button = el("button", { className: "btn frame small", textContent: t("btn.download") });
    button.onclick = () => start([r.url]);
    const watch = el("button", { className: "btn frame small", textContent: t("btn.watch") });
    watch.onclick = () => watchNow(r.url, watch);
    const side = el("div", { className: "side buttons" }, watch, button);
    const sub = [r.channel, r.duration ? clock(r.duration) : null].filter(Boolean).join(", ");
    return el("div", { className: "card frame" }, pic(r.thumb), el("div", { className: "name", textContent: r.title }), side,
              el("div", { className: "sub muted", textContent: sub }));
  }));
}

async function watchNow(url, button) {  // assistir sem baixar, no mini-player
  const label = button.textContent;
  button.disabled = true;
  button.textContent = t("btn.opening");
  notify(await api().watch(url));
  button.disabled = false;
  button.textContent = label;
}

async function follow(url, button) {
  button.disabled = true;
  button.textContent = t("follow.marking");
  try {
    const result = await api().follow(url);
    button.textContent = t("follow.following");
    notify([result.already ? "follow.already" : "follow.ok", { title: result.title }]);
  } catch (e) {
    button.disabled = false;
    button.textContent = t("btn.follow");
    notify("follow.failed");
  }
}

/* ---------- Acompanhados e botão do navegador ---------- */
async function openFollows() {
  const list = await api().follows();
  $("follow-list").replaceChildren(...(list.length ? list.map((f) => {
    const remove = el("button", { className: "link", textContent: t("follows.stop") });
    remove.onclick = async () => { await api().unfollow(f.url); openFollows(); };
    return el("li", {}, el("span", { textContent: f.title, title: f.url }), el("span", { className: "muted", textContent: qualityLabel(f.quality) }), remove);
  }) : [el("li", { className: "muted", textContent: t("follows.none") })]));
  if (!$("follows").open) $("follows").showModal();
}
$("open-follows").onclick = openFollows;

$("open-browser").onclick = () => $("browser").showModal();
$("open-bookmarklet").onclick = () => api().browser_button();  // registra o videodownloader:// e abre a página

/* Atualizações do app: a única consulta ao GitHub, e só quando você abre esta janela. Quem baixa é você, pela página. */
const LATEST = "https://api.github.com/repos/TheVino/VideoDownloader/releases/latest";
let version = "", newVersion = "";
function newer(tag, current) {  // "v1.10.0" é mais nova que "1.9.2"?
  const [a, b] = [tag, current].map((v) => v.replace(/^v/, "").split(".").map(Number));
  const i = [0, 1, 2].find((n) => a[n] !== b[n]);
  return i !== undefined && a[i] > b[i];
}
async function checkUpdate() {
  if (newVersion) return api().open_download();
  const show = (text, button) => {
    $("update-text").textContent = t(text, { v: version, new: newVersion });
    $("update-go").textContent = t(button);
  };
  $("update-go").disabled = true;
  show("update.checking", "update.check");
  try {
    const answer = await fetch(LATEST, { signal: AbortSignal.timeout(10000), cache: "no-store" });
    if (!answer.ok) throw new Error(answer.status);
    const tag = (await answer.json()).tag_name;
    if (newer(tag, version)) newVersion = tag.replace(/^v/, "");
    newVersion ? show("update.found", "update.open") : show("update.none", "update.check");
  } catch {
    show("update.failed", "update.check");
  }
  $("update-go").disabled = false;
}
$("open-update").onclick = () => { newVersion = ""; $("update").showModal(); checkUpdate(); };
$("update-go").onclick = checkUpdate;

document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => b.closest("dialog").close()));
document.querySelectorAll("dialog").forEach((d) => d.addEventListener("click", (e) => { if (e.target === d) d.close(); }));  // clique fora

/* ---------- Player ---------- */
let playing = null;

async function play(id) {
  const node = row(id);
  if (!node.classList.contains("playable")) return;
  const url = await api().play(id);
  if (!url) {
    node.classList.remove("playable");
    node._detail = "msg.notFound";
    renderRow(node);
    return;
  }
  playing = id;
  marks = { a: null, b: null };
  looping = false;
  renderMarks();
  chapterList = [];
  $("chapter-list").replaceChildren();
  api().chapters(node.dataset.file).then((list) => { if (playing === id) renderChapters(list); });
  $("player-title").textContent = node.querySelector(".title").textContent;
  $("player-flash").textContent = "";
  $("video").poster = node.dataset.thumb;
  $("video").playbackRate = 1;
  $("video").src = url;
  $("player").showModal();
  $("video").play();
}

$("video").addEventListener("loadedmetadata", () => {  // continua de onde parou
  const pos = Number(row(playing)?.dataset.pos || 0);
  const video = $("video");
  $("player").classList.toggle("audio", !video.videoWidth);  // música: sem foto nem GIF
  if (pos > 5 && pos < video.duration - 5) {
    video.currentTime = pos;
    flash(t("player.resume", { t: clock(pos) }));
  }
});

let flashTimer;
function flash(text, ms = 1500) {
  $("player-flash").textContent = text;
  $("player-flash").style.opacity = 1;
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => ($("player-flash").style.opacity = 0), ms);
}

/* Capítulos: botões abaixo do vídeo; o atual fica marcado. */
let chapterList = [];
function renderChapters(list) {
  chapterList = list;
  $("chapter-list").replaceChildren(...list.map((c) => el("button", {
    className: "chip", textContent: `${clock(c.start)} ${c.title}`.trim(),
    onclick: () => { $("video").currentTime = c.start; $("video").play(); },
  })));
}

/* Trecho A-B: repetir (bom para aprender uma música ou um guia), salvar como arquivo ou GIF. */
let marks = { a: null, b: null }, looping = false;
function renderMarks() {
  const { a, b } = marks;
  $("clip-range").textContent = a == null ? "" : `${clock(a)} → ${b == null ? "…" : clock(b)}`;
  $("clip-actions").hidden = a == null || b == null;
  $("loop").classList.toggle("on", looping);
}
function mark(which) {
  const now = $("video").currentTime;
  if (which === "b" && now <= (marks.a ?? 0)) return flash(t("player.badRange"));
  marks[which] = now;
  if (which === "a" && marks.b != null && marks.b <= now) marks.b = null;
  if (which === "b") marks.a ??= 0;
  flash(t(which === "a" ? "player.markedA" : "player.markedB", { t: clock(now) }));
  renderMarks();
}
function toggleLoop() {
  if (marks.b == null) return flash(t("player.needMarks"), 2500);
  looping = !looping;
  flash(t(looping ? "player.loopOn" : "player.loopOff"));
  renderMarks();
}
async function saveClip(gif) {
  flash(tr(await api().cut(playing, crypto.randomUUID(), marks.a, marks.b, gif) || "player.cutStarted"), 3000);
}
async function snap() {
  if ($("player").classList.contains("audio")) return;
  flash(tr(await api().snapshot(playing, $("video").currentTime)), 3000);
}
$("video").addEventListener("timeupdate", () => {
  const now = $("video").currentTime;
  if (looping && now >= marks.b) $("video").currentTime = marks.a;
  const current = chapterList.findLastIndex((c) => c.start <= now + .5);
  $("chapter-list").querySelectorAll(".chip").forEach((chip, i) => chip.classList.toggle("on", i === current));
});
$("mark-a").onclick = () => mark("a");
$("mark-b").onclick = () => mark("b");
$("loop").onclick = toggleLoop;
$("save-cut").onclick = () => saveClip(false);
$("save-gif").onclick = () => saveClip(true);
$("clear-marks").onclick = () => { marks = { a: null, b: null }; looping = false; renderMarks(); };
$("snap").onclick = snap;

function closePlayer() { $("player").close(); }

function stopVideo() {  // salva onde parou e solta o arquivo
  const video = $("video");
  // o app decide: perto do fim conta como assistido (e volta ao início); a linha atualiza com rowSeen
  api().save_position(playing, video.currentTime, video.duration || 0);
  video.pause();
  video.removeAttribute("src");
  video.load();
}
$("player").addEventListener("close", () => {
  if (!document.pictureInPictureElement) stopVideo();  // em PiP o vídeo continua tocando fora do diálogo
});

function resumeAt(id, pos) {  // vindo do overlay ("voltar ao app")
  row(id).dataset.pos = pos;
  play(id);
}

$("to-overlay").onclick = async () => {
  const id = playing, pos = $("video").currentTime;
  closePlayer();
  notify(await api().open_overlay(id, pos));
};
$("to-pip").onclick = async () => {
  try {
    await $("video").requestPictureInPicture();
    closePlayer();
  } catch (e) {
    notify("msg.pipUnavailable");
  }
};
$("video").addEventListener("leavepictureinpicture", () => {
  if (!$("player").open) stopVideo();  // fechou o PiP sem voltar ao player
});

$("player").addEventListener("keydown", (e) => {
  const video = $("video");
  const keys = {
    " ": () => (video.paused ? video.play() : video.pause()),
    ArrowLeft: () => { video.currentTime -= 5; flash("−5 s"); },
    ArrowRight: () => { video.currentTime += 5; flash("+5 s"); },
    ArrowUp: () => { video.volume = Math.min(1, video.volume + .1); flash(t("player.volume", { v: Math.round(video.volume * 100) })); },
    ArrowDown: () => { video.volume = Math.max(0, video.volume - .1); flash(t("player.volume", { v: Math.round(video.volume * 100) })); },
    "[": () => speed(-.25),
    "]": () => speed(.25),
    f: () => (document.fullscreenElement ? document.exitFullscreen() : video.requestFullscreen()),
    m: () => { video.muted = !video.muted; flash(t(video.muted ? "player.muted" : "player.unmuted")); },
    s: snap,
    a: () => mark("a"),
    b: () => mark("b"),
    l: toggleLoop,
  };
  const action = keys[e.key.length === 1 ? e.key.toLowerCase() : e.key];
  if (!action || e.target.matches("button")) return;
  e.preventDefault();
  action();
});

function speed(step) {
  const video = $("video");
  video.playbackRate = Math.min(3, Math.max(.25, video.playbackRate + step));
  flash(t("player.speed", { v: number(video.playbackRate, 2) }));
}

/* ---------- Busca nos downloads: ignora maiúsculas e acentos ---------- */
const plain = (s) => s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
function filter() {
  const q = plain($("search").value.trim());
  document.querySelectorAll(".row").forEach((node) => {
    node.hidden = q !== "" && !plain(node.querySelector(".title").textContent).includes(q);
  });
}
$("search").addEventListener("input", filter);

/* ---------- Link copiado detectado ---------- */
let offered = "";
async function checkClipboard() {
  const text = (await api().paste()).trim();
  const url = text.match(URL_RE)?.[0];
  const known = url && (url === offered || $("links").value.includes(url) ||
                        [...document.querySelectorAll(".row")].some((node) => node.dataset.url === url));
  if (!url || known || text !== url) return;  // só quando a área de transferência é exatamente um link
  offered = url;
  $("clip-url").textContent = url;
  $("clip").hidden = false;
}
$("clip-go").onclick = () => { $("clip").hidden = true; start([offered]); };
$("clip-no").onclick = () => ($("clip").hidden = true);
window.addEventListener("focus", () => {
  checkClipboard();
  api().seen();  // tira o vermelho de "algo falhou" do ícone da barra de tarefas
});

/* ---------- Arrastar e soltar ---------- */
document.addEventListener("dragover", (e) => {
  e.preventDefault();  // sem isso o WebView2 navega para o link solto
  document.body.classList.add("dragging");
});
document.addEventListener("dragleave", (e) => { if (!e.relatedTarget) document.body.classList.remove("dragging"); });
document.addEventListener("drop", (e) => {
  e.preventDefault();
  document.body.classList.remove("dragging");
  const text = e.dataTransfer.getData("text/uri-list") || e.dataTransfer.getData("text/plain");
  const urls = [...new Set(text.match(URL_RE) || [])];
  if (!urls.length) return notify("msg.dropLink");
  const box = $("links");
  box.value += (box.value && !box.value.endsWith("\n") ? "\n" : "") + urls.join("\n") + "\n";
  box.focus();
  updatePreview();
});

/* ---------- Barra de título e bordas (a janela não tem a moldura do Windows) ----------
   Arrastar e redimensionar: o JS acompanha o mouse e o app move a janela (src-tauri/src/api.rs: window_*).
   Coordenadas em pixels reais da tela. */
const MIN_W = 760, MIN_H = 640;  // abaixo disso a interface não cabe
let winDrag = null, winBusy = false;

function setMaximized(on) {
  document.body.classList.toggle("maximized", on);
  $("tb-max").dataset.i18nTitle = $("tb-max").dataset.i18nAria = on ? "tb.restore" : "tb.max";
  applyI18n($("titlebar"));
}
async function toggleMaximize() { setMaximized(await api().window_toggle_max()); }

function winStart(e, edge) {
  if (e.button !== 0 || e.target.closest("button")) return;
  e.preventDefault();
  e.currentTarget.setPointerCapture(e.pointerId);
  winDrag = { edge, x: e.screenX, y: e.screenY, rect: null, unmax: document.body.classList.contains("maximized") };
  if (!winDrag.unmax) api().window_rect().then((r) => { if (winDrag) winDrag.rect = r; });
}
async function winMove(e) {
  const d = winDrag;
  if (!d || winBusy) return;
  const k = window.devicePixelRatio;
  if (d.unmax) {  // arrastar a janela maximizada: restaura embaixo do mouse e continua arrastando
    if (Math.abs(e.screenX - d.x) + Math.abs(e.screenY - d.y) < 6) return;
    winBusy = true;
    d.rect = await api().window_restore_at(e.screenX * k, e.screenY * k);
    Object.assign(d, { x: e.screenX, y: e.screenY, unmax: false });
    setMaximized(false);
    winBusy = false;
    return;
  }
  if (!d.rect) return;
  const dx = (e.screenX - d.x) * k, dy = (e.screenY - d.y) * k, minW = MIN_W * k, minH = MIN_H * k;
  let [x, y, w, h] = d.rect;
  if (d.edge === "move") { x += dx; y += dy; }  // só move: "move" tem um "e" e cairia no redimensionar da direita
  else {
    if (d.edge.includes("e")) w = Math.max(minW, w + dx);
    if (d.edge.includes("s")) h = Math.max(minH, h + dy);
    if (d.edge.includes("w")) { const nw = Math.max(minW, w - dx); x += w - nw; w = nw; }
    if (d.edge.includes("n")) { const nh = Math.max(minH, h - dy); y += h - nh; h = nh; }
  }
  winBusy = true;  // uma chamada por vez: o app recebe sempre o retângulo absoluto, então nada se perde
  api().window_place(x, y, w, h).finally(() => (winBusy = false));
}
for (const [node, edge] of [[$("titlebar"), "move"], ...[...document.querySelectorAll(".rz")].map((n) => [n, n.dataset.edge])]) {
  node.addEventListener("pointerdown", (e) => winStart(e, edge));
  node.addEventListener("pointermove", winMove);
  node.addEventListener("pointerup", () => (winDrag = null));
}
$("titlebar").addEventListener("dblclick", (e) => { if (!e.target.closest("button")) toggleMaximize(); });
$("tb-min").onclick = () => api().window_minimize();
$("tb-max").onclick = toggleMaximize;
$("tb-close").onclick = () => api().window_close();

/* ---------- Botões e início ---------- */
$("go").onclick = () => start();
$("links").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.ctrlKey) { e.preventDefault(); start(); }
});
$("paste").onclick = async () => {
  const text = (await api().paste()).trim();
  if (!text) return;
  const box = $("links");
  box.value += (box.value && !box.value.endsWith("\n") ? "\n" : "") + text + "\n";
  box.focus();
  updatePreview();
};
$("change").onclick = async () => showFolder(await api().choose_folder());
$("open").onclick = () => api().open_folder();
$("clear").onclick = () => {
  const done = [...document.querySelectorAll(".row.done")];
  api().forget(done.map((node) => node.id.slice(3)));
  done.forEach((node) => node.remove());
};

/* ---------- Idioma ---------- */
function relabel() {  // retraduz o que foi montado pelo JS (o HTML fixo, setLanguage já traduziu)
  document.querySelectorAll(".row").forEach(renderRow);
  if (previewShown) $("preview").replaceChildren(previewShown.searching ? renderResults(previewShown.data) : renderPreview(previewShown.data));
  if ($("follows").open) openFollows();
  updateSeenNote();
  notify(lastNotice);
}
$("lang").onchange = () => {
  setLanguage($("lang").value);
  relabel();
  api().set_lang(LANG);
};

function showState({ settings, history, pending, version: v }) {
  version = v;
  setLanguage(settings.lang || "pt");
  $("lang").value = LANG;
  showFolder(settings.folder);
  (document.querySelector(`[name=q][value="${settings.quality}"]`) || $("q0")).checked = true;
  for (const key of ["subs", "sponsor", "chapters", "normalize"]) $(key).checked = !!settings[key];
  $("layout").value = settings.layout || "";
  history.forEach(rowFinish);
  updateSeenNote();
  pending.forEach((job) => {
    addRow(job.id, job.url.replace(/^ytsearch1:/, ""));
    if (job.paused) rowState(job.id, "paused", "verb.paused");
  });
}
// BOOT vem dentro da página (src-tauri/src/main.rs), então tudo aparece de uma vez; se ela for recarregada, os dados são outros.
const boot = performance.getEntriesByType("navigation")[0]?.type !== "reload" && window.BOOT;
if (boot) showState(boot);
window.addEventListener("pywebviewready", async () => {
  const state = boot || await api().init();
  if (!boot) showState(state);
  api().resume();  // só depois de as linhas existirem
  if (state.external.length) start(state.external);
  checkClipboard();
});
