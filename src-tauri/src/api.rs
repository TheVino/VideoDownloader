//! A ponte com a interface: api().nome(...) nas páginas (web/js) chega aqui. Só valida e delega; a lógica fica nos
//! módulos. Mensagens para a interface são chaves de web/js/i18n.js: "chave" ou ["chave", {variáveis}].
use crate::{engine, instance, media, overlay, paths, queue, skeleton, store, store::store, stream, ui, win};
use regex::Regex;
use serde_json::{Value, json};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};
use std::time::Duration;
use tauri::WebviewWindow;

const NOT_FOUND: &str = "msg.notFound";
const DOWNLOAD_PAGE: &str = "https://github.com/TheVino/VideoDownloader/releases/latest";
const REMEMBERED: [&str; 6] = ["quality", "subs", "layout", "sponsor", "chapters", "normalize"]; // viram o padrão
static RESUMED: AtomicBool = AtomicBool::new(false);

#[tauri::command(async)]
pub fn api(window: WebviewWindow, name: String, args: Vec<Value>) -> Result<Value, String> {
    let arg = |i: usize| args.get(i).cloned().unwrap_or_default();
    let text = |i: usize| arg(i).as_str().unwrap_or_default().to_string();
    let number = |i: usize| arg(i).as_f64().unwrap_or(0.0);
    let on = |i: usize| arg(i) == true;
    let list = |i: usize| -> Vec<String> {
        arg(i).as_array().into_iter().flatten().filter_map(Value::as_str).map(Into::into).collect()
    };
    let rect = || [0, 1, 2, 3].map(|i| number(i) as i32);
    let file = |i: usize| store().file(&text(i));

    Ok(match name.as_str() {
        // ---------- início ----------
        "page_ready" => {
            if window.label() == "main" {
                skeleton::hide();
                std::thread::spawn(|| {
                    std::thread::sleep(Duration::from_secs(2));
                    win::end_crash_reporter();
                });
            }
            Value::Null
        }
        "init" => ui::state(),
        "resume" => {
            // chamado pela página depois de criar as linhas; se ela for recarregada, não repete
            if !RESUMED.swap(true, Relaxed) {
                queue::resume();
            }
            Value::Null
        }
        "seen" => done(ui::mark_error(false)),

        // ---------- downloads ----------
        "download" => download(&arg(0), &arg(1)),
        "retry" => done(retry(&text(0), on(1))),
        "cancel" => done(queue::cancel(&text(0))),
        "pause" => done(queue::pause(&text(0))),
        "unpause" => done(queue::unpause(&text(0))),
        "bump" => done(queue::bump(&text(0))),
        "forget" => done(store().remove(&list(0))),
        "preview" => engine::call("preview", json!({"url": text(0)}))?,
        "search" => engine::call("search", json!({"query": text(0)}))?,

        // ---------- canais acompanhados ----------
        "follow" => follow(&text(0))?,
        "follows" => store().setting("follows").clone(),
        "unfollow" => {
            let mut s = store();
            if let Some(follows) = s.settings.get_mut("follows").and_then(Value::as_array_mut) {
                follows.retain(|f| f["url"] != text(0).as_str());
            }
            done(s.save_settings())
        }

        // ---------- arquivos ----------
        "play" => json!(file(0).and_then(|p| overlay::media_url(&p))),
        "save_position" => json!(store::save_position(&text(0), number(1), number(2))),
        "chapters" => existing(&text(0)).map_or(json!([]), |p| media::chapters(&p)),
        "subtitles" => existing(&text(0)).map_or(json!([]), |p| media::subtitles(&p)),
        "snapshot" => match file(0) {
            None => NOT_FOUND.into(),
            Some(path) if media::snapshot(&path, number(1)) => "msg.snapshot".into(),
            Some(_) => "msg.snapshotFailed".into(),
        },
        "cut" => {
            let (start, end, gif) = (number(2), number(3), on(4));
            let entry = store().find(&text(0)).cloned();
            match (file(0), entry) {
                (Some(_), Some(_)) if gif && end - start > 30.0 => "msg.gifTooLong".into(),
                (Some(path), Some(entry)) => {
                    let rid = text(1);
                    std::thread::spawn(move || media::cut(entry, path, rid, start, end, gif));
                    Value::Null
                }
                _ => NOT_FOUND.into(),
            }
        }
        "compress" => compress(&text(0), text(1), number(2), on(3)),
        "trash" => done(trash(&list(0))),
        "reveal" => file(0).map_or(NOT_FOUND.into(), |p| done(win::reveal(&p))),
        "copy_file" => file(0).map_or(NOT_FOUND.into(), |p| {
            win::copy_file(&p);
            "msg.copied".into()
        }),
        "choose_folder" => {
            let current = store().folder(); // fora da chamada: senão os dados ficam travados com a janela aberta
            let picked = win::choose_folder(ui::hwnd(), &current);
            let mut s = store();
            if let Some(folder) = picked {
                s.set("folder", folder.into());
                s.save_settings();
            }
            s.folder().into()
        }
        "open_folder" => done(win::open_outside(Path::new(&store().folder()))),

        // ---------- área de transferência, idioma e botão do navegador ----------
        "paste" => win::paste_text().into(),
        "set_lang" => {
            {
                let mut s = store();
                s.set("lang", arg(0));
                s.save_settings();
            }
            done(overlay::set_language(&text(0)))
        }
        "browser_button" => {
            instance::register_protocol();
            done(win::open_outside(&paths::ROOT.join("web").join("bookmarklet.html")))
        }

        "open_download" => done(win::open_outside(Path::new(DOWNLOAD_PAGE))),

        // ---------- janela (barra de título própria do index.html) ----------
        "window_rect" => json!(win::window_rect(ui::hwnd())),
        "window_place" => done(win::move_window(ui::hwnd(), rect())),
        "window_minimize" => done(drop(window.minimize())),
        "window_toggle_max" => ui::toggle_maximize().into(),
        "window_restore_at" => json!(ui::restore_at(number(0), number(1))),
        "window_close" => ui::quit(),

        // ---------- mini-player ----------
        "open_overlay" => overlay::open_items(overlay::queue_for(&text(0)), Some(number(1)), false),
        "watch" => match stream::item(&text(0)) {
            Ok(item) => overlay::open_items(vec![item], None, false),
            Err(e) => json!(["msg.openFailed", {"error": e.chars().take(120).collect::<String>()}]),
        },
        "overlay_item" => overlay::info(),
        "overlay_go" => overlay::go(number(0) as i64, &arg(1)).into(),
        "overlay_save" => json!(overlay::save_position(&arg(0))),
        "overlay_mode" => done(overlay::set_mode(text(0) == "music")),
        "overlay_auto" => {
            let mut s = store();
            s.set("auto_through", arg(0));
            done(s.save_settings())
        }
        "overlay_rect" => json!(overlay::rect()),
        "overlay_place" => done(overlay::place(rect())),
        "overlay_opacity" => done(overlay::set_opacity(number(0) as i64)),
        "overlay_through" => done(overlay::set_through(on(0), false)),
        "overlay_corner" => done(overlay::next_corner()),
        "overlay_close" => {
            overlay::save_position(&arg(0));
            done(overlay::close())
        }
        "overlay_back" => {
            // volta para o app; se o item é da lista, abre o player no mesmo ponto
            let rid = overlay::info()["item"]["rid"].clone();
            let pos = overlay::save_position(&arg(0));
            overlay::close();
            ui::bring_back();
            if rid.is_string() {
                ui::js("resumeAt", json!([rid, pos]));
            }
            Value::Null
        }
        _ => return Err(format!("api.{name}?")),
    })
}

fn done(_: ()) -> Value {
    Value::Null
}

fn existing(path: &str) -> Option<PathBuf> {
    Some(PathBuf::from(path)).filter(|p| !path.is_empty() && p.exists())
}

/// '80', '1:20' ou '0:01:20' -> segundos; vazio -> None.
fn parse_time(text: &str) -> Result<Option<f64>, String> {
    let text = text.trim();
    if text.is_empty() {
        return Ok(None);
    }
    if !Regex::new(r"^\d+(\.\d+)?(:\d+(\.\d+)?){0,2}$").unwrap().is_match(text) {
        return Err(text.into());
    }
    Ok(Some(text.split(':').fold(0.0, |total, part| total * 60.0 + part.parse::<f64>().unwrap_or(0.0))))
}

fn download(items: &Value, options: &Value) -> Value {
    let time = |key: &str| parse_time(options[key].as_str().unwrap_or_default());
    let (start, end) = match (time("from"), time("to")) {
        (Ok(start), Ok(end)) => (start, end),
        (Err(bad), _) | (_, Err(bad)) => return json!(["msg.badTime", {"value": bad}]),
    };
    if start.zip(end).is_some_and(|(start, end)| end <= start) {
        return "msg.rangeOrder".into();
    }
    let mut params = json!({"playlist": options["playlist"], "start": start, "end": end, "watch": options["watch"] == true});
    {
        let mut s = store();
        for key in REMEMBERED {
            params[key] = options[key].clone();
            s.set(key, options[key].clone());
        }
        s.save_settings();
        params["folder"] = s.folder().into();
    }
    for it in items.as_array().into_iter().flatten() {
        queue::enqueue(json!({"id": it["id"], "url": it["url"], "params": params}), true);
    }
    Value::Null
}

/// "Tentar de novo" (falhou) ou "Baixar mesmo assim" (já baixado: `force`).
fn retry(rid: &str, force: bool) {
    let job = {
        let mut s = store();
        let Some(entry) = s.find(rid).cloned() else { return };
        s.remove(&[rid.into()]);
        let mut params = entry["params"].clone();
        if !params.is_object() {
            params = json!({"quality": s.setting("quality"), "playlist": false, "subs": false, "start": null, "end": null,
                            "folder": s.folder(), "layout": ""});
        }
        params["force"] = force.into();
        json!({"id": rid, "url": entry["url"], "params": params})
    };
    queue::enqueue(job, true);
}

fn follow(url: &str) -> Result<Value, String> {
    let channel = Regex::new(r"youtube\.com/(@[^/?#]+|channel/[^/?#]+|c/[^/?#]+|user/[^/?#]+)/?$").unwrap();
    // canal: a aba de vídeos, do mais novo para o mais antigo
    let url = if channel.is_match(url) { format!("{}/videos", url.trim_end_matches('/')) } else { url.into() };
    let (known, quality) = {
        let s = store();
        let known = s.setting("follows").as_array().into_iter().flatten().find(|f| f["url"] == url.as_str()).cloned();
        (known, s.setting("quality").clone())
    };
    if let Some(f) = known {
        return Ok(json!({"title": f["title"], "already": true}));
    }
    let added = engine::call("follow", json!({"url": url, "quality": quality}))?;
    let title = added["title"].clone();
    let mut s = store();
    if let Some(follows) = s.settings.entry("follows").or_insert(json!([])).as_array_mut() {
        follows.push(added);
    }
    s.save_settings();
    Ok(json!({"title": title, "already": false}))
}

/// Reduzir. Se nem apertando couber, devolve {"split": partes} sem começar: a interface explica e pergunta, e chama de
/// novo com `split`.
fn compress(rid: &str, new_id: String, mb: f64, split: bool) -> Value {
    let (path, entry) = {
        let s = store();
        (s.file(rid), s.find(rid).cloned())
    };
    let (Some(path), Some(entry)) = (path, entry) else { return NOT_FOUND.into() };
    let size = path.metadata().map_or(0, |m| m.len());
    if size as f64 <= mb * 1e6 {
        return json!(["msg.alreadySmall", {"bytes": size, "mb": mb}]);
    }
    let duration = media::duration(&path);
    let parts = media::parts_needed(duration, mb);
    if parts > 1 && !split {
        return json!({"split": parts, "minutes": (duration / parts as f64 / 60.0).round().max(1.0)});
    }
    std::thread::spawn(move || media::compress(entry, path, new_id, mb, parts.max(1)));
    Value::Null
}

/// Manda os arquivos dos itens para a Lixeira (dá para recuperar) e tira os itens da lista.
fn trash(ids: &[String]) {
    for rid in ids {
        let Some(entry) = store().find(rid).cloned() else { continue };
        for path in store::entry_files(&entry).iter().filter(|p| p.exists()) {
            win::trash(path);
        }
        for part in entry["files"].as_array().into_iter().flatten().filter_map(Value::as_str) {
            if let Some(folder) = Path::new(part).parent() {
                let _ = std::fs::remove_dir(folder); // pasta dos capítulos: só sai se ficou vazia
            }
        }
    }
    store().remove(ids);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_times() {
        for (text, seconds) in [("80", 80.0), ("1:20", 80.0), ("0:01:20", 80.0), (" 1.5 ", 1.5)] {
            assert_eq!(parse_time(text), Ok(Some(seconds)));
        }
        assert_eq!(parse_time(""), Ok(None));
        for bad in ["abc", "1:2:3:4", "-5", "1:"] {
            assert!(parse_time(bad).is_err());
        }
    }
}
