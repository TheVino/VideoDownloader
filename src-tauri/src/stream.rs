//! Assistir sem baixar: o ffmpeg junta vídeo + áudio do site em tempo real, sem recodificar, e um servidor local
//! entrega o resultado ao mini-player.
use crate::{engine, media};
use serde_json::{Value, json};
use std::collections::HashMap;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::process::Stdio;
use std::sync::{LazyLock, Mutex};

/// id -> [(endereço, cabeçalhos)]
static STREAMS: LazyLock<Mutex<HashMap<String, Value>>> = LazyLock::new(Default::default);
static PORT: LazyLock<u16> = LazyLock::new(|| {
    let server = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = server.local_addr().unwrap().port();
    std::thread::spawn(move || {
        for client in server.incoming().flatten() {
            std::thread::spawn(move || serve(client));
        }
    });
    port
});

/// Extrai o vídeo e registra no servidor local. Devolve um item da fila do mini-player.
pub fn item(url: &str) -> Result<Value, String> {
    let mut info = engine::call("stream", json!({"url": url}))?;
    let id = uuid::Uuid::new_v4().simple().to_string();
    STREAMS.lock().unwrap().insert(id.clone(), info["inputs"].take());
    Ok(json!({"key": format!("stream:{id}"), "rid": null, "title": info["title"], "poster": info["poster"],
              "src": format!("http://127.0.0.1:{}/stream?id={id}", *PORT), "kind": "video", "stream": true,
              "duration": info["duration"]}))
}

/// GET /stream?id=..&t=segundos -> MP4 fragmentado, tocável enquanto chega. Pular = pedir de novo com outro t.
fn serve(mut client: TcpStream) {
    let mut request = Vec::new();
    let mut chunk = [0; 4096];
    while !request.windows(4).any(|w| w == b"\r\n\r\n") {
        match client.read(&mut chunk) {
            Ok(n) if n > 0 && request.len() < 65536 => request.extend_from_slice(&chunk[..n]),
            _ => return,
        }
    }
    let request = String::from_utf8_lossy(&request);
    let query = request.split_whitespace().nth(1).and_then(|p| p.split_once('?')).map_or("", |p| p.1);
    let param = |name: &str| query.split('&').filter_map(|p| p.split_once('=')).find(|p| p.0 == name).map(|p| p.1.to_string());
    let inputs = param("id").and_then(|id| STREAMS.lock().unwrap().get(&id).cloned());
    let Some(inputs) = inputs.as_ref().and_then(Value::as_array) else {
        let _ = client.write_all(b"HTTP/1.0 404 Not Found\r\n\r\n");
        return;
    };
    let start = param("t").and_then(|t| t.parse::<f64>().ok()).unwrap_or(0.0).to_string();
    let mut cmd = media::ffmpeg();
    cmd.args(["-v", "error"]);
    for input in inputs {
        let headers: String = input[1].as_object().into_iter().flatten()
            .map(|(k, v)| format!("{k}: {}\r\n", v.as_str().unwrap_or_default())).collect();
        cmd.args(["-ss", &start, "-headers", &headers, "-i", input[0].as_str().unwrap_or_default()]);
    }
    cmd.args(["-map", "0:v:0?", "-map", &format!("{}:a:0?", inputs.len() - 1), "-c", "copy", "-f", "mp4"])
        .args(["-movflags", "frag_keyframe+empty_moov+default_base_moof", "pipe:1"])
        .stdout(Stdio::piped()).stderr(Stdio::null());
    let Ok(mut child) = cmd.spawn() else { return };
    let head = "HTTP/1.0 200 OK\r\nContent-Type: video/mp4\r\nAccess-Control-Allow-Origin: *\r\n\r\n";
    if client.write_all(head.as_bytes()).is_ok() {
        let _ = std::io::copy(&mut child.stdout.take().unwrap(), &mut client); // para se o player fechar ou pular
    }
    let _ = child.kill();
    let _ = child.wait();
}
