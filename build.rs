use std::{env, fs, path::PathBuf};
#[path = "locales/compile.rs"]
mod locales;
fn main() {
    // Keep the machine's checkout path out of include! source locations.
    let out = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    println!("cargo:rerun-if-changed=locales/compile.rs");
    locales::compile(&out);
    let base = PathBuf::from(env::var_os("CARGO_MANIFEST_DIR").unwrap());
    let rt = out.strip_prefix(&base)
        .map(|local| PathBuf::from("..").join(local))
        .unwrap_or_else(|_| out.clone());
    println!("cargo:rustc-env=WAO_RT={}", rt.display());
    for name in [
        "recipes", "policy", "grid", "elastic", "milling", "multi", "gdt", "post", "swrules",
        "replay",
    ] {
        let src = format!("src/{name}.rt");
        println!("cargo:rerun-if-changed={src}");
        let raw = fs::read_to_string(src).unwrap().replace("\r\n", "\n");
        let rust = raw
            .strip_prefix("#![dialect(Rust)]\n")
            .expect("Rattle Rust dialect only");
        fs::write(
            PathBuf::from(env::var_os("OUT_DIR").unwrap()).join(format!("{name}.rs")),
            rust,
        )
        .unwrap();
    }
    let res = env::current_dir().unwrap().join("wao.res");
    println!("cargo:rerun-if-changed=wao.res");
    if res.exists() {
        println!("cargo:rustc-link-arg=/MANIFEST:NO");
        println!("cargo:rustc-link-arg={}", res.display());
    }
}
