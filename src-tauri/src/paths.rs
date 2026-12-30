//! Onde as coisas estão: a pasta do programa e a pasta de dados.
use std::path::PathBuf;
use std::sync::LazyLock;

/// A pasta do programa: `engine/`, `bin/`, `web/` e `browser-extension/` ficam ao lado do .exe.
pub static ROOT: LazyLock<PathBuf> = LazyLock::new(|| {
    #[cfg(debug_assertions)] // rodando com `cargo run`: a raiz do repositório
    return PathBuf::from(env!("CARGO_MANIFEST_DIR")).parent().unwrap().into();
    #[cfg(not(debug_assertions))]
    std::env::current_exe().unwrap().parent().unwrap().into()
});

/// Configurações, histórico e perfil do WebView2. VIDEODOWNLOADER_DATA aponta para outra pasta (útil para testar sem
/// mexer nos seus dados, e com o app de verdade aberto).
pub static DATA: LazyLock<PathBuf> = LazyLock::new(|| match std::env::var_os("VIDEODOWNLOADER_DATA") {
    Some(p) if !p.is_empty() => p.into(),
    _ => home().join(".videodownloader"),
});

pub fn home() -> PathBuf {
    std::env::var_os("USERPROFILE").unwrap_or_default().into()
}

pub fn ffmpeg() -> PathBuf {
    ROOT.join("bin/ffmpeg.exe")
}
