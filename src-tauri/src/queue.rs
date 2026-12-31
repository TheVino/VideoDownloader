//! A fila de downloads: três por vez, com pausa, "baixar a seguir" e retomada ao reabrir. Quem baixa é o motor.
use crate::{engine, overlay, store, store::store, ui, win};
use serde_json::{Value, json};
use std::collections::{HashSet, VecDeque};
use std::path::PathBuf;
use std::sync::{Condvar, LazyLock, Mutex, MutexGuard};

const WORKERS: usize = 3;

static WAITING: LazyLock<Mutex<VecDeque<Value>>> = LazyLock::new(Default::default);
static WAKE: Condvar = Condvar::new();
/// Ids cancelados pelo "×". Downloads na fila e conversões olham isto para parar.
static CANCELLED: LazyLock<Mutex<HashSet<String>>> = LazyLock::new(Default::default);

fn waiting() -> MutexGuard<'static, VecDeque<Value>> {
    WAITING.lock().unwrap_or_else(|e| e.into_inner())
}
pub fn cancelled() -> MutexGuard<'static, HashSet<String>> {
    CANCELLED.lock().unwrap_or_else(|e| e.into_inner())
}
fn id(job: &Value) -> &str {
    job["id"].as_str().unwrap_or_default()
}

pub fn start_workers() {
    for _ in 0..WORKERS {
        std::thread::spawn(|| loop {
            let job = {
                let mut w = waiting();
                loop {
                    match w.pop_front() {
                        Some(job) => break job,
                        None => w = WAKE.wait(w).unwrap_or_else(|e| e.into_inner()),
                    }
                }
            };
            let rid = id(&job).to_string();
            let skip = cancelled().contains(&rid);
            let paused = !skip && {
                let _awake = win::KeepAwake::new();
                run(&job)
            };
            cancelled().remove(&rid);
            if paused {
                store().set_paused(&rid, true);
            } else {
                store().drop_pending(&rid);
            }
        });
    }
}

/// Um download do começo ao fim. Devolve true se foi pausado.
fn run(job: &Value) -> bool {
    let (rid, params) = (id(job), &job["params"]);
    ui::set_progress(rid, 0.0);
    let result = engine::call("download", json!({"rid": rid, "url": job["url"], "params": params}));
    ui::drop_progress(rid);
    let r = result.unwrap_or_else(|e| json!({"state": "fail", "detail": e, "url": job["url"]}));
    let state = r["state"].as_str().unwrap_or("fail");
    match state {
        "paused" => {
            ui::js("rowState", json!([rid, "paused", "verb.paused"]));
            return true;
        }
        "cancelled" => return false,
        "nothing" => {
            ui::js("rowRemove", json!([rid])); // acompanhando, e nada novo: nem aparece na lista
            return false;
        }
        _ => {}
    }
    let (mut title, mut thumb) = (r["title"].clone(), r["thumb"].clone());
    if title.is_null() {
        // já baixado antes: o motor nem consultou o site, mas o histórico pode saber o título
        let s = store();
        // o mais antigo: os recortes feitos depois têm o mesmo link, mas outro título
        let before = s.history.iter().find(|e| e["url"] == r["url"] && e["title"] != e["url"]);
        title = before.map_or(r["url"].clone(), |e| e["title"].clone());
        thumb = before.map_or(Value::Null, |e| e["thumb"].clone());
    }
    let mut entry = store::new_entry(rid, &r["url"], title.as_str().unwrap_or_default(), &thumb, params);
    entry["file"] = r["file"].clone();
    if r["files"].is_array() {
        entry["files"] = r["files"].clone();
    }
    store::finish(entry.clone(), state, r["detail"].clone());
    if state == "done" && params["watch"] == true && entry["file"].is_string() {
        overlay::watch_after(&entry);
    }
    false
}

/// Coloca na fila. `remember`: grava em pending.json para retomar se o app fechar no meio.
pub fn enqueue(job: Value, remember: bool) {
    if remember {
        store().add_pending(&job);
    }
    waiting().push_back(job);
    WAKE.notify_one();
}

fn take(rid: &str) -> Option<Value> {
    let mut w = waiting();
    let at = w.iter().position(|j| id(j) == rid)?;
    w.remove(at)
}

/// "Baixar a seguir": passa para o começo da fila.
pub fn bump(rid: &str) {
    if let Some(job) = take(rid) {
        waiting().push_front(job);
        WAKE.notify_one();
    }
}

/// Na fila: sai dela. Baixando: o motor para na próxima atualização, e `run` avisa a interface.
pub fn pause(rid: &str) {
    if take(rid).is_some() {
        store().set_paused(rid, true);
        ui::js("rowState", json!([rid, "paused", "verb.paused"]));
    } else {
        engine::stop(rid, "pause");
    }
}

pub fn unpause(rid: &str) {
    let job = store().set_paused(rid, false);
    if let Some(job) = job {
        ui::js("rowState", json!([rid, "queued", "verb.queued"]));
        enqueue(job, false);
    }
}

pub fn cancel(rid: &str) {
    cancelled().insert(rid.into());
    engine::stop(rid, "cancel");
    // pausado: não está rodando, então apaga aqui o que já tinha baixado
    let job = store().pending.iter().find(|j| id(j) == rid && j["paused"] == true).cloned();
    if let Some(job) = job {
        store().drop_pending(rid);
        let folder = PathBuf::from(job["params"]["folder"].as_str().unwrap_or_default());
        let short: String = rid.chars().take(8).collect();
        if folder.is_absolute() && !short.is_empty() {
            let _ = std::fs::remove_dir_all(folder.join(format!(".vd-{short}"))); // o mesmo nome de engine: stage_dir
        }
        cancelled().remove(rid);
    }
}

/// Ao abrir o app: recoloca na fila o que ficou pendente e procura vídeos novos do que você acompanha.
pub fn resume() {
    let (pending, follows, folder) = {
        let s = store();
        (s.pending.clone(), s.setting("follows").as_array().cloned().unwrap_or_default(), s.folder())
    };
    for job in pending.into_iter().filter(|j| j["paused"] != true) {
        enqueue(job, false);
    }
    for f in follows {
        let rid = uuid::Uuid::new_v4().to_string();
        ui::js("rowNew", json!([rid, f["title"], null, "verb.checkingNew"]));
        let channel = f["channel"] == true;
        let params = json!({"quality": f["quality"], "playlist": true, "subs": false, "start": null, "end": null,
            "folder": folder, "layout": if channel { "canal" } else { "playlist" },
            "follow": if channel { "channel" } else { "playlist" }});
        enqueue(json!({"id": rid, "url": f["url"], "params": params}), false);
    }
}
