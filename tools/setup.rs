//! Build a portable executable locally. See BUILD.md for the exact sequence.
//! No installation service, admin elevation, or write to an existing project.
use sha2::{Digest, Sha256};
use std::{
    env, fs,
    io::{self, Write},
    path::{Path, PathBuf},
    process::Command,
};

type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;
const PAYLOADS: [(&str,&str);3] = [
    ("https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip",
     "009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b"),
    ("https://files.pythonhosted.org/packages/02/21/6fb80e2f962e8e855ec023ff63dea027be9cce857cb917ca89342a7c7f6d/cadquery_ocp_novtk-8.0.1.2.0-cp311-cp311-win_amd64.whl",
     "9d2b820e4673baef7e5be7a4f25cc3df25b57620b9ef1d489a11578a33c1f764"),
    ("https://files.pythonhosted.org/packages/7c/1f/768382eec43bdf998f9759bec6250a5eacfb34bca65ea6d657b2ae77f0d0/cadquery_ocp_proxy-8.0.1.2.0-py3-none-any.whl",
     "8b72d2a3c70d4da65e076dab6b526cce754a6f8a63c1c6881954ae034299be8c")
];
fn run(command: &mut Command, what: &str) -> Result<()> {
    if !command.status()?.success() {
        return Err(format!("{what} failed").into());
    }
    Ok(())
}
fn assemble(temp: &Path, to: &Path, cached: Option<&Path>) -> Result<()> {
    let sys =
        PathBuf::from(env::var_os("SystemRoot").ok_or("Windows is required")?).join("System32");
    for (url, expected) in PAYLOADS {
        let name = url.rsplit('/').next().unwrap();
        let file = temp.join(name);
        println!("  {name}");
        if let Some(dir) = cached {
            fs::copy(dir.join(name), &file)?;
        } else {
            run(
                Command::new(sys.join("curl.exe")).current_dir(temp).args([
                    "-q",
                    "--fail",
                    "--show-error",
                    "--location",
                    "--proto",
                    "=https",
                    "--proto-redir",
                    "=https",
                    "--connect-timeout",
                    "20",
                    "--max-time",
                    "600",
                    "--retry",
                    "2",
                    "-o",
                    name,
                    url,
                ]),
                "HTTPS download",
            )?;
        }
        if format!("{:x}", Sha256::digest(fs::read(&file)?)) != expected {
            return Err(format!("SHA-256 mismatch for {name}. No installation performed.").into());
        }
    }
    let runtime = temp.join("runtime");
    fs::create_dir(&runtime)?;
    run(
        Command::new(sys.join("tar.exe")).current_dir(temp).args([
            "-xf",
            "python-3.11.9-embed-amd64.zip",
            "-C",
            "runtime",
        ]),
        "Python extraction",
    )?;
    fs::write(
        temp.join("host.bin"),
        include_bytes!("../target/release/wao-cad.exe"),
    )?;
    fs::write(
        temp.join("core.lzma"),
        include_bytes!("../target/core.lzma"),
    )?;
    fs::write(
        temp.join("assemble.py"),
        include_bytes!("assemble_portable.py"),
    )?;
    run(
        Command::new(runtime.join("python.exe"))
            .current_dir(temp)
            .args(["-I", "-S", "-B", "-X", "utf8", "assemble.py"]),
        "Local assembly",
    )?;
    let packed = temp.join("assembled.exe");
    let version = Command::new(&packed)
        .current_dir(temp)
        .arg("--version")
        .output()?;
    if !version.status.success()
        || String::from_utf8_lossy(&version.stdout).trim() != concat!("WAO CAD ", env!("CARGO_PKG_VERSION"))
    {
        return Err("WAO CAD version check failed".into());
    }
    // Publish without replacing an existing program (including a concurrent setup).
    if fs::hard_link(&packed, to).is_err() {
        let mut input = fs::File::open(&packed)?;
        let mut output = fs::File::create_new(to)?;
        io::copy(&mut input, &mut output)?;
        output.sync_all()?;
    }
    println!(
        "Ready / 已完成\n{}\nSHA-256 {:x}",
        to.display(),
        Sha256::digest(fs::read(to)?)
    );
    Ok(())
}
fn prompt(s: &str) -> Result<String> {
    print!("{s} ");
    io::stdout().flush()?;
    let mut line = String::new();
    io::stdin().read_line(&mut line)?;
    Ok(line.trim().to_owned())
}
fn start() -> Result<()> {
    let args: Vec<_> = env::args_os().skip(1).collect();
    let cached = match args.as_slice() {
        [] => None,
        [flag] if flag == "--download" => None,
        [flag, dir] if flag == "--offline" => Some(PathBuf::from(dir)),
        _ => return Err("Usage: WAO-CAD-Setup-x64.exe [--download | --offline DIRECTORY]".into()),
    };
    let exe = env::current_exe()?;
    let folder = exe.parent().ok_or("Unable to locate setup folder")?;
    let dest = folder.join("WAO-CAD-7.0-x64.exe");
    if dest.exists() {
        return Err("WAO-CAD-7.0-x64.exe already exists. Use an empty folder. / 目标文件已存在，请使用空目录。".into());
    }
    println!(
        "WAO CAD   /   Windows x64   /   7.0 Preview\n\n{}",
        dest.display()
    );
    if args.is_empty() {
        println!("Download Python and Open CASCADE bindings from python.org and files.pythonhosted.org?\nSetup verifies SHA-256 and creates the app beside this file. No admin rights required.\n将从官方站点下载 Python 与 OCP 运行库，校验后在当前目录生成软件。");
        if !prompt("Continue / 继续？ [y/N]")?.eq_ignore_ascii_case("y") {
            return Ok(());
        }
    }
    let work = folder.join(format!(
        ".wao-setup-{}-{}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)?
            .as_nanos()
    ));
    fs::create_dir(&work)?;
    let result = assemble(&work, &dest, cached.as_deref());
    if fs::remove_dir_all(&work).is_err() {
        eprintln!("Temporary files retained in {}", work.display())
    }
    result
}
fn main() {
    let r = start();
    if let Err(e) = &r {
        eprintln!("Setup stopped / 安装已停止\n{e}")
    }
    if env::args_os().len() == 1 {
        let _ = prompt("Press Enter to close / 按回车退出");
    }
    if r.is_err() {
        std::process::exit(1)
    }
}
