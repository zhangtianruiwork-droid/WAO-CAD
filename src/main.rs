#![windows_subsystem = "windows"]
mod ai;
mod native;
mod quality;
mod multi {
    include!(concat!(env!("WAO_RT"), "/multi.rs"));
}
mod gdt {
    include!(concat!(env!("WAO_RT"), "/gdt.rs"));
}
mod post {
    include!(concat!(env!("WAO_RT"), "/post.rs"));
}
mod replay {
    include!(concat!(env!("WAO_RT"), "/replay.rs"));
}
mod swrules {
    include!(concat!(env!("WAO_RT"), "/swrules.rs"));
}
mod archive;
mod flange;
mod migrate;
mod sheet;
#[path = "study_api.rs"]
mod studies;
mod grid {
    include!(concat!(env!("WAO_RT"), "/grid.rs"));
}
mod elastic {
    include!(concat!(env!("WAO_RT"), "/elastic.rs"));
}
mod milling {
    include!(concat!(env!("WAO_RT"), "/milling.rs"));
}
mod catalog;
mod http;
mod language;
mod install;
mod policy {
    include!(concat!(env!("WAO_RT"), "/policy.rs"));
}
mod recipes {
    include!(concat!(env!("WAO_RT"), "/recipes.rs"));
}

use serde_json::{json, Value as V};
use std::{
    env, fs,
    io::{self, Read, Write},
    os::windows::process::CommandExt,
    path::PathBuf,
    process::{Command, Stdio},
    sync::Arc,
};
type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
pub struct App {
    home: PathBuf,
    root: PathBuf,
    data: PathBuf,
    desc: V,
    grammar: V,
}

fn err(code: &str, message: &str) -> V {
    json!({"ok":false,"code":code,"message":message})
}
impl App {
    fn open(desktop: bool, native_only: bool) -> Result<Self> {
        let home = env::var_os("WAO_HOME")
            .map(PathBuf::from)
            .unwrap_or_else(|| {
                PathBuf::from(env::var_os("LOCALAPPDATA").unwrap_or_default()).join("WAO CAD 7")
            });
        let home = std::path::absolute(home)?;
        fs::create_dir_all(&home)?;
        let _splash = (desktop && !home.join("projects/R0001/report.json").is_file())
            .then(wao_desktop::splash);
        let root = install::load(&home)?;
        let data = home.join("projects");
        fs::create_dir_all(&data)?;
        let mut a = Self {
            home,
            root,
            data,
            desc: V::Null,
            grammar: V::Null,
        };
        if native_only {
            return Ok(a);
        }
        a.desc = a.worker("describe", &json!({}))?;
        a.grammar = a.worker("studio_describe", &json!({}))?;
        if !a.desc["schema"].is_object() || a.grammar["ok"] != true {
            return Err("未能读取建模参数定义".into());
        }
        a.desc["commands"] = json!(policy::OPS.iter().map(|op| op.0).collect::<Vec<_>>());
        a.desc["protocol"] = json!(4);
        if !a.data.join("R0001/report.json").is_file() {
            let built = a.worker(
                "initialize",
                &json!({"actor":"WAO","note":"法兰滑动轴承 · 初始装配"}),
            )?;
            if built["ok"] != true {
                return Err(format!("初始建模失败 · {}", built["message"]).into());
            }
        }
        Ok(a)
    }
    fn worker(&self, op: &str, arguments: &V) -> Result<V> {
        let mut proc = Command::new(self.root.join("runtime/python.exe"));
        proc.args(["-B", "-X", "utf8"])
            .arg(self.root.join("engine/bridge.py"))
            .current_dir(self.root.join("engine"))
            .env("WAO_DATA", &self.data)
            .env(
                "PATH",
                env::join_paths([
                    self.root.join("runtime"),
                    PathBuf::from(env::var("SystemRoot")?).join("System32"),
                ])?,
            )
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .creation_flags(0x08000000);
        let mut child = proc.spawn()?;
        let req = serde_json::to_vec(&(op, arguments))?;
        child
            .stdin
            .take()
            .ok_or("输入管道不可用")?
            .write_all(&req)?;
        let out = child.wait_with_output()?;
        if !out.status.success() {
            return Err(format!(
                "建模进程退出 {} {}",
                out.status,
                String::from_utf8_lossy(&out.stderr)
                    .chars()
                    .take(340)
                    .collect::<String>()
            )
            .into());
        }
        Ok(serde_json::from_slice(&out.stdout)?)
    }
    fn call(&self, op: &str, mut args: V, actor: &str) -> V {
        if !args.is_object() || !policy::OPS.iter().any(|a| a.0 == op) {
            return err("INVALID_REQUEST", "操作或参数错误");
        }
        if op == "describe" {
            return self.desc.clone();
        }
        if op == "studio_describe" {
            return self.grammar.clone();
        }
        if op == "studio_recipe" {
            return catalog::recipe(&args)
                .unwrap_or_else(|e| err("INVALID_RECIPE", &e.to_string()));
        }
        if op == "studio_preview" && actor != "工作台" {
            args.as_object_mut().unwrap().remove("mesh");
        }
        args["actor"] = json!(actor);
        if matches!(op, "preview" | "intent") {
            return flange::preflight(self, op, &args)
                .unwrap_or_else(|e| err("EXECUTION_FAILED", &e.to_string()));
        }
        if op.starts_with("native_") {
            return native::dispatch(self, op, &args)
                .unwrap_or_else(|e| err("NATIVE_ERROR", &e.to_string()));
        }
        if op == "quality_describe" {
            return quality::info();
        }
        if op.starts_with("eng_") {
            return studies::dispatch(self, op, &args)
                .unwrap_or_else(|e| err("STUDY_ERROR", &e.to_string()));
        }
        self.worker(op, &args)
            .unwrap_or_else(|e| err("ENGINE_ERROR", &e.to_string()))
    }
}
fn direct_file(s: &str) -> bool {
    let s = s.to_ascii_lowercase();
    !s.starts_with("--")
        && [".sldprt", ".sldasm", ".slddrw"]
            .iter()
            .any(|ext| s.ends_with(ext))
}
fn run(args: &[String]) -> Result<()> {
    let mode = args.first().map(String::as_str).unwrap_or("");
    if mode == "--version" {
        println!("WAO CAD {}", env!("CARGO_PKG_VERSION"));
        return Ok(());
    }
    if matches!(
        mode,
        "--import-v2" | "--import-v3" | "--import-v4" | "--import-v5" | "--import-v6"
    ) {
        let home = env::var_os("WAO_HOME")
            .map(PathBuf::from)
            .unwrap_or_else(|| {
                PathBuf::from(env::var_os("LOCALAPPDATA").unwrap_or_default()).join("WAO CAD 7")
            });
        let prior = PathBuf::from(args.get(1).ok_or("需要指明 2.0 至 6.0 的数据目录")?);
        let result = migrate::import(&std::path::absolute(home)?, &prior)?;
        println!("{result}");
        return Ok(());
    }
    let direct = direct_file(mode);
    let native_only = mode == "--open-native"
        || (mode == "--call" && args.get(1).is_some_and(|v| v.starts_with("native_")));
    let app = Arc::new(App::open(
        direct || matches!(mode, "" | "--studio"),
        native_only,
    )?);
    if direct {
        let key = format!(
            "sw-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)?
                .as_millis()
        );
        let mut files = vec![key.clone()];
        files.extend_from_slice(args);
        let r = native::open_files(&app, &files)?;
        if r["ok"] != true {
            return Err("原生文件打开失败".into());
        }
        return http::serve(app, 0, &format!("native.html?id={key}"));
    }
    match mode {
        "--mcp"|"--mcp-readonly"=>catalog::mcp(&app,mode=="--mcp-readonly"),
        "--open-native"=>{println!("{}",native::open_files(&app,&args[1..])?);Ok(())},
        "--call"=>{
            let op=args.get(1).ok_or("需要操作名称")?;
            let mut buf=String::new();
            if let Some(body)=args.get(2){buf=body.clone();}else{io::stdin().take(1048577).read_to_string(&mut buf)?;}
            let params=if buf.trim().is_empty(){json!({})}else{serde_json::from_str(&buf)?};
            println!("{}",app.call(op,params,"CLI"));
            Ok(())
        },
        "--serve"|""|"--studio"=>{
            let port=if let Some(i)=args.iter().position(|x|x=="--port"){args.get(i+1).ok_or("缺少端口号")?.parse::<u16>()?}else{8799};
            http::serve(app,port,mode)
        },
        _=>Err("用法 WAO-CAD [--studio | --serve [--port 8799] | --mcp | --mcp-readonly | --open-native id primary [refs...] | --call command JSON]".into())
    }
}
fn main() {
    let args: Vec<_> = env::args().skip(1).collect();
    if let Err(e) = run(&args) {
        if args.is_empty() || args[0] == "--studio" || direct_file(&args[0]) {
            let msg: Vec<u16> = format!("WAO CAD could not start / 启动失败\n{e}\0").encode_utf16().collect();
            let title: Vec<u16> = "WAO CAD\0".encode_utf16().collect();
            unsafe {
                windows_sys::Win32::UI::WindowsAndMessaging::MessageBoxW(
                    std::ptr::null_mut(),
                    msg.as_ptr(),
                    title.as_ptr(),
                    16,
                );
            }
        } else {
            eprintln!("{e}");
        }
        std::process::exit(1);
    }
}
