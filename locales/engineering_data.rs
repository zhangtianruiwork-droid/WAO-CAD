//! Translate only UI metadata and generated report labels for English desktop requests.
//! User files, names, GD&T inputs, project history and exported archives stay intact.
use serde_json::Value;
use std::{collections::BTreeMap, sync::OnceLock};

fn terms() -> &'static BTreeMap<String, String> {
    static TERMS: OnceLock<BTreeMap<String, String>> = OnceLock::new();
    TERMS.get_or_init(|| {
        serde_json::from_str(include_str!("engineering-data.json"))
            .expect("engineering language data")
    })
}

fn translate(v: &mut Value) {
    if let Some(en) = v.as_str().and_then(|s| terms().get(s)) {
        *v = Value::String(en.clone());
    }
}

fn field(obj: &mut Value, key: &str) {
    if let Some(v) = obj.get_mut(key) {
        translate(v)
    }
}

// Only generated process text and warnings use formatted numbers.
fn generated(value: &mut Value) {
    translate(value);
    if let Value::String(s) = value {
        for term in [
            "结构钢",
            "铝合金",
            "不锈钢",
            "首版包络毛坯参考",
            "目标外形",
            "。按粗、精两阶段评审余量",
            "识别 ",
            " 个完整内圆柱面，按孔表和轴线分组。复核沉孔、盲孔和贯穿关系",
            "圆柱面 C",
            " 长径比超过 3，复核排屑和刀具刚性。",
        ] {
            if s.contains(term) {
                if let Some(label) = terms().get(term) {
                    *s = s.replace(term, label);
                }
            }
        }
    }
}

pub fn localize(path: &str, obj: &mut Value) {
    match path {
        "/api/fab_describe" => {
            if let Some(names) = obj.get_mut("names").and_then(Value::as_object_mut) {
                names.values_mut().for_each(translate);
            }
            if let Some(forms) = obj.get_mut("forms").and_then(Value::as_object_mut) {
                for form in forms.values_mut().filter_map(Value::as_object_mut) {
                    for descriptor in form.values_mut() {
                        if let Some(name) = descriptor.get_mut(0) {
                            translate(name)
                        }
                        if let Some(unit) = descriptor.get_mut(4) {
                            translate(unit)
                        }
                    }
                }
            }
        }
        "/api/fab_plan" => {
            // "features" is reused as a design input. Only translate the display table.
            if let Some(rows) = obj
                .pointer_mut("/documents/rows")
                .and_then(Value::as_array_mut)
            {
                for (i, cells) in rows.iter_mut().enumerate() {
                    if i == 0 {
                        if let Some(header) = cells.as_array_mut() {
                            header.iter_mut().for_each(translate)
                        }
                    } else if let Some(direction) = cells.get_mut(1) {
                        if matches!(direction.as_str(), Some("向上" | "向下")) {
                            translate(direction)
                        }
                    }
                }
            }
        }
        "/api/quality_describe" => {
            if let Some(kinds) = obj.get_mut("kinds").and_then(Value::as_object_mut) {
                kinds.values_mut().for_each(translate);
            }
            // Built-in sample only. Saved data comes through eng_inspect.
            for path in ["/example/frames", "/example/datums"] {
                if let Some(sample) = obj.pointer_mut(path).and_then(Value::as_array_mut) {
                    for item in sample {
                        field(item, "feature")
                    }
                }
            }
        }
        p if p.starts_with("/api/eng_") => {
            field(obj, "message");
            let has_finish = obj
                .pointer("/options/finish")
                .and_then(Value::as_str)
                .is_some_and(|s| !s.is_empty());
            let Some(summary) = obj.get_mut("summary") else {
                return;
            };
            field(summary, "material");
            field(summary, "tolerance");
            if !has_finish {
                field(summary, "finish");
            }
            if let Some(warnings) = summary.get_mut("warnings").and_then(Value::as_array_mut) {
                warnings.iter_mut().for_each(generated);
            }
            if let Some(rows) = summary.get_mut("rows").and_then(Value::as_array_mut) {
                for row in rows {
                    field(row, "label");
                    field(row, "method");
                }
            }
            if let Some(steps) = summary.get_mut("steps").and_then(Value::as_array_mut) {
                for step in steps.iter_mut().filter_map(Value::as_array_mut) {
                    if let [name, description, check] = step.as_mut_slice() {
                        // The middle field of a suggestion contains verbatim user input.
                        if name != "待审意见" {
                            generated(description);
                        }
                        translate(name);
                        translate(check);
                    }
                }
            }
        }
        p if p.starts_with("/api/native_") || p.starts_with("/native-") => field(obj, "message"),
        _ => return,
    }
    if obj.get("ok") == Some(&Value::Bool(false)) {
        field(obj, "message")
    }
}

#[cfg(test)]
mod tests {
    use super::localize;
    use serde_json::json;
    #[test]
    fn displays_generated_text_without_rewriting_user_data() {
        let mut result = json!({"name":"直线度","options":{"finish":"待指定"},"summary":{"finish":"待指定","material":"结构钢","rows":[{"feature":"直线度","label":"直线度"}],"steps":[["待审意见","结构钢","需工程师确认，未批准"],["来料复核","结构钢 · 首版包络毛坯参考 11 mm",""]] }});
        localize("/api/eng_inspect", &mut result);
        assert_eq!(result["name"], "直线度");
        let s = &result["summary"];
        assert_eq!(s["material"], "Structural steel");
        assert_eq!(s["finish"], "待指定");
        assert_eq!(s["rows"][0]["feature"], "直线度");
        assert_eq!(s["rows"][0]["label"], "Straightness");
        assert_eq!(s["steps"][0][1], "结构钢");
        assert_eq!(
            s["steps"][1][1],
            "Structural steel · Preliminary stock envelope 11 mm"
        );
    }
}
