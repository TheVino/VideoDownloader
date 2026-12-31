//! Conversões pedidas na lista e no player, com o ffmpeg: cortar, GIF, reduzir, foto do quadro, capítulos e legendas.
use crate::{paths, queue, store, ui, win};
use regex::Regex;
use serde_json::{Value, json};
use std::collections::HashSet;
use std::io::{BufRead, BufReader};
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::{LazyLock, Mutex};
use std::time::{Duration, Instant};

/// Ids de cortes e reduções em andamento (ver `stop_all`).
static CONVERTING: LazyLock<Mutex<HashSet<String>>> = LazyLock::new(Default::default);

fn re(pattern: &str) -> Regex {
    Regex::new(pattern).unwrap()
}

pub fn ffmpeg() -> Command {
    let mut c = Command::new(paths::ffmpeg());
    c.creation_flags(0x8).stdin(Stdio::null()); // DETACHED_PROCESS: sem janela e sem o conhost.exe junto
    c
}

/// O que o `ffmpeg -i` diz do arquivo (duração, faixas...).
fn probe(path: &Path) -> String {
    ffmpeg().arg("-i").arg(path).output().map(|o| String::from_utf8_lossy(&o.stderr).into_owned()).unwrap_or_default()
}

pub fn duration(path: &Path) -> f64 {
    parse_duration(&probe(path))
}

fn parse_duration(text: &str) -> f64 {
    let Some(m) = re(r"Duration: (\d+):(\d+):([\d.]+)").captures(text) else { return 0.0 };
    let n = |i: usize| m[i].parse::<f64>().unwrap_or(0.0);
    n(1) * 3600.0 + n(2) * 60.0 + n(3)
}

/// Capítulos embutidos no arquivo (o yt-dlp grava os do YouTube): [{start, title}]. Menos de 2: nenhum.
pub fn chapters(path: &Path) -> Value {
    parse_chapters(&probe(path))
}

fn parse_chapters(text: &str) -> Value {
    let found: Vec<Value> =
        re(r"Chapter #\d+:\d+: start ([\d.]+), end [\d.]+(?:\s*\n\s*Metadata:\s*\n\s*title\s*: ([^\r\n]*))?")
            .captures_iter(text)
            .map(|m| json!({"start": m[1].parse::<f64>().unwrap_or(0.0), "title": m.get(2).map_or("", |t| t.as_str().trim())}))
            .collect();
    if found.len() > 1 { found.into() } else { json!([]) }
}

/// Legendas embutidas no arquivo, convertidas para WebVTT (o formato que o <video> entende).
pub fn subtitles(path: &Path) -> Value {
    let info = probe(path);
    let mut tracks = Vec::new();
    for (n, m) in re(r"Stream #0:\d+(?:\[\w+\])?(?:\((\w+)\))?: Subtitle").captures_iter(&info).enumerate() {
        let lang = m.get(1).map_or("", |l| l.as_str());
        let out = ffmpeg().args(["-v", "error", "-i"]).arg(path).args(["-map", &format!("0:s:{n}"), "-f", "webvtt", "-"]).output();
        let vtt = out.map(|o| String::from_utf8_lossy(&o.stdout).into_owned()).unwrap_or_default();
        if vtt.trim().is_empty() {
            continue;
        }
        let label = match lang {
            "por" | "pt" => json!("lang.por"),
            "eng" | "en" => json!("lang.eng"),
            "spa" | "es" => json!("lang.spa"),
            "" => json!(["lang.n", {"n": n + 1}]),
            other => json!(other),
        };
        tracks.push(json!({"lang": if lang.is_empty() { "und" } else { lang }, "label": label, "vtt": vtt}));
    }
    tracks.into()
}

/// Roda o ffmpeg mostrando progresso na linha `rid` (de `start` a `start + span`). None: cancelado no "×".
fn convert(args: &[String], seconds: f64, rid: &str, verb: &str, start: f64, span: f64) -> Option<bool> {
    let child = ffmpeg().args(["-y", "-progress", "pipe:1", "-nostats"]).args(args)
        .creation_flags(0x8 | 0x4000) // BELOW_NORMAL_PRIORITY_CLASS: usa o que sobra do processador, sem travar o resto
        .stdout(Stdio::piped()).stderr(Stdio::null()).spawn();
    let Ok(mut child) = child else { return Some(false) };
    let mut last = Instant::now();
    for line in BufReader::new(child.stdout.take().unwrap()).lines().map_while(Result::ok) {
        if queue::cancelled().contains(rid) {
            let _ = child.kill();
            let _ = child.wait();
            return None;
        }
        let Some(us) = line.trim().strip_prefix("out_time_us=").and_then(|v| v.parse::<f64>().ok()) else { continue };
        if seconds > 0.0 && last.elapsed() > Duration::from_millis(200) {
            last = Instant::now();
            let pct = start + span * (us / 1e6 / seconds).clamp(0.0, 1.0);
            ui::set_progress(rid, pct);
            ui::js("rowProgress", json!([rid, pct, format!("{:.0}%", pct * 100.0), verb]));
        }
    }
    Some(child.wait().is_ok_and(|s| s.success()))
}

/// O app está fechando: cancela cortes e reduções e espera apagarem os arquivos pela metade.
pub fn stop_all() {
    let running = || CONVERTING.lock().unwrap().clone();
    queue::cancelled().extend(running());
    let end = Instant::now() + Duration::from_secs(3);
    while !running().is_empty() && Instant::now() < end {
        std::thread::sleep(Duration::from_millis(20));
    }
}

/// Uma conversão que vira item novo na lista: mostra a linha, roda `work` e limpa o que sobrar se não der certo.
fn as_new_item(new: Value, verb: &str, outputs: &[PathBuf], failed: &str, notes: Value, work: impl FnOnce(&str) -> Option<bool>) {
    let rid = new["id"].as_str().unwrap_or_default().to_string();
    ui::js("rowNew", json!([rid, new["title"], new["thumb"], verb]));
    CONVERTING.lock().unwrap().insert(rid.clone());
    ui::set_progress(&rid, 0.0);
    let ok = work(&rid);
    queue::cancelled().remove(&rid);
    ui::drop_progress(&rid);
    if ok != Some(true) {
        for f in outputs {
            let _ = std::fs::remove_file(f);
        }
    }
    CONVERTING.lock().unwrap().remove(&rid);
    match ok {
        None => {}
        Some(false) => store::finish(new, "fail", json!(failed)),
        Some(true) => {
            let mut new = new;
            new["file"] = json!(outputs[0]);
            if outputs.len() > 1 {
                new["files"] = json!(outputs);
            }
            store::finish(new, "done", notes);
        }
    }
}

/// Tempo para nome de arquivo (sem ":"): 80 -> "1m20s".
fn stamp(seconds: f64) -> String {
    let s = seconds.max(0.0) as u64;
    format!("{}m{:02}s", s / 60, s % 60)
}

fn stem(path: &Path) -> String {
    path.file_stem().unwrap_or_default().to_string_lossy().into_owned()
}

fn derived(entry: &Value, rid: &str, suffix: &str) -> Value {
    let title = format!("{} ({suffix})", entry["title"].as_str().unwrap_or_default());
    store::new_entry(rid, &entry["url"], &title, &entry["thumb"], &entry["params"])
}

fn strings(args: &[&str]) -> Vec<String> {
    args.iter().map(|a| a.to_string()).collect()
}

/// Salva o quadro em `seconds` como PNG ao lado do vídeo e copia a imagem. False se não deu.
pub fn snapshot(path: &Path, seconds: f64) -> bool {
    let dst = path.with_file_name(format!("{} ({}).png", stem(path), stamp(seconds)));
    let frame = |output: &[&str]| {
        ffmpeg().args(["-v", "error", "-y", "-ss", &seconds.to_string(), "-i"]).arg(path)
            .args(["-map", "0:V:0", "-frames:v", "1"]).args(output).output()
    };
    let _ = frame(&[&dst.to_string_lossy()]);
    if !dst.exists() {
        return false;
    }
    // a área de transferência quer um BMP sem os 14 bytes do cabeçalho de arquivo
    if let Ok(bmp) = frame(&["-f", "image2pipe", "-c:v", "bmp", "-pix_fmt", "bgr24", "-"]) {
        if bmp.stdout.len() > 14 {
            win::copy_image(&bmp.stdout[14..]);
        }
    }
    true
}

/// Salva o trecho start..end como um item novo: vídeo/áudio sem recodificar (na hora, mas o começo cai no
/// quadro-chave anterior, até uns segundos antes) ou GIF (480px, 12 quadros/s, paleta própria).
pub fn cut(entry: Value, src: PathBuf, rid: String, start: f64, end: f64, gif: bool) {
    let marks = format!("{}-{}", stamp(start), stamp(end));
    let (from, span, input) = (start.to_string(), (end - start).to_string(), src.to_string_lossy().into_owned());
    let (ext, verb, mut args) = if gif {
        ("gif".into(), "verb.gif", strings(&["-ss", &from, "-t", &span, "-i", &input, "-map", "0:V:0", "-vf",
            "fps=12,scale='min(480,iw)':-2:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];\
             [b][p]paletteuse=dither=bayer:bayer_scale=4", "-loop", "0"]))
    } else {
        (src.extension().unwrap_or_default().to_string_lossy().into_owned(), "verb.cutting",
         strings(&["-ss", &from, "-i", &input, "-t", &span, "-map", "0", "-c", "copy", "-avoid_negative_ts", "make_zero"]))
    };
    let dst = src.with_file_name(format!("{} ({marks}).{ext}", stem(&src)));
    args.push(dst.to_string_lossy().into_owned());
    as_new_item(derived(&entry, &rid, &marks), verb, &[dst], "note.ffmpegFailed", json!(""),
                |rid| convert(&args, end - start, rid, verb, 0.0, 1.0));
}

/// Reduzir: (kbps do áudio, mínimo de kbps do vídeo). Tenta o normal; se não couber, aperta (240p, áudio 64k).
const TIERS: [(f64, f64); 2] = [(96.0, 150.0), (64.0, 80.0)];
/// kbits que cabem em 1 MB, com 4% de margem para o contêiner.
const BUDGET: f64 = 8000.0 * 0.96;

/// (áudio, vídeo) em kbps para `seconds` de vídeo caber em `mb` MB, ou None se nem apertando fica aceitável.
fn bitrates(seconds: f64, mb: f64) -> Option<(u32, u32)> {
    let budget = mb * BUDGET / seconds;
    TIERS.iter().find(|(audio, floor)| budget - audio >= *floor).map(|(audio, _)| (*audio as u32, (budget - audio) as u32))
}

/// 1 se cabe inteiro (mesmo apertando); senão, quantas partes de até `mb` MB, cada uma na qualidade normal.
pub fn parts_needed(seconds: f64, mb: f64) -> usize {
    if bitrates(seconds, mb).is_some() {
        return 1;
    }
    let (audio, floor) = TIERS[0];
    (seconds / (mb * BUDGET / (audio + floor))).ceil() as usize
}

/// Recodifica em duas passadas para caber em `mb` MB (ou em `parts` arquivos de até `mb` MB cada, divididos por
/// tempo; a interface pergunta antes). O resultado vira um item novo na lista.
pub fn compress(entry: Value, src: PathBuf, rid: String, mb: f64, parts: usize) {
    let new = derived(&entry, &rid, &format!("{mb} MB"));
    let piece = duration(&src) / parts as f64;
    let word = if store::store().setting("lang") == "en" { "part" } else { "parte" };
    let name = format!("{} ({mb} MB)", stem(&src));
    let outputs: Vec<PathBuf> = if parts == 1 {
        vec![src.with_file_name(format!("{name}.mp4"))]
    } else {
        (1..=parts).map(|i| src.with_file_name(format!("{name} {word} {i}-{parts}.mp4"))).collect()
    };
    let Some((audio, video)) = bitrates(piece, mb) else {
        ui::js("rowNew", json!([rid, new["title"], new["thumb"], "verb.shrinking"]));
        return store::finish(new, "fail", json!(["note.tooLong", {"mb": mb}]));
    };
    let height = match video { 4000.. => 1080, 1500.. => 720, 700.. => 480, 150.. => 360, _ => 240 };
    let folder = src.parent().unwrap_or(Path::new("."));
    let log_name = format!(".vd-pass-{}", rid.chars().take(8).collect::<String>()); // log das duas passadas
    let log = folder.join(&log_name).to_string_lossy().into_owned();
    let mut notes = Vec::new();
    if parts > 1 {
        notes.push(json!(["note.parts", {"n": parts}]));
    }
    if (video as f64) < TIERS[0].1 {
        notes.push(json!(["note.lowQuality", {"mb": mb}]));
    }
    as_new_item(new, "verb.shrinking", &outputs, "note.reencodeFailed", notes.into(), |rid| {
        let _awake = win::KeepAwake::new();
        let input = src.to_string_lossy();
        let (rate, scale) = (format!("{video}k"), format!("scale=-2:'min({height},ih)'"));
        let step = 1.0 / parts as f64;
        let mut result = Some(true);
        for (i, dst) in outputs.iter().enumerate() {
            let mut base = Vec::new();
            if parts > 1 {
                base.extend(strings(&["-ss", &(i as f64 * piece).to_string(), "-t", &piece.to_string()]));
            }
            base.extend(strings(&["-i", &input, "-c:v", "libx264", "-preset", "veryfast", "-b:v", &rate, "-vf", &scale, "-passlogfile", &log]));
            let first = [base.clone(), strings(&["-pass", "1", "-an", "-f", "null", "NUL"])].concat();
            let second = [base, strings(&["-pass", "2", "-c:a", "aac", "-b:a", &format!("{audio}k"), "-movflags", "+faststart", &dst.to_string_lossy()])].concat();
            let at = i as f64 * step;
            result = match convert(&first, piece, rid, "verb.shrinking", at, step / 2.0) {
                Some(true) => convert(&second, piece, rid, "verb.shrinking", at + step / 2.0, step / 2.0),
                other => other,
            };
            if result != Some(true) {
                break;
            }
        }
        for f in std::fs::read_dir(folder).into_iter().flatten().flatten() {
            if f.file_name().to_string_lossy().starts_with(&log_name) {
                let _ = std::fs::remove_file(f.path());
            }
        }
        result
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fits_in_size() {
        assert_eq!(parts_needed(60.0, 10.0), 1);
        let parts = parts_needed(3600.0, 10.0);
        assert!(parts > 1);
        let (audio, video) = bitrates(3600.0 / parts as f64, 10.0).unwrap();
        assert!((audio + video) as f64 * 3600.0 / parts as f64 / 8000.0 <= 10.0);
    }

    #[test]
    fn reads_ffmpeg_output() {
        assert_eq!(parse_duration("  Duration: 01:02:03.50, start: 0"), 3723.5);
        let text = "    Chapter #0:0: start 0.000000, end 5.0\r\n      Metadata:\r\n        title           : Intro\r\n    Chapter #0:1: start 5.0, end 9.0\r\n";
        assert_eq!(parse_chapters(text), json!([{"start": 0.0, "title": "Intro"}, {"start": 5.0, "title": ""}]));
        assert_eq!(parse_chapters("Chapter #0:0: start 0.0, end 5.0"), json!([]));
        assert_eq!(stamp(80.9), "1m20s");
    }
}
