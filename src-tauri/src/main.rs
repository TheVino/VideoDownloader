//! Video Downloader. A interface é HTML/CSS/JS (web/), este programa cuida das janelas, da fila e dos arquivos, e o
//! motor (engine/) cuida do yt-dlp. O mapa está em docs/arquitetura.md.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod api;
mod engine;
mod instance;
mod media;
mod overlay;
mod paths;
mod queue;
mod skeleton;
mod store;
mod stream;
mod ui;
mod win;

use tauri::{AppHandle, WebviewUrl, WebviewWindowBuilder, WindowEvent, Wry};

const BRIDGE: &str = include_str!("bridge.js");
const BACKGROUND: tauri::webview::Color = tauri::webview::Color(0x0e, 0x0a, 0x1a, 255); // o mesmo --page do css/theme.css
/// O WebView2 abre um processo para cada função. Aqui a placa de vídeo, a rede e o áudio ficam no processo principal
/// dele, e as duas janelas dividem um só para as páginas. (Só vale a última lista de --disable-features; as três do fim
/// são as que o Tauri já pede.)
const WEBVIEW_ARGS: &str = "--in-process-gpu --renderer-process-limit=1 --enable-features=NetworkServiceInProcess2 \
    --autoplay-policy=no-user-gesture-required --disable-features=ElasticOverscroll,AudioServiceOutOfProcess,\
    msWebOOUI,msPdfOOUI,msSmartScreenProtection";

/// O que as duas janelas têm em comum. Sem moldura: a barra de título e as bordas são das páginas.
fn window(label: &str, page: &str) -> WebviewWindowBuilder<'static, Wry, AppHandle> {
    let extra = std::env::var("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS").unwrap_or_default();
    WebviewWindowBuilder::new(ui::APP.get().unwrap(), label, WebviewUrl::App(page.into()))
        .decorations(false)
        .resizable(false)
        .background_color(BACKGROUND)
        .disable_drag_drop_handler() // arrastar links para a janela é com a página
        .data_directory(paths::DATA.join("webview"))
        .additional_browser_args(&format!("{WEBVIEW_ARGS} {extra}"))
        .initialization_script(BRIDGE)
}

fn open_main() -> tauri::Result<()> {
    let state = ui::state(); // a página já nasce com os dados (window.BOOT em web/js/app.js)
    let saved = state["settings"]["window"].as_array().and_then(|r| {
        r.iter().filter_map(|n| n.as_f64().map(|n| n as i32)).collect::<Vec<_>>().try_into().ok()
    });
    let (rect, scale) = win::start_rect(saved, 900, 900);
    let [x, y, w, h] = rect.map(|n| n as f64 / scale);
    skeleton::show(state["history"].as_array().map_or(0, Vec::len) + state["pending"].as_array().map_or(0, Vec::len));
    let main = window("main", "index.html").title(ui::APP_NAME).position(x, y).inner_size(w, h)
        .initialization_script(format!("window.BOOT = {state};")).build()?;
    let hwnd = main.hwnd()?.0 as isize;
    ui::HWND.store(hwnd, std::sync::atomic::Ordering::Relaxed);
    win::move_window(hwnd, rect);
    win::round_corners(hwnd, true);
    win::add_tray(hwnd);
    Ok(())
}

fn main() {
    if instance::already_open() {
        return;
    }
    win::children_die_with_me();
    let app = tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![api::api])
        .on_window_event(|window, event| {
            if let (WindowEvent::CloseRequested { .. }, "main") = (event, window.label()) {
                ui::quit();
            }
        })
        .setup(|app| {
            let _ = ui::APP.set(app.handle().clone());
            open_main()?;
            instance::listen();
            queue::start_workers();
            Ok(())
        })
        .build(tauri::generate_context!());
    match app {
        Ok(app) => app.run(|_, _| {}),
        Err(e) => win::alert(&e.to_string()),
    }
}

