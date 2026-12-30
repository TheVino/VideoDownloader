//! Chamadas diretas ao Windows. Janelas são `isize` (o HWND não passa entre threads) e retângulos [x, y, largura,
//! altura] em pixels reais da tela.
use std::ffi::c_void;
use std::path::Path;
use std::sync::Mutex;
use windows::Win32::Foundation::*;
use windows::Win32::Globalization::GetUserDefaultUILanguage;
use windows::Win32::Graphics::Dwm::{DWMWA_WINDOW_CORNER_PREFERENCE, DwmSetWindowAttribute};
use windows::Win32::Graphics::Gdi::*;
use windows::Win32::System::Com::*;
use windows::Win32::System::DataExchange::*;
use windows::Win32::System::Diagnostics::ToolHelp::*;
use windows::Win32::System::JobObjects::*;
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::System::Memory::*;
use windows::Win32::System::Power::*;
use windows::Win32::System::Registry::*;
use windows::Win32::System::SystemInformation::GetLocalTime;
use windows::Win32::System::Threading::*;
use windows::Win32::UI::HiDpi::{GetDpiForMonitor, GetDpiForWindow, MDT_EFFECTIVE_DPI};
use windows::Win32::UI::Input::KeyboardAndMouse::*;
use windows::Win32::UI::Shell::*;
use windows::Win32::UI::WindowsAndMessaging::*;
use windows::core::{BOOL, HSTRING, PCWSTR, PWSTR, w};

pub const EX_TRANSPARENT: isize = 0x20;
pub const EX_TOOLWINDOW: isize = 0x80;
pub const EX_LAYERED: isize = 0x80000;

fn hw(h: isize) -> HWND {
    HWND(h as *mut c_void)
}

// ---------- processo ----------

/// Impede o Windows de suspender enquanto esta thread trabalha (o estado é por thread).
pub struct KeepAwake;
impl KeepAwake {
    pub fn new() -> Self {
        unsafe { SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED) };
        Self
    }
}
impl Drop for KeepAwake {
    fn drop(&mut self) {
        unsafe { SetThreadExecutionState(ES_CONTINUOUS) };
    }
}

/// Motor, ffmpeg, deno e WebView2 terminam junto com o app, mesmo que ele trave ou seja encerrado à força.
/// Por isso o que deve continuar aberto depois (navegador, pastas) sai pelo Explorer: ver `open_outside`.
pub fn children_die_with_me() {
    unsafe {
        let Ok(job) = CreateJobObjectW(None, None) else { return }; // nunca fechado: o Windows fecha quando o app sai
        let mut limits = JOBOBJECT_EXTENDED_LIMIT_INFORMATION::default();
        limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        let size = size_of_val(&limits) as u32;
        let _ = SetInformationJobObject(job, JobObjectExtendedLimitInformation, &limits as *const _ as _, size);
        let _ = AssignProcessToJobObject(job, GetCurrentProcess());
    }
}

/// Encerra o app na hora, sem despedidas; os filhos vão junto (`children_die_with_me`).
pub fn end_me() -> ! {
    unsafe {
        let _ = TerminateProcess(GetCurrentProcess(), 0);
    }
    std::process::exit(0)
}

/// True se este processo agora é o dono do nome; false se outro já é.
pub fn own_mutex(name: &str) -> bool {
    unsafe {
        let Ok(handle) = CreateMutexW(None, false, &HSTRING::from(name)) else { return true };
        let taken = GetLastError() == ERROR_ALREADY_EXISTS;
        if taken {
            let _ = CloseHandle(handle);
        }
        !taken // o handle fica aberto até o processo sair
    }
}

#[link(name = "ntdll")]
unsafe extern "system" {
    fn NtQueryInformationProcess(process: HANDLE, class: u32, info: *mut c_void, len: u32, used: *mut u32) -> i32;
}

fn command_line(process: HANDLE) -> String {
    let mut buffer = vec![0u16; 32768]; // UNICODE_STRING (16 bytes) seguido do texto; 60 = ProcessCommandLineInformation
    let status = unsafe { NtQueryInformationProcess(process, 60, buffer.as_mut_ptr() as _, 65536, std::ptr::null_mut()) };
    if status == 0 { String::from_utf16_lossy(&buffer[8..]) } else { String::new() }
}

/// O WebView2 abre um processo só para registrar as próprias falhas (Crashpad) e não tem opção para desligá-lo.
/// O app não usa esses registros; o WebView2 segue normal sem ele.
pub fn end_crash_reporter() {
    unsafe {
        let Ok(snapshot) = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0) else { return };
        let mut entry = PROCESSENTRY32W { dwSize: size_of::<PROCESSENTRY32W>() as u32, ..Default::default() };
        let mut all = Vec::new();
        let mut more = Process32FirstW(snapshot, &mut entry);
        while more.is_ok() {
            all.push((entry.th32ProcessID, entry.th32ParentProcessID));
            more = Process32NextW(snapshot, &mut entry);
        }
        let _ = CloseHandle(snapshot);
        let children = |of: u32| all.iter().filter(move |p| p.1 == of).map(|p| p.0);
        for pid in children(GetCurrentProcessId()).flat_map(children) {
            if let Ok(p) = OpenProcess(PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION, false, pid) {
                if command_line(p).contains("--type=crashpad-handler") {
                    let _ = TerminateProcess(p, 0);
                }
                let _ = CloseHandle(p);
            }
        }
    }
}

/// Abre uma pasta ou arquivo no programa padrão, fora da árvore de processos do app.
pub fn open_outside(path: &Path) {
    let _ = std::process::Command::new("explorer").arg(path).spawn();
}

/// Mostra o arquivo selecionado na pasta dele.
pub fn reveal(path: &Path) {
    use std::os::windows::process::CommandExt;
    let _ = std::process::Command::new("explorer").raw_arg(format!("/select,\"{}\"", path.display())).spawn();
}

pub fn system_is_portuguese() -> bool {
    unsafe { GetUserDefaultUILanguage() & 0x3FF == 0x16 }
}

/// Data e hora locais: 2026-12-30T16:45.
pub fn now() -> String {
    let t = unsafe { GetLocalTime() };
    format!("{:04}-{:02}-{:02}T{:02}:{:02}", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute)
}

/// Grava um texto em HKEY_CURRENT_USER.
pub fn registry_set(key: &str, name: &str, value: &str) {
    let data: Vec<u16> = value.encode_utf16().chain([0]).collect();
    unsafe {
        let _ = RegSetKeyValueW(HKEY_CURRENT_USER, &HSTRING::from(key), &HSTRING::from(name), REG_SZ.0,
                                Some(data.as_ptr() as _), (data.len() * 2) as u32);
    }
}

// ---------- janelas e monitores ----------

fn rect(r: RECT) -> [i32; 4] {
    [r.left, r.top, r.right - r.left, r.bottom - r.top]
}

/// (monitor inteiro, área útil sem a barra de tarefas) de onde a janela está.
pub fn monitor(h: isize) -> ([i32; 4], [i32; 4]) {
    monitor_info(unsafe { MonitorFromWindow(hw(h), MONITOR_DEFAULTTONEAREST) })
}
fn monitor_info(m: HMONITOR) -> ([i32; 4], [i32; 4]) {
    let mut info = MONITORINFO { cbSize: size_of::<MONITORINFO>() as u32, ..Default::default() };
    let _ = unsafe { GetMonitorInfoW(m, &mut info) };
    (rect(info.rcMonitor), rect(info.rcWork))
}

pub fn window_rect(h: isize) -> [i32; 4] {
    let mut r = RECT::default();
    let _ = unsafe { GetWindowRect(hw(h), &mut r) };
    rect(r)
}

pub fn move_window(h: isize, [x, y, w, ht]: [i32; 4]) {
    let _ = unsafe { SetWindowPos(hw(h), None, x, y, w, ht, SWP_NOACTIVATE | SWP_NOZORDER) };
}

/// Onde abrir a janela, e a escala desse monitor: no lugar salvo, se a barra de título dele ainda cai em algum monitor
/// (um deles pode ter sido desligado); senão, no centro do monitor principal, no tamanho `w` x `h` (sem a escala).
pub fn start_rect(saved: Option<[i32; 4]>, w: i32, h: i32) -> ([i32; 4], f64) {
    unsafe {
        let scale = |m| {
            let (mut x, mut y) = (96, 96);
            let _ = GetDpiForMonitor(m, MDT_EFFECTIVE_DPI, &mut x, &mut y);
            x as f64 / 96.0
        };
        if let Some(r) = saved {
            let m = MonitorFromPoint(POINT { x: r[0] + r[2] / 2, y: r[1] + 10 }, MONITOR_DEFAULTTONULL);
            if !m.is_invalid() {
                return (r, scale(m));
            }
        }
        let main = MonitorFromPoint(POINT::default(), MONITOR_DEFAULTTOPRIMARY);
        let (k, [x, y, aw, ah]) = (scale(main), monitor_info(main).1);
        let (w, h) = (((w as f64 * k) as i32).min(aw), ((h as f64 * k) as i32).min(ah));
        ([x + (aw - w) / 2, y + (ah - h) / 2, w, h], k)
    }
}

pub fn scale(h: isize) -> f64 {
    unsafe { GetDpiForWindow(hw(h)).max(96) as f64 / 96.0 }
}
/// Nem minimizada nem maximizada pelo Windows (Win + seta).
pub fn is_normal(h: isize) -> bool {
    unsafe { !IsIconic(hw(h)).as_bool() && !IsZoomed(hw(h)).as_bool() }
}
pub fn foreground() -> isize {
    unsafe { GetForegroundWindow().0 as isize }
}
pub fn set_foreground(h: isize) {
    let _ = unsafe { SetForegroundWindow(hw(h)) };
}
/// Quem acabou de ser aberto por você pode passar a vez: sem isso o app já aberto só pisca na barra de tarefas.
pub fn let_others_take_focus() {
    let _ = unsafe { AllowSetForegroundWindow(ASFW_ANY) };
}
pub fn show_without_focus(h: isize) {
    let _ = unsafe { ShowWindow(hw(h), SW_SHOWNOACTIVATE) };
}
pub fn toggle_visible(h: isize) {
    let _ = unsafe { ShowWindow(hw(h), if IsWindowVisible(hw(h)).as_bool() { SW_HIDE } else { SW_SHOWNOACTIVATE }) };
}
/// Reafirma o "sempre no topo" sem ativar a janela.
pub fn bring_to_top(h: isize) {
    let _ = unsafe { SetWindowPos(hw(h), Some(HWND_TOPMOST), 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE) };
}
pub fn add_ex_style(h: isize, style: isize) {
    unsafe { SetWindowLongPtrW(hw(h), GWL_EXSTYLE, GetWindowLongPtrW(hw(h), GWL_EXSTYLE) | style) };
}
pub fn remove_ex_style(h: isize, style: isize) {
    unsafe { SetWindowLongPtrW(hw(h), GWL_EXSTYLE, GetWindowLongPtrW(hw(h), GWL_EXSTYLE) & !style) };
}
/// Opacidade da janela inteira (precisa do estilo EX_LAYERED).
pub fn set_alpha(h: isize, percent: i64) {
    let _ = unsafe { SetLayeredWindowAttributes(hw(h), COLORREF(0), (255 * percent / 100) as u8, LWA_ALPHA) };
}
/// Cantos arredondados do Windows 11 (janelas sem moldura vêm com cantos retos).
pub fn round_corners(h: isize, on: bool) {
    let value: i32 = if on { 2 } else { 1 }; // DWMWCP_ROUND / DWMWCP_DONOTROUND
    let _ = unsafe { DwmSetWindowAttribute(hw(h), DWMWA_WINDOW_CORNER_PREFERENCE, &value as *const i32 as _, 4) };
}
pub fn class_name(h: isize) -> String {
    let mut b = [0u16; 64];
    let n = unsafe { GetClassNameW(hw(h), &mut b) };
    String::from_utf16_lossy(&b[..n as usize])
}
/// Nome do exe dono da janela (ex.: "League of Legends.exe").
pub fn process_name(h: isize) -> Option<String> {
    unsafe {
        let mut pid = 0;
        GetWindowThreadProcessId(hw(h), Some(&mut pid));
        let process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid).ok()?;
        let (mut b, mut n) = ([0u16; 520], 520);
        let ok = QueryFullProcessImageNameW(process, PROCESS_NAME_WIN32, PWSTR(b.as_mut_ptr()), &mut n);
        let _ = CloseHandle(process);
        ok.ok()?;
        Path::new(&String::from_utf16_lossy(&b[..n as usize])).file_name().map(|f| f.to_string_lossy().into_owned())
    }
}
/// False se você desligou os efeitos de animação nas configurações do Windows.
pub fn animations_on() -> bool {
    let mut on = BOOL(1);
    let _ = unsafe { SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, Some(&mut on as *mut BOOL as _), Default::default()) };
    on.as_bool()
}

// ---------- área de transferência, Lixeira e escolher pasta ----------

const CF_DIB: u32 = 8;
const CF_UNICODETEXT: u32 = 13;
const CF_HDROP: u32 = 15;

/// Outro programa pode estar com a área de transferência aberta por um instante: tenta algumas vezes.
fn with_clipboard<T>(work: impl FnOnce() -> T) -> Option<T> {
    for _ in 0..10 {
        if unsafe { OpenClipboard(None) }.is_ok() {
            let result = work();
            let _ = unsafe { CloseClipboard() };
            return Some(result);
        }
        std::thread::sleep(std::time::Duration::from_millis(20));
    }
    None
}

pub fn paste_text() -> String {
    let text = with_clipboard(|| unsafe {
        let handle = GetClipboardData(CF_UNICODETEXT).ok()?;
        let memory = HGLOBAL(handle.0);
        let p = GlobalLock(memory) as *const u16;
        if p.is_null() {
            return None;
        }
        let text = std::slice::from_raw_parts(p, GlobalSize(memory) / 2);
        let text = String::from_utf16_lossy(text.split(|c| *c == 0).next().unwrap_or_default());
        let _ = GlobalUnlock(memory);
        Some(text)
    });
    text.flatten().unwrap_or_default()
}

fn copy(format: u32, data: &[u8]) {
    with_clipboard(|| unsafe {
        let _ = EmptyClipboard();
        let Ok(memory) = GlobalAlloc(GMEM_MOVEABLE, data.len()) else { return };
        let p = GlobalLock(memory) as *mut u8;
        if !p.is_null() {
            p.copy_from_nonoverlapping(data.as_ptr(), data.len());
            let _ = GlobalUnlock(memory);
            let _ = SetClipboardData(format, Some(HANDLE(memory.0))); // a memória agora é do Windows
        }
    });
}

/// Põe o arquivo na área de transferência, para colar num app de mensagem ou e-mail.
pub fn copy_file(path: &Path) {
    let mut data = Vec::new();
    for n in [20u32, 0, 0, 0, 1] {
        data.extend(n.to_le_bytes()); // DROPFILES: onde começam os nomes, ponto (x, y), área, "é Unicode"
    }
    data.extend(path.to_string_lossy().encode_utf16().chain([0, 0]).flat_map(u16::to_le_bytes));
    copy(CF_HDROP, &data);
}

/// `dib`: um BMP sem os 14 bytes do cabeçalho de arquivo.
pub fn copy_image(dib: &[u8]) {
    copy(CF_DIB, dib);
}

/// Manda para a Lixeira (dá para recuperar).
pub fn trash(path: &Path) {
    let names: Vec<u16> = path.to_string_lossy().encode_utf16().chain([0, 0]).collect();
    let mut op = SHFILEOPSTRUCTW {
        wFunc: FO_DELETE,
        pFrom: PCWSTR(names.as_ptr()),
        fFlags: (FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT).0 as u16,
        ..Default::default()
    };
    unsafe { SHFileOperationW(&mut op) };
}

pub fn choose_folder(owner: isize, start: &str) -> Option<String> {
    unsafe {
        let _ = CoInitializeEx(None, COINIT_APARTMENTTHREADED);
        let dialog: IFileOpenDialog = CoCreateInstance(&FileOpenDialog, None, CLSCTX_INPROC_SERVER).ok()?;
        dialog.SetOptions(FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM).ok()?;
        if let Ok(folder) = SHCreateItemFromParsingName::<_, _, IShellItem>(&HSTRING::from(start), None) {
            let _ = dialog.SetFolder(&folder);
        }
        dialog.Show(Some(hw(owner))).ok()?;
        let name = dialog.GetResult().ok()?.GetDisplayName(SIGDN_FILESYSPATH).ok()?;
        let path = name.to_string().ok();
        CoTaskMemFree(Some(name.0 as _));
        path
    }
}

// ---------- atalhos globais ----------

/// Registra Ctrl+Alt+tecla e chama `action(índice)` a cada toque. Devolve a thread que escuta e os que falharam.
pub fn listen_hotkeys(keys: Vec<(u32, bool)>, action: fn(usize)) -> (u32, Vec<usize>) {
    let (tx, rx) = std::sync::mpsc::channel();
    std::thread::spawn(move || unsafe {
        let mut msg = MSG::default();
        let _ = PeekMessageW(&mut msg, None, 0, 0, PM_NOREMOVE); // cria a fila antes de avisar que está pronta
        let failed = keys.iter().enumerate().filter(|(i, (vk, repeat))| {
            let once = if *repeat { HOT_KEY_MODIFIERS(0) } else { MOD_NOREPEAT };
            RegisterHotKey(None, *i as i32, MOD_ALT | MOD_CONTROL | once, *vk).is_err()
        });
        let _ = tx.send((GetCurrentThreadId(), failed.map(|(i, _)| i).collect()));
        while GetMessageW(&mut msg, None, 0, 0).0 > 0 {
            if msg.message == WM_HOTKEY && msg.wParam.0 < keys.len() {
                action(msg.wParam.0);
            }
        }
        for i in 0..keys.len() {
            let _ = UnregisterHotKey(None, i as i32);
        }
    });
    rx.recv().unwrap_or_default()
}
pub fn end_thread_loop(thread: u32) {
    let _ = unsafe { PostThreadMessageW(thread, WM_QUIT, WPARAM(0), LPARAM(0)) };
}

// ---------- ícone na bandeja e notificações ----------

const TRAY_MESSAGE: u32 = WM_APP + 1;
/// (janela, ícone pequeno, ícone grande, mensagem de "a barra de tarefas foi recriada")
static TRAY: Mutex<Option<(isize, isize, isize, u32)>> = Mutex::new(None);

fn tray_data() -> Option<NOTIFYICONDATAW> {
    let (h, small, large, _) = (*TRAY.lock().unwrap())?;
    Some(NOTIFYICONDATAW {
        cbSize: size_of::<NOTIFYICONDATAW>() as u32,
        hWnd: hw(h),
        uID: 1,
        uCallbackMessage: TRAY_MESSAGE,
        hIcon: HICON(small as _),
        hBalloonIcon: HICON(large as _),
        ..Default::default()
    })
}
fn fill(field: &mut [u16], text: &str) {
    let room = field.len() - 1;
    for (to, from) in field.iter_mut().zip(text.encode_utf16().take(room).chain([0])) {
        *to = from;
    }
}

/// Chamar na thread da janela principal.
pub fn add_tray(h: isize) {
    unsafe {
        let icon = |size| {
            let module = GetModuleHandleW(None).map(|m| HINSTANCE(m.0)).ok();
            LoadImageW(module, PCWSTR(32512 as _), IMAGE_ICON, size, size, LR_DEFAULTCOLOR).map_or(0, |i| i.0 as isize)
        };
        let k = scale(h);
        let created = RegisterWindowMessageW(w!("TaskbarCreated"));
        *TRAY.lock().unwrap() = Some((h, icon((16.0 * k) as i32), icon((32.0 * k) as i32), created));
        let _ = SetWindowSubclass(hw(h), Some(tray_proc), 1, 0);
    }
    show_tray();
}
fn show_tray() {
    if let Some(mut data) = tray_data() {
        data.uFlags = NIF_ICON | NIF_TIP | NIF_MESSAGE;
        fill(&mut data.szTip, crate::ui::APP_NAME);
        let _ = unsafe { Shell_NotifyIconW(NIM_ADD, &data) };
    }
}
unsafe extern "system" fn tray_proc(h: HWND, msg: u32, wp: WPARAM, lp: LPARAM, _: usize, _: usize) -> LRESULT {
    if msg == TRAY_MESSAGE && [WM_LBUTTONUP, NIN_BALLOONUSERCLICK].contains(&(lp.0 as u32)) {
        crate::ui::bring_back();
    }
    if TRAY.lock().unwrap().is_some_and(|t| t.3 == msg) {
        show_tray(); // o Explorer reiniciou e esqueceu os ícones
    }
    unsafe { DefSubclassProc(h, msg, wp, lp) }
}
pub fn remove_tray() {
    if let Some(data) = tray_data() {
        let _ = unsafe { Shell_NotifyIconW(NIM_DELETE, &data) }; // senão o ícone fica "fantasma" até passar o mouse
    }
}
pub fn balloon(title: &str, text: &str) {
    if let Some(mut data) = tray_data() {
        data.uFlags = NIF_INFO;
        data.dwInfoFlags = NIIF_USER | NIIF_LARGE_ICON;
        fill(&mut data.szInfoTitle, title);
        fill(&mut data.szInfo, text);
        let _ = unsafe { Shell_NotifyIconW(NIM_MODIFY, &data) };
    }
}

/// O app não conseguiu abrir (ex.: Windows sem o WebView2): melhor avisar do que sumir calado.
pub fn alert(text: &str) {
    unsafe { MessageBoxW(None, &HSTRING::from(text), &HSTRING::from(crate::ui::APP_NAME), MB_ICONERROR) };
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn opens_where_it_was() {
        let (center, _) = start_rect(None, 400, 300);
        assert_eq!(start_rect(Some(center), 900, 900).0, center); // lugar salvo, ainda visível
        assert_eq!(start_rect(Some([-90000, 0, 800, 600]), 400, 300).0, center); // o monitor de antes sumiu
    }

    #[test]
    fn mutex_is_exclusive() {
        assert!(own_mutex("Local\\VDTesteUnico"));
        assert!(!own_mutex("Local\\VDTesteUnico"));
    }
}
