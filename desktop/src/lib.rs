//! WAO CAD's native Windows shell. All model commands still go through the loopback API.
use std::{cell::RefCell, path::Path, sync::mpsc};
use webview2_com::{
    wait_with_pump, CoTaskMemPWSTR, CreateCoreWebView2ControllerCompletedHandler,
    CreateCoreWebView2EnvironmentCompletedHandler, Microsoft::Web::WebView2::Win32::*,
    NavigationStartingEventHandler, NewWindowRequestedEventHandler,
    ExecuteScriptCompletedHandler, WindowCloseRequestedEventHandler,
};
use windows::{
    core::{w, HSTRING, PCWSTR, PWSTR},
    Win32::{
        Foundation::{E_POINTER, HINSTANCE, HWND, LPARAM, LRESULT, RECT, WPARAM},
        System::{Com::*, LibraryLoader::GetModuleHandleW},
        UI::{HiDpi::*, WindowsAndMessaging::*},
    },
};

// One top-level window, one STA. Clone the interface before making any re-entrant calls.
const FINISH_CLOSE:u32=WM_APP+20;
thread_local! {
    static CHECKING: std::cell::Cell<bool>=const { std::cell::Cell::new(false) };
    static ACTIVE: RefCell<Option<ICoreWebView2Controller>> = const { RefCell::new(None) };
}

unsafe fn resize(hwnd: HWND, controller: &ICoreWebView2Controller) -> windows::core::Result<()> {
    let mut rect = RECT::default();
    GetClientRect(hwnd, &mut rect)?;
    if rect.right > 0 && rect.bottom > 0 {
        controller.SetBounds(rect)?;
    }
    Ok(())
}

unsafe extern "system" fn window_proc(hwnd: HWND, message: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    match message {
        WM_CLOSE => {
            if CHECKING.with(|b|b.replace(true)){return LRESULT(0);}
            if let Some(view)=ACTIVE.with(|a|a.borrow().as_ref().and_then(|c|c.CoreWebView2().ok())){
                let completed=ExecuteScriptCompletedHandler::create(Box::new(move|hr,answer|{
                    let ask=hr.is_err() || answer!="false";
                    PostMessageW(Some(hwnd),FINISH_CLOSE,WPARAM(ask as usize),LPARAM(0))
                }));
                let js=w!("Boolean(window.waoUnsaved?.() || document.querySelector('#busy:not([hidden])'))");
                if view.ExecuteScript(js,&completed).is_ok(){
                    let _=SetTimer(Some(hwnd),303,4500,None);
                    return LRESULT(0);
                }
            }
            let _=PostMessageW(Some(hwnd),FINISH_CLOSE,WPARAM(1),LPARAM(0));
        }
        WM_TIMER if wp.0==303 =>{
            let _=PostMessageW(Some(hwnd),FINISH_CLOSE,WPARAM(1),LPARAM(0));
        }
        FINISH_CLOSE => {
            let _=KillTimer(Some(hwnd),303);
            if !CHECKING.with(|b|b.replace(false)){return LRESULT(0);}
            if wp.0!=0 && MessageBoxW(Some(hwnd),w!("Edits may be unsaved or a task may still be running. Close WAO CAD?\n\n可能有未保存的编辑或正在计算的任务。仍要关闭工作台吗？"),w!("WAO CAD"),MB_YESNO|MB_ICONWARNING|MB_DEFBUTTON2)!=IDYES{return LRESULT(0);}
            let current = ACTIVE.with(|a| a.take());
            if let Some(c) = current {
                let _ = c.Close();
            }
            let _ = DestroyWindow(hwnd);
        }
        WM_DESTROY => PostQuitMessage(0),
        WM_SIZE | WM_MOVE | WM_SETFOCUS => {
            if let Some(c) = ACTIVE.with(|a| a.borrow().clone()) {
                match message {
                    WM_SIZE => {
                        let _ = resize(hwnd, &c);
                    }
                    WM_MOVE => {
                        let _ = c.NotifyParentWindowPositionChanged();
                    }
                    _ => {
                        let _ = c.MoveFocus(COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC);
                    }
                }
            }
        }
        WM_DPICHANGED => {
            // WM_DPICHANGED supplies the system's proposed bounds for this monitor.
            if let Some(rect) = (lp.0 as *const RECT).as_ref() {
                let _ = SetWindowPos(
                    hwnd,
                    None,
                    rect.left,
                    rect.top,
                    rect.right - rect.left,
                    rect.bottom - rect.top,
                    SWP_NOACTIVATE | SWP_NOZORDER,
                );
            }
        }
        _ => return DefWindowProcW(hwnd, message, wp, lp),
    }
    LRESULT(0)
}

unsafe fn make_controller(
    hwnd: HWND,
    data: HSTRING,
) -> webview2_com::Result<ICoreWebView2Controller> {
    let (tx, rx) = mpsc::channel();
    let done = CreateCoreWebView2EnvironmentCompletedHandler::create(Box::new(move |hr, env| {
        let _ = tx.send(hr.and_then(|_| env.ok_or(E_POINTER.into())));
        Ok(())
    }));
    CreateCoreWebView2EnvironmentWithOptions(PCWSTR::null(), &data, None, &done)?;
    let env = wait_with_pump(rx)??;
    let (tx, rx) = mpsc::channel();
    let ready = CreateCoreWebView2ControllerCompletedHandler::create(Box::new(move |hr, c| {
        let _ = tx.send(hr.and_then(|_| c.ok_or(E_POINTER.into())));
        Ok(())
    }));
    env.CreateCoreWebView2Controller(hwnd, &ready)?;
    Ok(wait_with_pump(rx)??)
}

unsafe fn show(hwnd: HWND, url: &str, root: String, data: HSTRING) -> webview2_com::Result<()> {
    let controller = make_controller(hwnd, data)?;
    ACTIVE.with(|a| {
        a.replace(Some(controller.clone()));
    });
    let view = controller.CoreWebView2()?;
    let settings = view.Settings()?;
    settings.SetAreHostObjectsAllowed(false)?;
    settings.SetIsWebMessageEnabled(false)?;
    settings.SetAreDevToolsEnabled(false)?;
    settings.SetIsStatusBarEnabled(false)?;
    settings.SetAreDefaultContextMenusEnabled(false)?;

    // No remote top-level pages and no second window. Standard link downloads,
    // including <a download> for generated blobs, stay under WebView2's default UI.
    let mut token = 0;
    view.add_NavigationStarting(
        &NavigationStartingEventHandler::create(Box::new(move |_, args| {
            if let Some(args) = args {
                let mut uri = PWSTR::null();
                let valid = args.Uri(&mut uri).is_ok();
                let target = CoTaskMemPWSTR::from(uri);
                if !valid || !target.to_string().starts_with(&root) {
                    args.SetCancel(true)?;
                }
            }
            Ok(())
        })),
        &mut token,
    )?;
    view.add_NewWindowRequested(
        &NewWindowRequestedEventHandler::create(Box::new(|_, args| {
            if let Some(args) = args {
                args.SetHandled(true)?;
            }
            Ok(())
        })),
        &mut token,
    )?;
    view.add_WindowCloseRequested(
        &WindowCloseRequestedEventHandler::create(Box::new(move |_, _| {
            PostMessageW(Some(hwnd), WM_CLOSE, WPARAM(0), LPARAM(0))
        })),
        &mut token,
    )?;
    resize(hwnd, &controller)?;
    controller.SetIsVisible(true)?;
    view.Navigate(&HSTRING::from(url))?;
    let _ = ShowWindow(hwnd, SW_SHOWMAXIMIZED);
    let mut msg = MSG::default();
    loop {
        match GetMessageW(&mut msg, None, 0, 0).0 {
            0 => return Ok(()),
            -1 => return Err(windows::core::Error::from_thread().into()),
            _ => {
                let _ = TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
        }
    }
}

unsafe fn host(url: &str, root: String, data: HSTRING) -> webview2_com::Result<()> {
    let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    let instance = HINSTANCE(GetModuleHandleW(None)?.0);
    let name = w!("WaoCadDesktopV2");
    let class = WNDCLASSW {
        lpfnWndProc: Some(window_proc),
        hInstance: instance,
        lpszClassName: name,
        hCursor: LoadCursorW(None, IDC_ARROW)?,
        hIcon: LoadIconW(Some(instance), PCWSTR(101usize as *const u16)).unwrap_or_default(),
        ..Default::default()
    };
    if RegisterClassW(&class) == 0 {
        return Err(windows::core::Error::from_thread().into());
    }
    let window = CreateWindowExW(
        Default::default(),
        name,
        w!("WAO CAD"),
        WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN,
        CW_USEDEFAULT,
        CW_USEDEFAULT,
        CW_USEDEFAULT,
        CW_USEDEFAULT,
        None,
        None,
        Some(instance),
        None,
    );
    let result = match window {
        Ok(hwnd) => {
            let result = show(hwnd, url, root, data);
            let current = ACTIVE.with(|a| a.take());
            if let Some(c) = current {
                let _ = c.Close();
            }
            if IsWindow(Some(hwnd)).as_bool() {
                let _ = DestroyWindow(hwnd);
            }
            result
        }
        Err(e) => Err(e.into()),
    };
    let _ = UnregisterClassW(name, Some(instance));
    result
}

/// Run on the UI thread. An unavailable WebView2 runtime is a recoverable error.
pub fn run(url: &str, home: &Path) -> Result<(), String> {
    let port = url
        .strip_prefix("http://127.0.0.1:")
        .and_then(|s| s.split('/').next())
        .and_then(|s| s.parse::<u16>().ok())
        .filter(|&p| p != 0)
        .ok_or("WAO requires a loopback origin")?;
    let root = format!("http://127.0.0.1:{port}/");
    if !url.starts_with(&root) && url != root.trim_end_matches('/') {
        return Err("Invalid WAO host".into());
    }
    let profile = home.join("WebView2");
    std::fs::create_dir_all(&profile).map_err(|e| e.to_string())?;
    // Initialize and release the STA on the same thread, after all COM references drop.
    unsafe {
        CoInitializeEx(None, COINIT_APARTMENTTHREADED)
            .ok()
            .map_err(|e| e.to_string())?;
        let result = host(url, root, HSTRING::from(profile.as_os_str()));
        CoUninitialize();
        result.map_err(|e| e.to_string())
    }
}

mod splash;
pub use splash::{splash, Splash};
