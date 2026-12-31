use std::{env, fs, path::PathBuf};
fn main() {
    // Keep the machine's checkout path out of include! source locations.
    let out = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    let base = PathBuf::from(env::var_os("CARGO_MANIFEST_DIR").unwrap());
    let rt = out.strip_prefix(&base)
        .map(|local| PathBuf::from("..").join(local))
        .unwrap_or_else(|_| out.clone());
    println!("cargo:rustc-env=WAO_RT={}", rt.display());
    for stem in [
        "records", "cache", "sheets", "drawing7", "nest", "profile7", "topology",
    ] {
        let src = format!("src/{stem}.rt");
        if !std::path::Path::new(&src).exists() {
            continue;
        }
        println!("cargo:rerun-if-changed={src}");
        let raw = fs::read_to_string(src).unwrap().replace("\r\n", "\n");
        let body = raw
            .strip_prefix("#![dialect(Rust)]\n")
            .expect("Rattle Rust dialect");
        fs::write(
            PathBuf::from(env::var_os("OUT_DIR").unwrap()).join(format!("{stem}.rs")),
            body,
        )
        .unwrap();
    }
}
