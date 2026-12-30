//! Mini-player (overlay): sempre por cima das outras janelas, inclusive de jogos em tela cheia sem bordas.
//!
//! - fila: as faixas de uma playlist/capítulos, ou o item e os seguintes da lista do app;
//! - modos vídeo e música (barra compacta com a capa), cada um com tamanho e lugar próprios;
//! - jogos: detecta o jogo em tela cheia em foco, aplica o perfil dele (lugar, opacidade) e o modo atravessar;
//! - atalhos globais Ctrl+Alt+... (funcionam com o jogo em foco), só registrados com o mini-player aberto.
//!
//! Em tela cheia *exclusiva* nenhuma janela aparece por cima (limite do Windows).
use crate::{store, store::store, ui, win};
use serde_json::{Value, json};
use std::path::Path;
use std::sync::atomic::{AtomicIsize, Ordering::Relaxed};
use std::sync::{LazyLock, Mutex, MutexGuard};
use std::time::Duration;
use tauri::WebviewWindow;

const MEDIA_EXT: [&str; 10] = ["mp4", "webm", "mkv", "mov", "m4a", "mp3", "opus", "ogg", "flac", "wav"];
const AUDIO_EXT: [&str; 6] = ["mp3", "m4a", "opus", "ogg", "flac", "wav"];
const LABEL: &str = "overlay";

#[derive(Default)]
struct State {
    queue: Vec<Value>,
    index: usize,
    /// Onde começar o primeiro item, se quem abriu pediu um ponto.
    start: Option<f64>,
    music: bool,
    /// Modo atravessar: os cliques passam para a janela de baixo.
    through: bool,
    /// Exe do jogo em foco.
    game: Option<String>,
    corner: usize,
    /// Atalhos que outro programa já usa.
    taken: Vec<&'static str>,
}

static STATE: LazyLock<Mutex<State>> = LazyLock::new(Default::default);
/// 0: fechado.
static HWND: AtomicIsize = AtomicIsize::new(0);

fn state() -> MutexGuard<'static, State> {
    STATE.lock().unwrap_or_else(|e| e.into_inner())
}
fn hwnd() -> isize {
    HWND.load(Relaxed)
}
/// Chama uma função de web/js/overlay.js.
fn js(function: &str, args: Value) {
    if hwnd() != 0 {
        ui::call(LABEL, function, args);
    }
}
pub fn set_language(lang: &str) {
    js("overlayLanguage", json!([lang]));
}

// ---------- a fila ----------

fn extension(path: &Path) -> String {
    path.extension().unwrap_or_default().to_string_lossy().to_lowercase()
}

/// Endereço de um arquivo do disco para o player.
pub fn media_url(path: &Path) -> Option<String> {
    path.exists().then(|| {
        let text = path.to_string_lossy();
        let encoded = text.bytes().map(|b| match b {
            b'a'..=b'z' | b'A'..=b'Z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => (b as char).to_string(),
            _ => format!("%{b:02X}"),
        });
        format!("http://asset.localhost/{}", encoded.collect::<String>())
    })
}

fn file_item(path: &Path, title: &str, poster: &Value, rid: Option<&str>) -> Value {
    let kind = if AUDIO_EXT.contains(&extension(path).as_str()) { "audio" } else { "video" };
    json!({"key": path, "rid": rid, "title": title, "poster": poster, "src": media_url(path), "kind": kind, "stream": false})
}

/// Fila ao abrir um item: as faixas dele (playlist, capítulos) ou ele e os seguintes da lista do app.
pub fn queue_for(rid: &str) -> Vec<Value> {
    let s = store();
    let Some(entry) = s.find(rid) else { return vec![] };
    let tracks: Vec<Value> = entry["files"].as_array().into_iter().flatten().filter_map(Value::as_str).map(Path::new)
        .filter(|p| p.exists())
        .map(|p| file_item(p, &p.file_stem().unwrap_or_default().to_string_lossy(), &entry["thumb"], None))
        .collect();
    if !tracks.is_empty() {
        return tracks;
    }
    s.history.iter().rev().skip_while(|e| e["id"] != rid).filter(|e| e["state"] == "done")
        .filter_map(|e| {
            let id = e["id"].as_str()?;
            let path = s.file(id).filter(|p| MEDIA_EXT.contains(&extension(p).as_str()))?; // GIFs e fotos não tocam
            Some((id, file_item(&path, e["title"].as_str().unwrap_or_default(), &e["thumb"], Some(id))))
        })
        .enumerate().take_while(|(n, (id, _))| *n > 0 || *id == rid) // o próprio item não toca: open_items avisa
        .map(|(_, (_, item))| item).collect()
}

fn current() -> Value {
    let s = state();
    s.queue.get(s.index).cloned().unwrap_or_default()
}

/// `pos`: [segundos, duração] (a página manda os dois; perto do fim conta como assistido). Devolve onde ficou.
fn save_item_position(item: &Value, pos: &Value) -> f64 {
    let (seconds, duration) = (pos[0].as_f64().unwrap_or(0.0), pos[1].as_f64().unwrap_or(0.0));
    match (item["stream"] == false, item["rid"].as_str(), item["key"].as_str()) {
        (true, Some(rid), _) => store::save_position(rid, seconds, duration),
        (true, None, Some(path)) => store::save_file_position(path, seconds, duration),
        _ => seconds,
    }
}
pub fn save_position(pos: &Value) -> f64 {
    save_item_position(&current(), pos)
}

/// Anterior/próximo. Guarda onde parou no atual. False se não há para onde ir.
pub fn go(delta: i64, pos: &Value) -> bool {
    let item = current();
    {
        let mut s = state();
        let target = s.index as i64 + delta;
        if target < 0 || target >= s.queue.len() as i64 {
            return false;
        }
        s.index = target as usize;
    }
    save_item_position(&item, pos);
    true
}

/// O item atual, onde continuar e o estado do mini-player (lido pela página quando carrega um item).
pub fn info() -> Value {
    let item = current();
    let opacity = opacity();
    let mut s = state();
    let data = store();
    // itens da lista guardam a posição no histórico; faixas soltas, em positions.json
    let saved = match (item["rid"].as_str(), item["key"].as_str()) {
        (Some(rid), _) => data.find(rid).and_then(|e| e["pos"].as_f64()),
        (None, Some(path)) => data.positions.get(path).and_then(Value::as_f64),
        _ => None,
    };
    json!({"pos": s.start.take().or(saved).unwrap_or(0.0), "item": item, "index": s.index, "count": s.queue.len(),
           "opacity": opacity, "through": s.through, "auto": data.setting("auto_through") != false,
           "keys": HOTKEYS.map(|h| h.2), "taken": s.taken, "lang": data.setting("lang")})
}

// ---------- abrir e fechar ----------

/// Abre o mini-player com uma fila (ou acrescenta na fila de um já aberto). Devolve um aviso para a interface, ou nulo.
pub fn open_items(items: Vec<Value>, start: Option<f64>, append: bool) -> Value {
    let items: Vec<Value> = items.into_iter().filter(|i| i["src"].is_string()).collect();
    if items.is_empty() {
        return "msg.notFound".into();
    }
    if hwnd() != 0 && append {
        let n = items.len();
        state().queue.extend(items);
        js("queued", json!([n]));
        return Value::Null;
    }
    {
        let mut s = state();
        (s.queue, s.index, s.start) = (items, 0, start);
    }
    if hwnd() != 0 {
        js("load", json!([]));
        return Value::Null;
    }
    let taken = start_hotkeys();
    {
        let mut s = state();
        (s.through, s.game, s.music, s.taken) = (false, None, false, taken);
    }
    let before = win::foreground();
    let rect = store().setting("overlay").clone();
    let built = crate::window(LABEL, "overlay.html").title("Video Downloader - overlay").inner_size(480.0, 270.0)
        .always_on_top(true).skip_taskbar(true).focused(false).visible(false).build();
    let Ok(w) = built else {
        stop_hotkeys();
        return "msg.notFound".into();
    };
    prepare(&w, rect);
    if win::foreground() == hwnd() {
        win::set_foreground(before); // o jogo (ou o app) continua com o teclado
    }
    std::thread::spawn(watch_loop);
    Value::Null
}

fn prepare(w: &WebviewWindow, saved: Value) {
    let h = w.hwnd().map_or(0, |h| h.0 as isize);
    HWND.store(h, Relaxed);
    // fora da barra de tarefas e do Alt+Tab (TOOLWINDOW); LAYERED para a opacidade
    win::add_ex_style(h, win::EX_TOOLWINDOW | win::EX_LAYERED);
    win::set_alpha(h, opacity());
    win::round_corners(h, true);
    let size = default_size(false);
    win::move_window(h, rect_of(&saved).unwrap_or_else(|| corner_rect(0, size)));
    win::show_without_focus(h);
}

/// "Assistir no overlay ao terminar": abre o mini-player, ou entra na fila se ele já estiver aberto.
pub fn watch_after(entry: &Value) {
    let mut items = queue_for(entry["id"].as_str().unwrap_or_default());
    if entry["files"].is_null() {
        items.truncate(1);
    }
    open_items(items, None, true);
    let title: String = entry["title"].as_str().unwrap_or_default().chars().take(60).collect();
    js("flash", json!([["ov.queued", {"title": title}]]));
}

pub fn close() {
    if hwnd() == 0 {
        return;
    }
    stop_hotkeys();
    remember_rect();
    store().save_settings();
    HWND.store(0, Relaxed);
    if let Some(w) = ui::window(LABEL) {
        let _ = w.destroy();
    }
}

// ---------- tamanho, lugar, modo ----------

fn rect_of(v: &Value) -> Option<[i32; 4]> {
    let n: Vec<i32> = v.as_array()?.iter().filter_map(|n| n.as_f64().map(|n| n as i32)).collect();
    n.try_into().ok()
}

fn default_size(music: bool) -> (i32, i32) {
    let (w, h, k) = if music { (400.0, 96.0, win::scale(hwnd())) } else { (480.0, 270.0, win::scale(hwnd())) };
    ((w * k) as i32, (h * k) as i32)
}

/// Retângulo encostado num canto da área útil: 0 ↘, 1 ↙, 2 ↖, 3 ↗.
fn corner_rect(corner: usize, (w, h): (i32, i32)) -> [i32; 4] {
    let ([ax, ay, aw, ah], margin) = (win::monitor(hwnd()).1, 16);
    let x = if corner == 0 || corner == 3 { ax + aw - w - margin } else { ax + margin };
    let y = if corner < 2 { ay + ah - h - margin } else { ay + margin };
    [x, y, w, h]
}

pub fn next_corner() {
    let corner = {
        let mut s = state();
        s.corner = (s.corner + 1) % 4;
        s.corner
    };
    let [_, _, w, h] = win::window_rect(hwnd());
    win::move_window(hwnd(), corner_rect(corner, (w, h)));
}

pub fn rect() -> [i32; 4] {
    win::window_rect(hwnd())
}

/// Arrastar/redimensionar: a página manda o retângulo inteiro, em pixels reais.
pub fn place([x, y, w, h]: [i32; 4]) {
    win::move_window(hwnd(), [x, y, w.max(240), h.max(80)]);
}

fn slot(music: bool) -> &'static str {
    if music { "overlay_music" } else { "overlay" }
}

/// Guarda um valor: no perfil do jogo em foco, se houver, ou nas configurações gerais.
fn remember(game: Option<&str>, in_profile: &str, general: &str, value: Value) {
    let mut s = store();
    match game {
        Some(game) => {
            let profiles = s.settings.entry("profiles").or_insert(json!({}));
            profiles[game][in_profile] = value;
        }
        None => s.set(general, value),
    }
}
fn from_profile(game: Option<&str>, key: &str) -> Value {
    game.map_or(Value::Null, |g| store().setting("profiles")[g][key].clone())
}

/// Guarda onde o mini-player está: no perfil do jogo (modo vídeo) ou no lugar padrão do modo.
fn remember_rect() {
    let (game, music) = { let s = state(); (s.game.clone(), s.music) };
    remember(game.as_deref().filter(|_| !music), "rect", slot(music), json!(win::window_rect(hwnd())));
}

fn rect_for(music: bool, game: Option<&str>) -> [i32; 4] {
    let profile = from_profile(game.filter(|_| !music), "rect");
    rect_of(&profile).or_else(|| rect_of(store().setting(slot(music)))).unwrap_or_else(|| {
        let ((w, h), [x, y, cw, ch]) = (default_size(music), win::window_rect(hwnd()));
        [x + cw - w, y + ch - h, w, h] // tamanho padrão, mantendo o canto inferior direito
    })
}

/// Vídeo ou música. Cada modo lembra o próprio tamanho e lugar.
pub fn set_mode(music: bool) {
    let (now, game) = { let s = state(); (s.music, s.game.clone()) };
    if now != music {
        remember_rect();
        state().music = music;
        win::move_window(hwnd(), rect_for(music, game.as_deref()));
    }
}

fn opacity() -> i64 {
    let game = state().game.clone();
    from_profile(game.as_deref(), "opacity").as_i64().or_else(|| store().setting("overlay_opacity").as_i64()).unwrap_or(100)
}

/// 20% a 100%. Em jogo, fica no perfil dele.
pub fn set_opacity(percent: i64) {
    let percent = percent.clamp(20, 100);
    let game = state().game.clone();
    remember(game.as_deref(), "opacity", "overlay_opacity", percent.into());
    win::set_alpha(hwnd(), percent);
    js("showOpacity", json!([percent]));
}

/// Modo atravessar: os cliques passam para a janela de baixo (o jogo).
pub fn set_through(on: bool, quiet: bool) {
    if on {
        win::add_ex_style(hwnd(), win::EX_TRANSPARENT);
    } else {
        win::remove_ex_style(hwnd(), win::EX_TRANSPARENT);
    }
    state().through = on;
    js("showThrough", json!([on, quiet]));
}

// ---------- jogos: perfil e modo atravessar automático ----------

/// Some(jogo): a janela em foco ocupa o monitor inteiro. Some(None): é uma janela comum. None: o foco está no próprio
/// app, então nada muda.
fn foreground_game() -> Option<Option<String>> {
    let h = win::foreground();
    if h == 0 || h == ui::hwnd() || h == hwnd() {
        return None;
    }
    let desktop = ["Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"].contains(&win::class_name(h).as_str());
    let full = !desktop && win::window_rect(h) == win::monitor(h).0;
    Some(if full { win::process_name(h) } else { None })
}

/// Entrou num jogo: aplica o perfil dele e liga o modo atravessar. Saiu: guarda o perfil e desfaz.
fn switch_game(game: Option<String>) {
    let (music, through) = { let s = state(); (s.music, s.through) };
    if !music {
        remember_rect(); // onde estava: perfil do jogo anterior ou posição normal
    }
    state().game = game.clone();
    if !music {
        win::move_window(hwnd(), rect_for(false, game.as_deref()));
    }
    win::set_alpha(hwnd(), opacity());
    let auto = store().setting("auto_through") != false;
    if auto && through != game.is_some() {
        set_through(game.is_some(), true);
    }
    if let Some(game) = &game {
        let known = !from_profile(Some(game), "rect").is_null() || !from_profile(Some(game), "opacity").is_null();
        let name = game.strip_suffix(".exe").unwrap_or(game);
        js("flash", json!([[if known { "ov.profile" } else { "ov.game" }, {"game": name}]]));
    }
    store().save_settings();
}

/// A cada meio segundo: acompanha qual jogo está em foco e reafirma o "sempre no topo" (jogos em tela cheia sem bordas
/// às vezes também ficam no topo e cobrem o mini-player quando ganham o foco).
fn watch_loop() {
    let mine = hwnd();
    for tick in 1u32.. {
        std::thread::sleep(Duration::from_millis(500));
        if hwnd() != mine || mine == 0 {
            return; // fechou
        }
        if tick % 3 == 0 {
            win::bring_to_top(mine);
        }
        let known = state().game.clone();
        match foreground_game() {
            Some(game) if game != known => switch_game(game),
            _ => {}
        }
    }
}

// ---------- atalhos globais ----------

/// (tecla virtual, repete segurando?, nome, ação)
type Hotkey = (u32, bool, &'static str, fn());
const HOTKEYS: [Hotkey; 9] = [
    (0x20, false, "Ctrl+Alt+{space}", || js("toggle", json!([]))),
    (0x25, true, "Ctrl+Alt+←", || js("seekBy", json!([-10]))),
    (0x27, true, "Ctrl+Alt+→", || js("seekBy", json!([10]))),
    (0x26, true, "Ctrl+Alt+↑", || set_opacity(opacity() + 10)),
    (0x28, true, "Ctrl+Alt+↓", || set_opacity(opacity() - 10)),
    (0x4F, false, "Ctrl+Alt+O", || {
        let on = !state().through;
        set_through(on, false)
    }),
    (0x48, false, "Ctrl+Alt+H", || win::toggle_visible(hwnd())),
    (0x4E, false, "Ctrl+Alt+N", || js("go", json!([1]))),
    (0x42, false, "Ctrl+Alt+B", || js("go", json!([-1]))),
];
static HOTKEY_THREAD: Mutex<Option<u32>> = Mutex::new(None);

/// Devolve os atalhos que outro programa já usa (esses não vão funcionar).
fn start_hotkeys() -> Vec<&'static str> {
    let mut thread = HOTKEY_THREAD.lock().unwrap();
    if thread.is_some() {
        return vec![];
    }
    let keys: Vec<(u32, bool)> = HOTKEYS.iter().map(|h| (h.0, h.1)).collect();
    let (id, failed) = win::listen_hotkeys(keys, |i| {
        if hwnd() != 0 {
            HOTKEYS[i].3()
        }
    });
    *thread = Some(id);
    failed.into_iter().map(|i| HOTKEYS[i].2).collect()
}

fn stop_hotkeys() {
    if let Some(id) = HOTKEY_THREAD.lock().unwrap().take() {
        win::end_thread_loop(id);
    }
}
