//! A janela principal e o que fala com ela: chamar funções das páginas, maximizar, progresso no ícone da barra de
//! tarefas e notificações.
use crate::{overlay, store::store, win};
use serde_json::{Value, json};
use std::collections::HashMap;
use std::sync::atomic::{AtomicBool, AtomicIsize, Ordering::Relaxed};
use std::sync::{LazyLock, Mutex, OnceLock};
use tauri::window::{ProgressBarState, ProgressBarStatus};
use tauri::{AppHandle, Manager, WebviewWindow};

pub const APP_NAME: &str = "Video Downloader";
pub static APP: OnceLock<AppHandle> = OnceLock::new();
pub static HWND: AtomicIsize = AtomicIsize::new(0);
/// Algo falhou desde a última vez que você olhou o app (o ícone fica vermelho).
static FAILED: AtomicBool = AtomicBool::new(false);
/// id -> fração dos trabalhos ativos (downloads, conversões).
static PROGRESS: LazyLock<Mutex<HashMap<String, f64>>> = LazyLock::new(Default::default);
/// Maximizada: o retângulo para onde voltar.
static RESTORE: Mutex<Option<[i32; 4]>> = Mutex::new(None);

pub fn window(label: &str) -> Option<WebviewWindow> {
    APP.get()?.get_webview_window(label)
}
pub fn hwnd() -> isize {
    HWND.load(Relaxed)
}

/// Chama uma função de uma página: call("main", "rowState", [id, "busy", "..."]).
pub fn call(label: &str, function: &str, args: Value) {
    if let Some(w) = window(label) {
        let args: Vec<String> = args.as_array().into_iter().flatten().map(Value::to_string).collect();
        let _ = w.eval(format!("{function}({})", args.join(", ")));
    }
}
/// Chama uma função de web/js/app.js.
pub fn js(function: &str, args: Value) {
    call("main", function, args);
}

/// O que a interface precisa para nascer pronta.
pub fn state() -> Value {
    let mut s = store();
    for e in s.history.iter_mut().filter(|e| e["state"] == "done" && e.get("size").is_none()) {
        e["size"] = crate::store::file_size(e); // downloads de antes de o tamanho ser guardado
    }
    let pending: Vec<Value> =
        s.pending.iter().map(|j| json!({"id": j["id"], "url": j["url"], "paused": j["paused"] == true})).collect();
    json!({"settings": s.settings, "history": s.history, "pending": pending, "external": crate::instance::links(),
           "version": env!("CARGO_PKG_VERSION")})
}

// ---------- barra de título própria: maximizar e restaurar ----------
// A janela não tem a moldura do Windows. Maximizar pelo Windows cobriria a barra de tarefas, então o app mesmo leva a
// janela para a área útil do monitor e lembra para onde voltar.

/// Devolve true se ficou maximizada.
pub fn toggle_maximize() -> bool {
    let mut restore = RESTORE.lock().unwrap();
    if let Some(rect) = restore.take() {
        win::move_window(hwnd(), rect);
        win::round_corners(hwnd(), true);
        return false;
    }
    *restore = Some(win::window_rect(hwnd()));
    win::move_window(hwnd(), win::monitor(hwnd()).1);
    win::round_corners(hwnd(), false);
    true
}

/// Arrastou a janela maximizada: volta ao tamanho normal, centralizada embaixo do mouse.
pub fn restore_at(x: f64, y: f64) -> [i32; 4] {
    let [_, _, w, h] = RESTORE.lock().unwrap().take().unwrap_or_else(|| win::window_rect(hwnd()));
    let rect = [x as i32 - w / 2, (y - 18.0 * win::scale(hwnd())) as i32, w, h];
    win::move_window(hwnd(), rect);
    win::round_corners(hwnd(), true);
    rect
}

/// Reabre no mesmo lugar e tamanho. Minimizada ou maximizada pelo Windows: fica o que já estava guardado.
pub fn remember_window() {
    let rect = RESTORE.lock().unwrap().or_else(|| win::is_normal(hwnd()).then(|| win::window_rect(hwnd())));
    if let Some(rect) = rect {
        let mut s = store();
        s.set("window", json!(rect));
        s.save_settings();
    }
}

pub fn bring_back() {
    if let Some(w) = window("main") {
        let _ = w.unminimize();
        let _ = w.set_focus();
    }
}

/// Fecha tudo na hora: o que o app abriu vai junto (win::children_die_with_me).
pub fn quit() -> ! {
    crate::instance::CLOSING.store(true, Relaxed);
    remember_window();
    win::remove_tray();
    overlay::close();
    crate::media::stop_all();
    win::end_me()
}

// ---------- progresso no ícone da barra de tarefas ----------

/// Média dos trabalhos ativos; sem nenhum, vermelho se algo falhou desde a última vez que você olhou o app.
fn update_taskbar() {
    let values: Vec<f64> = PROGRESS.lock().unwrap().values().copied().collect();
    let average = values.iter().sum::<f64>() / values.len().max(1) as f64;
    let (status, progress) = match (values.is_empty(), average > 0.0) {
        (false, true) => (ProgressBarStatus::Normal, average * 100.0),
        (false, false) => (ProgressBarStatus::Indeterminate, 0.0),
        _ if FAILED.load(Relaxed) => (ProgressBarStatus::Error, 100.0),
        _ => (ProgressBarStatus::None, 0.0),
    };
    if let Some(w) = window("main") {
        let _ = w.set_progress_bar(ProgressBarState { status: Some(status), progress: Some(progress as u64) });
    }
}
pub fn set_progress(rid: &str, value: f64) {
    PROGRESS.lock().unwrap().insert(rid.into(), value);
    update_taskbar();
}
pub fn drop_progress(rid: &str) {
    PROGRESS.lock().unwrap().remove(rid);
    update_taskbar();
}
pub fn mark_error(failed: bool) {
    FAILED.store(failed, Relaxed);
    update_taskbar();
}

/// Notificação do Windows, só quando o app não está em primeiro plano.
pub fn notify(title: &str, text: &str) {
    if win::foreground() != hwnd() {
        win::balloon(title, text);
    }
}
