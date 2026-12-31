//! Only unambiguous named length fields for a direct extrusion. Keep all
//! unrecognised history, assembly, equation and third-party payloads opaque.
use super::*;
use cache::{list, num};
use std::collections::{BTreeMap, BTreeSet};
pub fn retained(raw: &[u8], ir: &CadIr, e: &V) -> R<(Vec<u8>, V)> {
    let full = text(e, "name")?;
    let (sym, owner) = full.split_once('@').ok_or("缺少特征名")?;
    let native = serde_json::to_value(&ir.native)?;
    let data = &native["sldprt"];
    let features = list(&data["features"])?
        .iter()
        .filter(|f| f["name"] == owner)
        .collect::<Vec<_>>();
    if features.len() != 1
        || features[0]["xml_tag"] != "Extrusion"
        || !owner
            .chars()
            .all(|c| c.is_alphanumeric() || "_- ".contains(c))
        || !sym.chars().all(|c| c.is_ascii_alphanumeric())
    {
        return Err("需要唯一的拉伸或切除特征".into());
    }
    let feature = features[0];
    let old = text(&feature["parameters"], sym)?.parse::<f64>()?;
    let to = num(&e["value"])?;
    let mut streams = BTreeMap::new();
    let names = list(&data["feature_input_names"])?
        .iter()
        .filter(|x| x["value"] == sym)
        .map(|x| x["id"].as_str())
        .collect::<BTreeSet<_>>();
    for q in list(&data["feature_input_scalars"])? {
        if q["feature_ref"] != feature["id"] || !names.contains(&q["name"].as_str()) {
            continue;
        }
        if q["archive_class"] != "length"
            || q["role"] != "native"
            || (num(&q["value"])? * 1000. - old).abs() > 1e-7
        {
            return Err("特征标量与历史不一致".into());
        }
        let lane = list(&data["feature_input_lanes"])?
            .iter()
            .find(|x| x["id"] == q["parent"])
            .ok_or("缺少参数配置")?;
        let config = text(lane, "configuration")?.parse::<u32>()?;
        let name = format!("Contents/Config-{config}-ResolvedFeatures");
        if streams
            .insert(name, q["offset"].as_u64().ok_or("缺少标量偏移")? as usize)
            .is_some()
        {
            return Err("参数记录不唯一".into());
        }
    }
    if streams.is_empty() || streams.len() != ir.design.configurations.len() {
        return Err("存在无法定位的配置标量".into());
    }
    let mut xml_count = 0;
    let mut pmi_count = 0;
    let mut seen = 0;
    let pmi = list(&data["pmi_dimensions"])?
        .iter()
        .filter(|p| p["cad_text"] == full)
        .collect::<Vec<_>>();
    let (new, mut meta) = labels::named(
        raw,
        |n, b| {
            let mut changed = 0;
            if let Some(&o) = streams.get(n) {
                let slot = b
                    .get_mut(o..o.checked_add(8).ok_or("偏移溢出")?)
                    .ok_or("配置参数越界")?;
                if (f64::from_le_bytes(slot[..].try_into()?) * 1000. - old).abs() > 1e-7 {
                    return Err("配置旧值不匹配".into());
                }
                slot.copy_from_slice(&(to / 1000.).to_le_bytes());
                changed = 1;
                seen += 1;
            } else if n == "swXmlContents/KeyWords" {
                let off = usize::from(b.first() == Some(&0x86));
                let s = std::str::from_utf8(&b[off..])?;
                let marker = format!(" Name=\"{owner}\"");
                let (a, rest) = s.split_once(&marker).ok_or("未定位特征")?;
                if rest.contains(&marker)
                    || !a
                        .rsplit_once('<')
                        .is_some_and(|(_, t)| t.starts_with("Extrusion "))
                {
                    return Err("特征名称不唯一".into());
                }
                let (node, _) = rest.split_once("</Extrusion>").ok_or("不完整拉伸")?;
                let tag = format!("<Dimension Name=\"{sym}\">");
                let (pre, v) = node.split_once(&tag).ok_or("缺少尺寸")?;
                if pre.contains("<Extrusion") || v.contains(&tag) {
                    return Err("尺寸引用冲突".into());
                }
                let (value, _) = v.split_once("</Dimension>").ok_or("尺寸项未闭合")?;
                if (value.parse::<f64>()? - old).abs() > 1e-7 {
                    return Err("历史与标量不匹配".into());
                }
                let start = off + a.len() + marker.len() + pre.len() + tag.len();
                b.splice(start..start + value.len(), to.to_string().bytes());
                xml_count += 1;
                changed = 1;
            } else if n == "Contents/PMISemanticDataDB" {
                for q in &pmi {
                    let i = q["value_offset"].as_u64().ok_or("缺少 PMI 值")? as usize;
                    let slot = b
                        .get_mut(i..i.checked_add(8).ok_or("标注越界")?)
                        .ok_or("标注越界")?;
                    if q["reference_only"] != false
                        || (f64::from_be_bytes(slot[..].try_into()?) * 1000. - old).abs() > 1e-7
                    {
                        return Err("标注与参数旧值不一致".into());
                    }
                    slot.copy_from_slice(&(to / 1000.).to_be_bytes());
                    changed += 1;
                    pmi_count += 1;
                }
            } else if n == "swXmlContents/Features" {
                let xml = std::str::from_utf8(b)?;
                let old = "swConfigurationNeedsUpdate=\"NO\"";
                changed = xml.matches(old).count();
                if changed > 0 {
                    *b = xml
                        .replace(old, "swConfigurationNeedsUpdate=\"YES\"")
                        .into_bytes()
                }
            }
            Ok(changed)
        },
        2,
    )?;
    if seen != streams.len() || xml_count != 1 || pmi.len() != pmi_count {
        return Err("参数链写入不完整".into());
    }
    meta["path"] = json!("WAO retained length");
    Ok((new, meta))
}
