//! O motor de downloads (engine/, em Python por causa do yt-dlp): liga quando alguém precisa, atende tudo num processo
//! só e desliga depois de um tempo parado. A conversa está descrita em engine/bridge.py.
use crate::{paths, ui};
use serde_json::{Value, json};
use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::os::windows::process::CommandExt;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{Sender, channel};
use std::sync::{LazyLock, Mutex, MutexGuard};
use std::time::{Duration, Instant};

const IDLE: Duration = Duration::from_secs(60);
const STOPPED: &str = "msg.engineStopped";

#[derive(Default)]
struct Engine {
    input: Option<ChildStdin>,
    /// Qual ligada é esta: as threads de uma ligada anterior percebem que não é mais com elas.
    generation: u64,
    calls: HashMap<u64, Sender<Result<Value, String>>>,
    last_id: u64,
    idle_since: Option<Instant>,
    /// Chegou um yt-dlp novo: desliga assim que puder, para a próxima ligada já usar.
    restart: bool,
}

static ENGINE: LazyLock<Mutex<Engine>> = LazyLock::new(Default::default);

fn engine() -> MutexGuard<'static, Engine> {
    ENGINE.lock().unwrap_or_else(|e| e.into_inner())
}

/// Pede algo ao motor e espera a resposta.
pub fn call(op: &str, args: Value) -> Result<Value, String> {
    let (tx, rx) = channel();
    {
        let mut e = engine();
        e.last_id += 1;
        let request = json!({"id": e.last_id, "op": op, "args": args});
        if e.input.is_none() || !write(&mut e, &request) {
            start(&mut e)?;
            if !write(&mut e, &request) {
                return Err(STOPPED.into());
            }
        }
        let id = e.last_id;
        e.calls.insert(id, tx);
        e.idle_since = None;
    }
    rx.recv().unwrap_or_else(|_| Err(STOPPED.into()))
}

/// Para um download em andamento: "pause" (guarda o que já baixou) ou "cancel".
pub fn stop(rid: &str, how: &str) {
    let mut e = engine();
    if e.input.is_some() {
        write(&mut e, &json!({"id": 0, "op": "stop", "args": {"rid": rid, "how": how}}));
    }
}

fn write(e: &mut Engine, message: &Value) -> bool {
    e.input.as_mut().is_some_and(|i| i.write_all(format!("{message}\n").as_bytes()).and_then(|_| i.flush()).is_ok())
}

fn command() -> Command {
    #[cfg(debug_assertions)]
    {
        let python = std::env::var_os("VIDEODOWNLOADER_PYTHON").map(Into::into);
        let mut c = Command::new(python.unwrap_or_else(|| paths::ROOT.join(".venv/Scripts/python.exe")));
        c.args(["-m", "engine"]).current_dir(&*paths::ROOT);
        c
    }
    #[cfg(not(debug_assertions))]
    Command::new(paths::ROOT.join("engine/Video Downloader Engine.exe"))
}

fn start(e: &mut Engine) -> Result<(), String> {
    let mut child = command()
        .env("VIDEODOWNLOADER_BIN", paths::ROOT.join("bin"))
        .env("VIDEODOWNLOADER_DATA", &*paths::DATA)
        .env("PYTHONUTF8", "1")
        .creation_flags(0x0800_0000) // CREATE_NO_WINDOW
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|_| STOPPED.to_string())?;
    let first = e.generation == 0;
    e.generation += 1;
    e.calls.clear();
    e.restart = false;
    e.input = child.stdin.take();
    let generation = e.generation;
    std::thread::spawn(move || listen(child, generation));
    std::thread::spawn(move || stop_when_idle(generation));
    if first {
        std::thread::spawn(|| {
            std::thread::sleep(Duration::from_secs(20)); // não disputa a rede com o que a pessoa acabou de pedir
            if call("update", json!({})) == Ok(Value::Bool(true)) {
                engine().restart = true;
                ui::js("notify", json!(["msg.ytdlpUpdated"]));
            }
        });
    }
    Ok(())
}

fn listen(mut child: Child, generation: u64) {
    for line in BufReader::new(child.stdout.take().unwrap()).lines().map_while(Result::ok) {
        let Ok(mut m) = serde_json::from_str::<Value>(&line) else { continue };
        if let Some(function) = m["js"].as_str() {
            if function == "rowProgress" {
                ui::set_progress(m["args"][0].as_str().unwrap_or_default(), m["args"][1].as_f64().unwrap_or(0.0));
            }
            ui::js(function, m["args"].clone());
            continue;
        }
        let mut e = engine();
        if let Some(tx) = m["id"].as_u64().and_then(|id| e.calls.remove(&id)) {
            let _ = tx.send(match m["error"].as_str() {
                Some(error) => Err(error.into()),
                None => Ok(m["result"].take()),
            });
        }
        if e.calls.is_empty() {
            e.idle_since = Some(Instant::now());
        }
    }
    let _ = child.wait();
    let mut e = engine();
    if e.generation == generation {
        e.input = None;
        e.calls.clear(); // quem esperava resposta recebe STOPPED
    }
}

fn stop_when_idle(generation: u64) {
    loop {
        std::thread::sleep(Duration::from_secs(2));
        let mut e = engine();
        if e.generation != generation || e.input.is_none() {
            return;
        }
        let limit = if e.restart { Duration::ZERO } else { IDLE };
        if e.calls.is_empty() && e.idle_since.is_some_and(|t| t.elapsed() >= limit) {
            e.input = None; // fechar a entrada é o aviso para ele sair
            return;
        }
    }
}
