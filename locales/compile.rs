//! Compile the English workbenches from the same UI sources as Chinese.
//! No localization is performed on live DOM content, user models or command payloads.
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    path::Path,
};

const GROUPS: &[(&str, &str)] = &[
    ("model", "index.html app.js studio.html studio.js sketch.js assist.js showcase.js viewer.js"),
    ("assembly", "assembly.html assembly.js linkage.html linkage.js spatial.html spatial.js surface.html surface.js"),
    ("engineering", "native.html native.js native-preview.js quality.html quality.js engineering.html engineering.js field.js manufacture.html manufacture.js machine.html machine.js"),
];

fn read(path: &str) -> String {
    println!("cargo:rerun-if-changed={path}");
    fs::read_to_string(path)
        .unwrap_or_else(|e| panic!("{path}: {e}"))
        .replace("\r\n", "\n")
}

pub fn compile(out: &Path) {
    let mut module = String::from(
        "pub fn english_asset(name: &str) -> Option<&'static [u8]> {\n    match name {\n",
    );
    let mut names = BTreeSet::new();
    for (group, files) in GROUPS {
        let dict: BTreeMap<String, String> =
            serde_json::from_str(&read(&format!("locales/{group}.json"))).unwrap();
        let mut keys = BTreeMap::new();
        for key in dict.keys() {
            let initial = key.chars().next().expect("empty translation key");
            keys.entry(initial)
                .or_insert_with(Vec::new)
                .push(key.as_str());
        }
        for entries in keys.values_mut() {
            entries.sort_by_key(|s| std::cmp::Reverse(s.len()));
        }
        let mut used = BTreeSet::new();
        for name in files.split_whitespace() {
            assert!(names.insert(name));
            let src = read(&format!("web/{name}"));
            let mut rest = src.as_str();
            let mut dst = String::new();
            while let Some(first) = rest.chars().next() {
                if let Some(&key) = keys
                    .get(&first)
                    .and_then(|v| v.iter().find(|&&s| rest.starts_with(s)))
                {
                    dst.push_str(&dict[key]);
                    used.insert(key);
                    rest = &rest[key.len()..];
                } else {
                    dst.push(first);
                    rest = &rest[first.len_utf8()..];
                }
            }
            // Pin the entire import graph to the page's language, even when a second
            // window changes the user's default while this window is still open.
            dst = dst
                .replace("lang=\"zh-CN\"", "lang=\"en\"")
                .replace("'zh-CN'", "'en-US'");
            for (_, group_files) in GROUPS {
                for file in group_files
                    .split_whitespace()
                    .filter(|f| f.ends_with(".js"))
                {
                    for quote in ['\'', '"'] {
                        for prefix in ["./", "src="] {
                            let literal = if prefix == "./" {
                                format!("{quote}./{file}{quote}")
                            } else {
                                format!("src={quote}{file}{quote}")
                            };
                            dst = dst.replace(&literal, &literal.replace(".js", ".js?ui=en"));
                        }
                    }
                }
            }
            let dest = format!("en-{name}");
            fs::write(out.join(&dest), dst).unwrap();
            module.push_str(&format!("{name:?} => Some(include_bytes!({dest:?})),\n"));
        }
        for key in dict.keys().filter(|k| !used.contains(k.as_str())) {
            println!("cargo:warning=Unused {group} translation: {key}");
        }
    }
    module.push_str("_ => None,\n}}\n");
    fs::write(out.join("english.rs"), module).unwrap();
}
