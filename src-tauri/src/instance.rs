//! Uma janela só, e os links que chegam de fora (botão do navegador, 2ª abertura do app).
use crate::{paths::DATA, ui, win};
use serde_json::{Value, json};
use std::io::{Read, Write};
use std::net::{Shutdown, TcpListener, TcpStream};
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};
use std::time::{Duration, Instant};

const PROTOCOL: &str = "videodownloader"; // videodownloader://add?url=... (botão do navegador)
/// Links recebidos na abertura (a página baixa assim que carrega).
static LINKS: Mutex<Vec<String>> = Mutex::new(Vec::new());

/// O app está fechando: não atende mais, e quem abriu agora espera a vez dele.
pub static CLOSING: AtomicBool = AtomicBool::new(false);

pub fn links() -> Value {
    json!(*LINKS.lock().unwrap())
}

/// Link vindo de fora: 'videodownloader://add?url=...' ou um http(s) direto. Qualquer outra coisa é ignorada.
fn external_url(arg: &str) -> Option<String> {
    let arg = arg.trim();
    let url = match arg.strip_prefix(PROTOCOL).and_then(|a| a.strip_prefix(':')) {
        Some(rest) => decode(rest.split_once('?')?.1.split('&').find_map(|p| p.strip_prefix("url="))?),
        None => arg.to_string(),
    };
    (url.starts_with("http://") || url.starts_with("https://")).then_some(url)
}

fn decode(text: &str) -> String {
    let (b, mut out, mut i) = (text.as_bytes(), Vec::new(), 0);
    while i < b.len() {
        let hex = (b[i] == b'%').then(|| text.get(i + 1..i + 3)).flatten().and_then(|h| u8::from_str_radix(h, 16).ok());
        out.push(hex.unwrap_or(if b[i] == b'+' { b' ' } else { b[i] }));
        i += if hex.is_some() { 3 } else { 1 };
    }
    String::from_utf8_lossy(&out).into_owned()
}

/// Se o app já está aberto: repassa o link recebido, traz a janela para a frente e devolve true. Senão, marca este
/// processo como "o" app. Se o outro ainda está abrindo ou fechando, espera ele se decidir.
pub fn already_open() -> bool {
    let arg = std::env::args().nth(1).unwrap_or_default();
    let deadline = Instant::now() + Duration::from_secs(20);
    // com outra pasta de dados (testes) é outro app: os dois podem ficar abertos
    let test = std::env::var("VIDEODOWNLOADER_DATA").unwrap_or_default();
    let name = format!("Local\\VideoDownloader{}", test.replace(['\\', '/', ':'], "_"));
    while !win::own_mutex(&name) {
        let port = std::fs::read_to_string(DATA.join("ipc.port")).ok().and_then(|p| p.trim().parse::<u16>().ok());
        if let Some(mut s) = port.and_then(|p| TcpStream::connect(("127.0.0.1", p)).ok()) {
            win::let_others_take_focus();
            let _ = s.set_read_timeout(Some(Duration::from_secs(3)));
            let sent = s.write_all(format!("{arg}\n").as_bytes()).and_then(|_| s.shutdown(Shutdown::Write));
            if sent.and_then(|_| s.read_exact(&mut [0])).is_ok() {
                return true; // só com a confirmação: ele podia estar fechando, e o clique se perderia
            }
        }
        if Instant::now() > deadline {
            return true;
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    // O WebView2 do app anterior morre um pouco depois dele e, até lá, segura o perfil: abrir agora daria erro. O arquivo
    // é apagado pelo próprio WebView2 ao sair; se sobrou de uma queda, apagar aqui funciona.
    let lock = DATA.join("webview/EBWebView/lockfile");
    while lock.exists() && std::fs::remove_file(&lock).is_err() && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(20));
    }
    LINKS.lock().unwrap().extend(external_url(&arg));
    false
}

/// Atende as próximas aberturas do app: traz a janela e baixa o link que vier.
pub fn listen() {
    std::thread::spawn(|| {
        let Ok(server) = TcpListener::bind("127.0.0.1:0") else { return };
        let _ = std::fs::create_dir_all(&*DATA);
        let _ = std::fs::write(DATA.join("ipc.port"), server.local_addr().unwrap().port().to_string());
        for mut client in server.incoming().flatten() {
            let _ = client.set_read_timeout(Some(Duration::from_secs(3)));
            let mut text = String::new();
            let _ = (&client).take(65536).read_to_string(&mut text);
            if CLOSING.load(Relaxed) || client.write_all(b"1").is_err() {
                continue;
            }
            ui::bring_back();
            if let Some(url) = external_url(&text) {
                ui::js("externalLinks", json!([[url]]));
            }
        }
    });
}

/// videodownloader://... passa a abrir o app (registro só do seu usuário).
pub fn register_protocol() {
    let exe = std::env::current_exe().unwrap_or_default().display().to_string();
    let base = format!("Software\\Classes\\{PROTOCOL}");
    win::registry_set(&base, "", "URL:Video Downloader");
    win::registry_set(&base, "URL Protocol", "");
    win::registry_set(&format!("{base}\\DefaultIcon"), "", &format!("{exe},0"));
    win::registry_set(&format!("{base}\\shell\\open\\command"), "", &format!("\"{exe}\" \"%1\""));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_only_web_links() {
        assert_eq!(external_url("videodownloader://add?url=https%3A%2F%2Fa.example%2Fv%3Fx%3D1").unwrap(), "https://a.example/v?x=1");
        assert_eq!(external_url("https://a.example/v\n").unwrap(), "https://a.example/v");
        for bad in ["videodownloader://add?url=file%3A%2F%2F%2FC%3A%2Fx.exe", "C:\\x.exe", "--flag", "", "videodownloader://add"] {
            assert_eq!(external_url(bad), None);
        }
        assert_eq!(decode("a%C3%A7%zz+b"), "aç%zz b");
    }
}
