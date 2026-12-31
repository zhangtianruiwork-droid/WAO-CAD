//! Standalone in-guest verification. Build for x86_64-pc-windows-msvc with static CRT.
use std::{
    env, fs,
    io::{self, Write},
    path::Path,
    process::Command,
    time::Instant,
};
#[link(name = "kernel32")]
extern "system" {
    fn GetModuleHandleA(name: *const u8) -> isize;
    fn GetProcAddress(module: isize, name: *const u8) -> usize;
    fn SetErrorMode(mode: u32) -> u32;
}
#[link(name = "ntdll")]
extern "system" {
    fn RtlGetVersion(version: *mut u32) -> i32;
}

fn log(line: &str) {
    println!("{}", line);
    let _ = io::stdout().flush();
    let mut out = fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open("RUN.TXT")
        .unwrap();
    writeln!(out, "{}", line).unwrap();
    out.sync_data().unwrap();
}
fn save(name: &str, data: &[u8]) -> io::Result<()> {
    let mut file = fs::File::create_new(name)?;
    file.write_all(data)?;
    file.sync_all()
}

fn main() -> io::Result<()> {
    let mut ver = [0u32; 71];
    ver[0] = 284;
    unsafe {
        SetErrorMode(0x8003);
        assert_eq!(RtlGetVersion(ver.as_mut_ptr()), 0);
        let nt = GetModuleHandleA(b"ntdll.dll\0".as_ptr());
        assert_ne!(nt, 0);
        let wine = GetProcAddress(nt, b"wine_get_version\0".as_ptr()) != 0;
        log(&format!(
            "NT_KERNEL={}.{}.{} WINE={wine}",
            ver[1], ver[2], ver[3]
        ));
        assert!(!wine);
    }
    let home = env::var("WAO_HOME").expect("Set isolated WAO_HOME");
    let projects = Path::new(&home).join("projects");
    assert!(
        !Path::new(&home).exists(),
        "Guest requires a new test drive"
    );
    fs::create_dir("reports")?;
    let exe = env::current_dir()?.join("WAO.EXE");
    let cfg = fs::read_to_string("PLAN.TXT")?;
    let mut failed = 0usize;
    for line in cfg.lines().filter(|line| !line.is_empty()) {
        let mut tokens = line.split('|');
        let name = tokens.next().unwrap();
        if name == "fresh" {
            let key = tokens.next().unwrap();
            let path = Path::new("fresh").join(key);
            fs::create_dir_all(&path)?;
            for doc in tokens {
                let orig = projects.join("native").join(key).join("N0002").join(doc);
                if orig.is_file() {
                    fs::copy(orig, path.join(doc))?;
                } else {
                    failed += 1;
                    log(&format!("NO_SAVED_FILE {key} {doc}"));
                }
            }
            if projects.is_dir() {
                fs::rename(&projects, format!("saved-{key}"))?;
                assert!(!projects.exists());
                log(&format!("EMPTY_PROJECTS {key}"));
            }
            continue;
        }
        let allow_fail = name.starts_with("negative-");
        let started = Instant::now();
        log(&format!("BEGIN {name}"));
        let output = Command::new(&exe).args(tokens).output()?;
        let code = output.status.code().unwrap_or(-1);
        save(&format!("reports/{name}.json"), &output.stdout)?;
        if !output.stderr.is_empty() {
            save(&format!("reports/{name}.err"), &output.stderr)?;
        }
        log(&format!(
            "RET {name} {code} {}ms {}bytes",
            started.elapsed().as_millis(),
            output.stdout.len()
        ));
        if !allow_fail && (!output.status.success() || output.stdout.is_empty()) {
            failed += 1;
            let len = output.stderr.len().min(220);
            log(&String::from_utf8_lossy(&output.stderr[..len]));
            if code < 0 {
                break;
            }
        }
    }
    log(&format!("END failures={failed}"));
    if failed > 0 {
        std::process::exit(2);
    }
    Ok(())
}
