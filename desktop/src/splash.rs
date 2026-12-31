//! An independent, non-activating Win32 progress window during the first unpack.
//! No dependency on WebView2 or the extracted runtime.
use std::{
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc,
    },
    thread::{self, JoinHandle},
    time::{Duration, Instant},
};
use windows::{
    core::{w, PCWSTR},
    Win32::{
        Foundation::{COLORREF, HINSTANCE, HWND, LPARAM, LRESULT, RECT, WPARAM},
        Graphics::Gdi::*,
        System::LibraryLoader::GetModuleHandleW,
        UI::{HiDpi::*, WindowsAndMessaging::*},
    },
};

pub struct Splash {
    stop: Arc<AtomicBool>,
    worker: Option<JoinHandle<()>>,
}

pub fn splash() -> Splash {
    let stop = Arc::new(AtomicBool::new(false));
    let flag = stop.clone();
    let worker = thread::Builder::new()
        .name("wao-startup".into())
        .spawn(move || {
            // Failure to create the indicator must not affect the underlying unpack.
            let _ = unsafe { run(&flag) };
        })
        .ok();
    Splash { stop, worker }
}

impl Drop for Splash {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::Release);
        if let Some(worker) = self.worker.take() {
            worker.thread().unpark();
            let _ = worker.join();
        }
    }
}

unsafe fn fill(dc: HDC, rect: RECT, color: u32) {
    let brush = CreateSolidBrush(COLORREF(color));
    FillRect(dc, &rect, brush);
    let _ = DeleteObject(brush.into());
}

unsafe fn label(dc: HDC, mut area: RECT, text: &str, size: i32, weight: i32, color: u32) {
    let font = CreateFontW(
        -size,
        0,
        0,
        0,
        weight,
        0,
        0,
        0,
        DEFAULT_CHARSET,
        OUT_DEFAULT_PRECIS,
        CLIP_DEFAULT_PRECIS,
        CLEARTYPE_QUALITY,
        0,
        w!("Microsoft YaHei UI"),
    );
    let old = SelectObject(dc, font.into());
    SetTextColor(dc, COLORREF(color));
    SetBkMode(dc, TRANSPARENT);
    let mut chars: Vec<u16> = text.encode_utf16().collect();
    DrawTextW(
        dc,
        &mut chars,
        &mut area,
        DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX,
    );
    SelectObject(dc, old);
    let _ = DeleteObject(font.into());
}

thread_local! { static START: Instant = Instant::now(); }

unsafe extern "system" fn proc(hwnd: HWND, message: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    if message != WM_PAINT {
        return DefWindowProcW(hwnd, message, wp, lp);
    }
    let mut paint = PAINTSTRUCT::default();
    let dc = BeginPaint(hwnd, &mut paint);
    let mut area = RECT::default();
    let _ = GetClientRect(hwnd, &mut area);
    let scale = |v: i32| (area.right * v + 180) / 360;
    let bar = area.bottom - scale(4);
    if paint.rcPaint.top < bar {
        fill(dc, area, 0xffffff);
        let instance = GetModuleHandleW(None).ok().map(|m| HINSTANCE(m.0));
        if let Ok(icon) = LoadIconW(instance, PCWSTR(101usize as *const u16)) {
            let _ = DrawIconEx(
                dc,
                scale(26),
                scale(31),
                icon,
                scale(47),
                scale(47),
                0,
                None,
                DI_NORMAL,
            );
        }
        let block = |top, bottom| RECT {
            left: scale(95),
            top: scale(top),
            right: area.right,
            bottom: scale(bottom),
        };
        label(dc, block(19, 57), "WAO CAD", scale(23), 700, 0x302219);
        label(
            dc,
            block(55, 86),
            "Starting CAD…  /  正在启动…",
            scale(14),
            400,
            0x856953,
        );
    }
    fill(dc, RECT { top: bar, ..area }, 0xffede3);
    let elapsed = START.with(|t| (t.elapsed().as_millis() % 1800) as i32);
    let span = scale(114);
    let left = (area.right - span) * (900 - (elapsed - 900).abs()) / 900;
    fill(
        dc,
        RECT {
            top: bar,
            left,
            right: left + span,
            ..area
        },
        0xef6323,
    );
    let _ = EndPaint(hwnd, &paint);
    LRESULT(0)
}

unsafe fn run(stop: &AtomicBool) -> windows::core::Result<()> {
    let _ = SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    let instance = HINSTANCE(GetModuleHandleW(None)?.0);
    let name = w!("WaoCadStartupV2");
    let scale = |v: i32| (GetDpiForSystem() as i32 * v + 48) / 96;
    let (width, height) = (scale(360), scale(112));
    let class = WNDCLASSW {
        lpfnWndProc: Some(proc),
        hInstance: instance,
        lpszClassName: name,
        hCursor: LoadCursorW(None, IDC_ARROW)?,
        ..Default::default()
    };
    if RegisterClassW(&class) == 0 {
        return Err(windows::core::Error::from_thread());
    }
    let window = CreateWindowExW(
        WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
        name,
        w!("WAO CAD"),
        WS_POPUP | WS_BORDER,
        (GetSystemMetrics(SM_CXSCREEN) - width) / 2,
        (GetSystemMetrics(SM_CYSCREEN) - height) / 2,
        width,
        height,
        None,
        None,
        Some(instance),
        None,
    );
    if let Ok(hwnd) = window {
        if !stop.load(Ordering::Acquire) {
            let _ = ShowWindow(hwnd, SW_SHOWNOACTIVATE);
            let _ = UpdateWindow(hwnd);
        }
        let mut strip = RECT::default();
        let _ = GetClientRect(hwnd, &mut strip);
        strip.top = strip.bottom - scale(4);
        let mut msg = MSG::default();
        'pump: while !stop.load(Ordering::Acquire) && IsWindow(Some(hwnd)).as_bool() {
            while PeekMessageW(&mut msg, None, 0, 0, PM_REMOVE).as_bool() {
                if msg.message == WM_QUIT || stop.load(Ordering::Acquire) {
                    break 'pump;
                }
                let _ = TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
            if !IsWindow(Some(hwnd)).as_bool() {
                break;
            }
            let _ = InvalidateRect(Some(hwnd), Some(&strip), false);
            let _ = UpdateWindow(hwnd);
            thread::park_timeout(Duration::from_millis(33));
        }
        if IsWindow(Some(hwnd)).as_bool() {
            let _ = DestroyWindow(hwnd);
        }
    }
    let _ = UnregisterClassW(name, Some(instance));
    Ok(())
}
