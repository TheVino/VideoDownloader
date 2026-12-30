//! O que sobrevive entre aberturas: configurações, histórico, downloads pendentes e posições. São os mesmos arquivos
//! JSON da versão 1, então quem atualiza não perde nada.
use crate::{paths::DATA, ui, win};
use serde_json::{Map, Value, json};
use std::path::PathBuf;
use std::sync::{LazyLock, Mutex, MutexGuard};

// ponytail: histórico em JSON regravado a cada item; trocar por sqlite se crescer muito
const HISTORY_MAX: usize = 300;

pub struct Store {
    pub settings: Map<String, Value>,
    /// Itens finalizados, do mais antigo ao mais novo.
    pub history: Vec<Value>,
    /// Downloads não terminados: retomados ao reabrir.
    pub pending: Vec<Value>,
    /// Caminho do arquivo -> segundos, para faixas e capítulos (que não são itens da lista).
    pub positions: Map<String, Value>,
}

static STORE: LazyLock<Mutex<Store>> = LazyLock::new(|| {
    let mut settings = json!({
        "lang": if win::system_is_portuguese() { "pt" } else { "en" },
        "folder": crate::paths::home().join("Downloads"), "quality": "Melhor", "subs": false, "layout": "",
        "sponsor": false, "chapters": false, "normalize": false, "follows": [],
    });
    let settings = settings.as_object_mut().unwrap();
    settings.extend(object(load("settings.json")));
    Mutex::new(Store {
        settings: settings.clone(),
        history: array(load("history.json")),
        pending: array(load("pending.json")),
        positions: object(load("positions.json")),
    })
});

/// Trava os dados. Solte antes de chamar algo que também os use (ex.: `finish`).
pub fn store() -> MutexGuard<'static, Store> {
    STORE.lock().unwrap_or_else(|e| e.into_inner())
}

fn load(name: &str) -> Value {
    std::fs::read(DATA.join(name)).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or(Value::Null)
}
fn object(v: Value) -> Map<String, Value> {
    if let Value::Object(m) = v { m } else { Map::new() }
}
fn array(v: Value) -> Vec<Value> {
    if let Value::Array(a) = v { a } else { Vec::new() }
}

fn save(name: &str, data: &impl serde::Serialize) {
    let _ = std::fs::create_dir_all(&*DATA);
    let tmp = DATA.join(name).with_extension("tmp");
    // troca atômica: um crash no meio não corrompe o arquivo
    if std::fs::write(&tmp, serde_json::to_vec(data).unwrap()).is_ok() {
        let _ = std::fs::rename(&tmp, DATA.join(name));
    }
}

impl Store {
    pub fn save_settings(&self) {
        save("settings.json", &self.settings);
    }
    fn save_history(&self) {
        save("history.json", &self.history);
    }
    fn save_pending(&self) {
        save("pending.json", &self.pending);
    }
    pub fn setting(&self, key: &str) -> &Value {
        self.settings.get(key).unwrap_or(&Value::Null)
    }
    pub fn set(&mut self, key: &str, value: Value) {
        self.settings.insert(key.into(), value);
    }
    pub fn folder(&self) -> String {
        self.setting("folder").as_str().unwrap_or_default().into()
    }
    pub fn find(&self, rid: &str) -> Option<&Value> {
        self.history.iter().find(|e| e["id"] == rid)
    }
    /// O arquivo de um item, se ele ainda existe.
    pub fn file(&self, rid: &str) -> Option<PathBuf> {
        self.find(rid)?["file"].as_str().map(PathBuf::from).filter(|p| p.exists())
    }

    pub fn remove(&mut self, ids: &[String]) {
        self.history.retain(|e| !ids.iter().any(|id| e["id"] == id.as_str()));
        self.save_history();
    }

    pub fn add_pending(&mut self, job: &Value) {
        self.pending.push(job.clone());
        self.save_pending();
    }
    /// Pausado fica em pending.json (com a pasta de trabalho), para continuar depois, até com o app reaberto.
    pub fn set_paused(&mut self, rid: &str, on: bool) -> Option<Value> {
        let job = self.pending.iter_mut().find(|j| j["id"] == rid)?;
        job["paused"] = on.into();
        let job = job.clone();
        self.save_pending();
        Some(job)
    }
    pub fn drop_pending(&mut self, rid: &str) {
        self.pending.retain(|j| j["id"] != rid);
        self.save_pending();
    }
}

pub fn new_entry(rid: &str, url: &Value, title: &str, thumb: &Value, params: &Value) -> Value {
    json!({"id": rid, "url": url, "title": title, "thumb": thumb, "file": null, "params": params, "date": win::now()})
}

/// Os arquivos de um item: o principal e as outras partes (capítulos, playlist), sem repetir.
pub fn entry_files(entry: &Value) -> Vec<PathBuf> {
    let mut files: Vec<PathBuf> = entry["file"].as_str().map(PathBuf::from).into_iter().collect();
    for f in entry["files"].as_array().into_iter().flatten().filter_map(Value::as_str).map(PathBuf::from) {
        if !files.contains(&f) {
            files.push(f);
        }
    }
    files
}

/// Bytes do que foi baixado (todas as partes), ou nulo.
pub fn file_size(entry: &Value) -> Value {
    match entry_files(entry).iter().filter_map(|p| p.metadata().ok()).map(|m| m.len()).sum::<u64>() {
        0 => Value::Null,
        n => n.into(),
    }
}

/// Registra o fim de um trabalho (done, fail ou skipped) e avisa a interface.
/// `detail`: mensagem ou lista de mensagens, como chaves de web/js/i18n.js ("chave" ou ["chave", {variáveis}]).
pub fn finish(mut entry: Value, state: &str, detail: Value) {
    entry["state"] = state.into();
    entry["detail"] = detail;
    if state == "done" {
        entry["size"] = file_size(&entry);
    }
    let english = {
        let mut s = store();
        s.history.push(entry.clone());
        let extra = s.history.len().saturating_sub(HISTORY_MAX);
        s.history.drain(..extra);
        s.save_history();
        s.setting("lang") == "en"
    };
    if state == "fail" {
        ui::mark_error(true);
    }
    ui::js("rowFinish", json!([entry]));
    let title = match (state, english) {
        ("done", true) => "Done",
        ("done", false) => "Concluído",
        ("fail", true) => "Failed",
        ("fail", false) => "Falhou",
        _ => return,
    };
    ui::notify(title, entry["title"].as_str().unwrap_or_default());
}

/// Onde parou. Perto do fim conta como assistido (e a próxima vez começa do início). Avisa a linha da lista.
pub fn save_position(rid: &str, seconds: f64, duration: f64) -> f64 {
    let watched = duration > 0.0 && seconds > duration - 5.0;
    let pos = if watched { 0.0 } else { seconds };
    let seen = {
        let mut s = store();
        let Some(entry) = s.history.iter_mut().find(|e| e["id"] == rid) else { return pos };
        entry["pos"] = pos.into();
        if duration > 0.0 {
            entry["dur"] = duration.into();
        }
        entry["watched"] = (watched || entry["watched"] == true).into();
        let seen = json!({"pos": pos, "dur": entry["dur"], "watched": entry["watched"]});
        s.save_history();
        seen
    };
    ui::js("rowSeen", json!([rid, seen]));
    pos
}

pub fn save_file_position(path: &str, seconds: f64, duration: f64) -> f64 {
    let pos = if duration > 0.0 && seconds > duration - 5.0 { 0.0 } else { seconds };
    let mut s = store();
    s.positions.insert(path.into(), pos.into());
    save("positions.json", &s.positions);
    pos
}
