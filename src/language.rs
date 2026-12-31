//! UI-only presentation. MCP, CLI, API clients and files retain their original values.
#[path = "../locales/engineering_data.rs"]
mod engineering_data;
use serde_json::Value;
use std::{fs, path::Path, sync::OnceLock};
include!(concat!(env!("OUT_DIR"), "/english.rs"));

pub fn use_english(home: &Path, query: &str, accept: Option<&str>) -> bool {
    // A one-page preview does not overwrite the saved choice.
    for item in query.split('&') {
        match item {
            "lang=en" => return true,
            "lang=zh" | "lang=zh-CN" => return false,
            _ => {}
        }
    }
    if let Ok(lang) = fs::read_to_string(home.join("ui-language")) {
        match lang.trim() {
            "en" => return true,
            "zh" => return false,
            _ => {}
        }
    }
    let mut preferred = true;
    let mut best = 0.0;
    for locale in accept.unwrap_or_default().split(',') {
        let mut parts = locale.trim().split(';');
        let code = parts
            .next()
            .unwrap_or_default()
            .trim()
            .split('-')
            .next()
            .unwrap_or_default();
        if code.is_empty() {
            continue;
        }
        let weight = parts
            .find_map(|s| s.trim().strip_prefix("q="))
            .map_or(1.0, |q| q.parse::<f32>().unwrap_or(0.0));
        if weight > best && weight <= 1.0 {
            best = weight;
            preferred = !code.eq_ignore_ascii_case("zh");
        }
    }
    preferred
}

fn label(s: &mut Value) {
    static LABELS: OnceLock<Value> = OnceLock::new();
    let labels = LABELS
        .get_or_init(|| serde_json::from_str(include_str!("../locales/model-data.json")).unwrap());
    if let Some(entry) = s.as_str().and_then(|key| labels.get(key)) {
        *s = entry.clone();
    }
}

fn diagnostic(s: &str) -> String {
    static ERRORS: OnceLock<Value> = OnceLock::new();
    let errors = ERRORS
        .get_or_init(|| serde_json::from_str(include_str!("../locales/errors.json")).unwrap());
    let (prefix, detail) = match s.split_once('：') {
        Some((head, tail)) if head.starts_with("特征 ") => (
            format!(
                "{}: ",
                head.replacen("特征 ", "Feature ", 1)
                    .replacen("实例 ", "Instance ", 1)
            ),
            tail,
        ),
        _ => (String::new(), s),
    };
    if let Some(en) = errors.get(detail).and_then(Value::as_str) {
        return prefix + en;
    }
    if let Some(code) = detail
        .strip_prefix("模型服务返回 HTTP ")
        .and_then(|s| s.split_once('，').map(|p| p.0))
    {
        return format!(
            "Model service returned HTTP {code}. Check the URL, model name and permissions."
        );
    }
    if let Some(ids) = detail.strip_prefix("约束冲突、退化或未收敛。请检查约束 ") {
        return format!(
            "{prefix}Conflicting, degenerate or unsolved constraints. Check constraints {ids}."
        );
    }
    if let Some((key, suffix)) = detail.split_once("须在 ") {
        if let Some((range, rule)) = suffix.split_once(" 之间") {
            let mut field = Value::String(key.into());
            label(&mut field);
            let integer = if rule.contains("整数") {
                " (integer)"
            } else {
                ""
            };
            return format!(
                "{prefix}{} must be in the range {}{integer}.",
                field.as_str().unwrap(),
                range.replace(" 到 ", " to ")
            );
        }
    }
    if let Some(key) = detail.strip_suffix("最多保留 3 位小数") {
        let mut field = Value::String(key.into());
        label(&mut field);
        return format!(
            "{prefix}Use up to three decimal places for {}.",
            field.as_str().unwrap()
        );
    }
    if detail
        .chars()
        .any(|c| ('\u{3400}'..='\u{9fff}').contains(&c))
    {
        return format!(
            "{prefix}Check the operation and its inputs. Original diagnostic: {detail}"
        );
    }
    prefix + detail
}

fn built_in_template(obj: &mut Value) {
    for k in ["name", "note"] {
        if let Some(v) = obj.get_mut(k) {
            label(v)
        }
    }
    if let Some(features) = obj.get_mut("features").and_then(Value::as_array_mut) {
        for f in features {
            if let Some(name) = f.get_mut("name") {
                label(name);
            }
        }
    }
}

pub fn present(path: &str, obj: &mut Value) {
    engineering_data::localize(path, obj);
    if obj.get("ok").and_then(Value::as_bool) == Some(false) {
        if let Some(msg) = obj.get_mut("message") {
            if let Some(s) = msg.as_str() {
                *msg = Value::String(diagnostic(s));
            }
        }
        return;
    }
    match path {
        "/samples.json" => {
            if let Some(samples) = obj.as_array_mut() {
                samples.iter_mut().for_each(built_in_template);
            }
        }
        "/api/studio_recipe" => built_in_template(obj),
        "/api/history" => {
            if let Some(items) = obj.get_mut("versions").and_then(Value::as_array_mut) {
                for item in items {
                    if item.get("revision").and_then(Value::as_str) == Some("R0001")
                        && item.get("actor").and_then(Value::as_str) == Some("WAO")
                    {
                        if let Some(v) = item.get_mut("note") {
                            label(v)
                        }
                    }
                    if let Some(actor) = item.get_mut("actor") {
                        label(actor)
                    }
                }
            }
        }
        "/api/describe" => {
            for k in ["materials", "labels", "parameters"] {
                if let Some(map) = obj.get_mut(k).and_then(Value::as_object_mut) {
                    for v in map.values_mut() {
                        if k == "parameters" {
                            if let Some(title) = v.get_mut(0) {
                                label(title);
                            }
                        } else {
                            label(v);
                        }
                    }
                }
            }
        }
        "/api/inspect" | "/api/commit" | "/api/restore" => {
            if let Some(rows) = obj.pointer_mut("/report/bom").and_then(Value::as_array_mut) {
                for row in rows {
                    for column in [1, 2] {
                        if let Some(cell) = row.get_mut(column) {
                            label(cell);
                        }
                    }
                }
            }
        }
        _ => {}
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn choices_and_auto_selection() {
        let home = std::env::temp_dir().join(format!(
            "wao-ui-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        fs::create_dir(&home).unwrap();
        assert!(use_english(&home, "", None));
        assert!(use_english(&home, "", Some("de-DE,en;q=0.8,zh;q=0.2")));
        assert!(!use_english(&home, "", Some("en;q=0.4,ZH-Hant;q=0.9")));
        fs::write(home.join("ui-language"), "zh").unwrap();
        assert!(!use_english(&home, "id=xyz", Some("en-US")));
        assert!(use_english(&home, "id=xyz&lang=en", Some("zh")));
        fs::remove_file(home.join("ui-language")).unwrap();
        fs::remove_dir(home).unwrap();
    }

    #[test]
    fn translate_only_ui_fields() {
        let mut obj = json!({"name":"法兰外径","parameters":{"outer":["法兰外径",12]},"schema":{"user":"法兰外径"}});
        let raw = obj.clone();
        present("/api/studio_inspect", &mut obj);
        assert_eq!(raw, obj);
        present("/api/describe", &mut obj);
        assert_eq!(obj["parameters"]["outer"][0], "Flange OD");
        assert_eq!(obj["name"], raw["name"]);
        assert_eq!(obj["schema"], raw["schema"]);
        assert_eq!(obj["parameters"]["outer"][1], 12);
    }

    #[test]
    fn every_workbench_has_english_html_and_scripts() {
        let web = Path::new(env!("CARGO_MANIFEST_DIR")).join("web");
        for file in fs::read_dir(web).unwrap().flatten() {
            let name = file.file_name();
            let name = name.to_str().unwrap();
            if name.ends_with(".html")
                || (name.ends_with(".js") && !matches!(name, "language.js" | "vendor.js"))
            {
                let asset = std::str::from_utf8(english_asset(name).expect(name)).unwrap();
                if name.ends_with(".html") {
                    assert!(
                        asset.contains("lang=\"en\"")
                            && asset.contains("language.js")
                            && asset.contains(".js?ui=en"),
                        "{name}"
                    );
                }
                for (line, value) in asset.lines().enumerate() {
                    if !value.trim_start().starts_with("//") {
                        assert!(
                            !value
                                .chars()
                                .any(|c| ('\u{3400}'..='\u{9fff}').contains(&c)),
                            "Missing translation in {}:{}",
                            name,
                            line + 1
                        );
                    }
                }
            }
        }
    }
}
