//! Os contornos da interface, com um brilho passando, enquanto o WebView2 liga (cerca de meio segundo). É uma janelinha
//! por cima da página, desenhada numa thread própria: a principal fica ocupada ligando o WebView2 e travaria a animação.
//! As medidas acompanham web/css/app.css.
use crate::win;
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};
use std::time::{Duration, Instant};
use windows::Win32::Foundation::*;
use windows::Win32::Graphics::Gdi::*;
use windows::Win32::System::Threading::GetCurrentThreadId;
use windows::Win32::UI::WindowsAndMessaging::*;
use windows::core::{BOOL, w};

const SHINE_SECONDS: f64 = 1.1; // uma passada do brilho
type Rgb = (f64, f64, f64);
const PAGE: Rgb = (14.0, 10.0, 26.0);
const DARK: Rgb = (8.0, 3.0, 18.0);
const SOFT: Rgb = (42.0, 33.0, 64.0);
const LIGHT: Rgb = (93.0, 77.0, 140.0);

static READY: AtomicBool = AtomicBool::new(false);

/// A página ficou pronta: tira o esqueleto.
pub fn hide() {
    READY.store(true, Relaxed);
}

/// Chamar na thread principal, antes de criar a janela. `rows`: quantos itens a lista tem.
pub fn show(rows: usize) {
    let main_thread = unsafe { GetCurrentThreadId() };
    std::thread::spawn(move || run(main_thread, rows));
}

/// Pela classe: a thread tem outra janela "visível", a de eventos do Tao, sem área nenhuma.
unsafe extern "system" fn visible_main(h: HWND, found: LPARAM) -> BOOL {
    unsafe {
        if IsWindowVisible(h).as_bool() && win::class_name(h.0 as isize) == "Tauri Window" {
            *(found.0 as *mut isize) = h.0 as isize;
            return FALSE;
        }
        TRUE
    }
}

fn run(main_thread: u32, rows: usize) {
    unsafe {
        let (mut parent, start) = (0isize, Instant::now());
        while parent == 0 {
            if READY.load(Relaxed) || start.elapsed() > Duration::from_secs(10) {
                return;
            }
            std::thread::sleep(Duration::from_millis(2));
            let _ = EnumThreadWindows(main_thread, Some(visible_main), LPARAM(&mut parent as *mut isize as isize));
        }
        let parent = HWND(parent as _);
        let mut area = RECT::default();
        let _ = GetClientRect(parent, &mut area);
        let (w, h) = (area.right, area.bottom);
        let Ok(cover) = CreateWindowExW(WS_EX_NOACTIVATE, w!("Static"), None, WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS,
                                        0, 0, w, h, Some(parent), None, None, None) else { return };
        let screen = GetDC(Some(cover));
        let canvas = CreateCompatibleDC(Some(screen));
        let bitmap = CreateCompatibleBitmap(screen, w, h);
        let old = SelectObject(canvas, bitmap.into());
        let blocks = blocks(w as f64 / win::scale(parent.0 as isize), rows);
        let moving = win::animations_on();
        while !READY.load(Relaxed) && start.elapsed() < Duration::from_secs(20) {
            let mut msg = MSG::default();
            while PeekMessageW(&mut msg, None, 0, 0, PM_REMOVE).as_bool() {
                DispatchMessageW(&msg);
            }
            // o WebView2 nasce por cima: volta para a frente a cada quadro
            let _ = SetWindowPos(cover, Some(HWND_TOP), 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS);
            let time = if moving { start.elapsed().as_secs_f64() } else { 0.0 };
            draw(canvas, w, h, win::scale(parent.0 as isize), &blocks, time);
            let _ = BitBlt(screen, 0, 0, w, h, Some(canvas), 0, 0, SRCCOPY);
            std::thread::sleep(Duration::from_millis(12));
        }
        SelectObject(canvas, old);
        let _ = DeleteObject(bitmap.into());
        let _ = DeleteDC(canvas);
        ReleaseDC(Some(cover), screen);
        let _ = DestroyWindow(cover);
    }
}

/// (brilha?, x, y, largura, altura), em pixels de CSS.
fn blocks(w: f64, rows: usize) -> Vec<(bool, [f64; 4])> {
    let wrap = if w < 900.0 { 36.0 } else { 0.0 }; // janela estreita: as opções quebram em duas linhas
    let mut b = vec![
        (false, [0.0, 0.0, w, 36.0]), (true, [28.0, 52.0, 210.0, 24.0]), (true, [28.0, 86.0, 270.0, 10.0]),
        (true, [w - 158.0, 58.0, 130.0, 26.0]), (false, [28.0, 118.0, w - 197.0, 76.0]),
        (true, [w - 159.0, 118.0, 131.0, 44.0]), (true, [w - 159.0, 170.0, 131.0, 24.0]),
    ];
    b.extend((0..6).map(|i| (true, [28.0 + 70.0 * i as f64, 207.0, 62.0, 24.0])));
    b.extend((0..5).map(|i| (true, [28.0 + 146.0 * i as f64, 244.0, 128.0, 12.0])));
    b.extend([(true, [28.0, 273.0 + wrap, 330.0, 26.0]), (true, [28.0, 321.0 + wrap, 200.0, 12.0]),
              (true, [w - 260.0, 313.0 + wrap, 232.0, 28.0])]);
    for y in (0..rows.min(12)).map(|i| 400.0 + wrap + 99.0 * i as f64) {
        b.extend([(true, [28.0, y, 128.0, 72.0]), (true, [172.0, y + 4.0, 260.0, 12.0]),
                  (false, [172.0, y + 28.0, w - 208.0, 18.0]), (true, [172.0, y + 58.0, 90.0, 10.0])]);
    }
    b
}

unsafe fn draw(dc: HDC, w: i32, h: i32, scale: f64, blocks: &[(bool, [f64; 4])], time: f64) {
    let span = w as f64 * 1.5; // o brilho atravessa a janela e some um instante antes de voltar
    let center = span * (time / SHINE_SECONDS).fract();
    let fill = |x: i32, y: i32, w: i32, h: i32, c: Rgb| unsafe {
        SetDCBrushColor(dc, COLORREF(c.0 as u32 | (c.1 as u32) << 8 | (c.2 as u32) << 16));
        FillRect(dc, &RECT { left: x, top: y, right: x + w, bottom: y + h }, HBRUSH(GetStockObject(DC_BRUSH).0));
    };
    fill(0, 0, w, h, PAGE);
    for (shines, r) in blocks {
        let [x, y, bw, bh] = r.map(|v| (v * scale) as i32);
        if !shines {
            fill(x, y, bw, bh, DARK);
            continue;
        }
        for sx in (x..x + bw).step_by(4) {
            let away = (sx as f64 - center).abs();
            let light = (1.0 - away.min((span - away).abs()) / (span * 0.2)).max(0.0);
            let mix = |a: f64, b: f64| a + (b - a) * light;
            fill(sx, y, 4.min(x + bw - sx), bh, (mix(SOFT.0, LIGHT.0), mix(SOFT.1, LIGHT.1), mix(SOFT.2, LIGHT.2)));
        }
    }
}
