use crate::{App, Result};
use serde_json::{json, Value as V};
use std::time::Duration;
use ureq::{
    tls::{RootCerts, TlsConfig, TlsProvider},
    Agent,
};

fn endpoint(body: &V) -> Result<url::Url> {
    let u = url::Url::parse(body["url"].as_str().unwrap_or_default())
        .map_err(|_| "请输入模型服务的完整 URL")?;
    if !u.username().is_empty()
        || u.password().is_some()
        || u.fragment().is_some()
        || u.query().is_some()
    {
        return Err("地址不可包含账号、密钥或查询参数".into());
    }
    if !matches!(u.host_str(), Some("localhost" | "127.0.0.1" | "[::1]"))
        && (body["allowRemote"] != true || u.scheme() != "https")
    {
        return Err("外部服务需要 HTTPS 及本次发送确认".into());
    }
    if !matches!(u.scheme(), "http" | "https") {
        return Err("仅支持 HTTP(S)".into());
    }
    Ok(u)
}

pub fn generate(app: &App, b: &V, english: bool) -> Result<V> {
    let url = endpoint(b)?;
    let key = b["key"].as_str().unwrap_or("").trim();
    let model = b["model"].as_str().unwrap_or("").trim();
    let prompt = b["prompt"].as_str().unwrap_or("").trim();
    if key.len() > 4096
        || !key.bytes().all(|v| v.is_ascii_graphic())
        || model.len() > 200
        || model.is_empty()
        || prompt.is_empty()
        || prompt.chars().count() > 2400
    {
        return Err("请检查模型名称、密钥及指令长度".into());
    }
    if !matches!(
        b["scope"].as_str(),
        Some("studio" | "assembly" | "engineering")
    ) {
        return Err("未知设计范围".into());
    }
    let is_part = b["scope"] == "studio";
    let project = b["scope"] == "engineering";
    let language = if english { "English" } else { "Chinese" };
    let plan = json!({"drawing":{"title":"1..30 chars","tolerance":"optional only when requested 0.001..5 mm","finish":"up to 24 chars","hidden":"boolean","note":"up to 96 chars"},"process":{"suggestions":format!("array of 1..8 brief {language} setup / inspection suggestions, max 160 chars each"),"note":"up to 120 chars"},"material":["steel","aluminum","stainless","abs"]});
    let (instructions, schema) = if project {
        ("Return JSON {material,drawing,process}. Use the supplied exact geometry and design intent. Preserve engineering units. Do not invent tolerances, measured values or material specifications. Use the user's selected material unless asked to change it. Include both drawing options and a reviewable process outline. No code, G-code or Markdown.",&plan)
    } else if is_part {
        ("Return a single JSON object with name (up to 64 chars) and the COMPLETE ordered features array for one connected solid. Preserve unrelated features when modifying. No id or revision, no Markdown.",&app.grammar)
    } else {
        ("Return one JSON object containing only changes, a sparse object with changed flange parameter keys. No formulas. Material is steel, aluminum or stainless. No Markdown.",&app.desc["schema"])
    };
    let sys=format!("You are a parametric mechanical CAD designer. All dimensions mm. Never execute commands. {instructions} Write new text in {language} unless asked otherwise. Keep existing names as provided. Grammar: {schema}");
    let user = json!({"instruction":prompt,"design":b["design"]}).to_string();
    let cfg = Agent::config_builder()
        .max_redirects(0)
        .timeout_global(Some(Duration::from_secs(100)))
        .proxy(None)
        .http_status_as_error(false)
        .tls_config(
            TlsConfig::builder()
                .provider(TlsProvider::NativeTls)
                .root_certs(RootCerts::PlatformVerifier)
                .build(),
        )
        .build();
    let agent: Agent = cfg.into();
    let mut request = agent
        .post(url.as_str())
        .header("content-type", "application/json");
    let protocol = b["protocol"].as_str().unwrap_or("chat");
    let payload = match protocol {
        "anthropic" => {
            request = request.header("anthropic-version", "2023-06-01");
            if !key.is_empty() {
                request = request.header("x-api-key", key);
            }
            json!({"model":model,"max_tokens":4096,"system":sys,"messages":[{"role":"user","content":user}]})
        }
        "gemini" => {
            if !key.is_empty() {
                request = request.header("x-goog-api-key", key);
            }
            json!({"system_instruction":{"parts":[{"text":sys}]},"contents":[{"role":"user","parts":[{"text":user}]}],"generationConfig":{"responseMimeType":"application/json"}})
        }
        "chat" => {
            if !key.is_empty() {
                request = request.header("authorization", format!("Bearer {key}"));
            }
            json!({"model":model,"messages":[{"role":"system","content":sys},{"role":"user","content":user}],"stream":false})
        }
        _ => return Err("未知接口类型".into()),
    };
    let mut response = request
        .send(payload.to_string())
        .map_err(|_| "模型服务未连接，请检查服务、路径与证书")?;
    if !response.status().is_success() {
        return Err(format!(
            "模型服务返回 HTTP {}，请检查地址、模型名或权限",
            response.status().as_u16()
        )
        .into());
    }
    let data: V = serde_json::from_str(
        &response
            .body_mut()
            .with_config()
            .limit(1048576)
            .read_to_string()
            .map_err(|_| "模型返回过大或无法读取")?,
    )
    .map_err(|_| "模型服务响应不是 JSON")?;
    let raw = match protocol {
        "anthropic" => data["content"]
            .as_array()
            .and_then(|a| a.iter().find_map(|o| o["text"].as_str())),
        "gemini" => data["candidates"][0]["content"]["parts"][0]["text"].as_str(),
        _ => data["choices"][0]["message"]["content"].as_str(),
    }
    .ok_or("未找到模型文本，请检查协议设置")?
    .trim();
    let raw = raw
        .strip_prefix("```json")
        .or_else(|| raw.strip_prefix("```"))
        .unwrap_or(raw)
        .trim_end_matches("```")
        .trim();
    let obj: V =
        serde_json::from_str(raw).map_err(|_| "模型没有返回可解析的设计 JSON，请简化指令")?;
    if project {
        let mut drawing = obj["drawing"].clone();
        let mut process = obj["process"].clone();
        if !drawing.is_object() || !process.is_object() || !process["suggestions"].is_array() {
            return Err("未返回图纸配置和工序建议".into());
        }
        if process.get("allowance").is_some()
            || process["note"]
                .as_str()
                .is_some_and(|v| v.chars().count() > 120)
            || drawing["note"]
                .as_str()
                .is_some_and(|v| v.chars().count() > 96)
        {
            return Err("工艺与图纸建议超出允许的参数范围".into());
        }
        let mat = obj.get("material").unwrap_or(&b["design"]["material"]);
        drawing["material"] = mat.clone();
        process["material"] = mat.clone();
        crate::studies::ensure_inputs(&drawing, "drawing")?;
        crate::studies::ensure_inputs(&process, "process")?;
        if drawing.get("tolerance").is_some() {
            crate::studies::number(&drawing, "tolerance", 0.0, 0.001, 5.0)?;
        }
        if process["suggestions"].as_array().is_none_or(|a| {
            a.is_empty()
                || a.len() > 8
                || a.iter().any(|x| {
                    x.as_str().is_none_or(|t| {
                        t.trim().is_empty()
                            || t.chars().count() > 160
                            || t.chars().any(char::is_control)
                    })
                })
        }) {
            return Err("工艺建议需要 1–8 行短文本".into());
        }
        return Ok(json!({"ok":true,"drawing":drawing,"process":process}));
    }
    if is_part {
        if !obj["features"].is_array() || !obj["name"].is_string() {
            return Err("模型未返回零件名称及特征数组".into());
        }
        let current = &b["design"]["features"][0];
        let next = &obj["features"][0];
        if (current["shape"] == "step" || next["shape"] == "step")
            && (current["shape"] != next["shape"] || current["asset"] != next["asset"])
        {
            return Err("模型试图替换导入的基体，已拒绝。请保留首个 STEP 特征".into());
        }
        Ok(json!({"ok":true,"name":obj["name"],"features":obj["features"]}))
    } else {
        let args = json!({"base":b["base"],"changes":obj.get("changes").unwrap_or(&obj)});
        Ok(app.call("preview", args, "模型草案"))
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn explicit_remote() {
        for url in [
            "http://example.com",
            "https://example.com",
            "https://localhost.evil.com",
            "file:///c:/a",
            "http://user@127.0.0.1/path",
        ] {
            assert!(endpoint(&json!({"url":url})).is_err());
        }
        assert!(endpoint(&json!({"url":"http://127.0.0.1:11434/v1/chat/completions"})).is_ok());
        assert!(endpoint(&json!({"url":"https://example.com","allowRemote":true})).is_ok());
    }
}
