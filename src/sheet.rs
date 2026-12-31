//! OCCT provides the projected curves. Rust owns layout, annotations, DFM and process routing.
use crate::{
    studies::{material, number},
    Result,
};
use serde_json::{json, Value as V};
use std::{fmt::Write as _, fs, path::Path};
fn esc(text: &str) -> String {
    text.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
}
fn txt(svg: &mut String, x: f64, y: f64, size: f64, anchor: &str, text: &str) {
    let _ = write!(
        svg,
        r#"<text x="{x:.3}" y="{y:.3}" text-anchor="{anchor}" font-size="{size}">{}</text>"#,
        esc(text)
    );
}
fn dxf_path(buf: &mut String, layer: &str, p: &[[f64; 2]]) {
    let _ = write!(buf, "0\nLWPOLYLINE\n8\n{layer}\n90\n{}\n70\n0\n", p.len());
    for [x, y] in p {
        let _ = write!(buf, "10\n{x:.6}\n20\n{y:.6}\n");
    }
}
fn size_label(v: f64) -> String {
    format!("{v:.3}")
        .trim_end_matches('0')
        .trim_end_matches('.')
        .to_owned()
}
fn arrow(s: &mut String, x: f64, y: f64, len: f64, value: f64, vertical: bool, side: f64) {
    let rot = if vertical { -90 } else { 0 };
    let gap = side * 9.;
    let _ = write!(
        s,
        r#"<g transform="translate({x} {y}) rotate({rot})"><path class="dim" d="M0 0v{}M{len} 0v{}M0 {gap}H{len}" /><path d="M0 {gap}l2.8 -0.6v1.2zM{len} {gap}l-2.8 -0.6v1.2z"/>"#,
        gap + side * 2.,
        gap + side * 2.
    );
    txt(s, len * 0.5, gap - 1., 3.3, "middle", &size_label(value));
    s.push_str("</g>");
}
fn routes(spec: &V, cy: &[V], dims: [f64; 3], extra: f64, vol: f64, o: &V) -> Result<(V, String)> {
    let (mat, density, _, _) = material(o)?;
    let mut seq: Vec<[String; 3]> = vec![];
    let mut warnings =
        vec!["自动工艺草案。工序、材料牌号、装夹、检测和余量须由工艺人员确认。".to_owned()];
    let stock = dims.map(|x| x + extra * 2.);
    let stock_volume = stock.iter().product::<f64>();
    let features = spec["features"].as_array().ok_or("缺少特征")?;
    let fab = features
        .first()
        .and_then(|x| x["kind"].as_str())
        .unwrap_or("");
    let mut push = |name: &str, detail: String, check: &str| {
        seq.push([name.to_owned(), detail, check.to_owned()])
    };
    push(
        "来料复核",
        format!(
            "{} · 首版包络毛坯参考 {:.2} × {:.2} × {:.2} mm",
            mat, stock[0], stock[1], stock[2]
        ),
        "确认材料证明、毛坯形式、余量与工装",
    );
    match fab {
        "sheet" => push(
            "下料与折弯",
            "按展开图确认折弯顺序和回弹。以制造工作台展开尺寸为准".into(),
            "复核展开长度、折弯半径及方向",
        ),
        "weldment" => push(
            "型材与组焊",
            "按下料清单分组，制定定位和组焊顺序".into(),
            "检查切长、对角线、焊接变形",
        ),
        "surface" => push(
            "放样成形",
            "按截面和导向方向检查曲面过渡，评估刀具可达性".into(),
            "建立截面检测样板或三坐标程序",
        ),
        _ => {
            push(
                "建立基准",
                "根据最稳定的装夹面决定工件零位，记录设计原点至工装的偏置".into(),
                "复核平面、装夹与定位重复性",
            );
            if features
                .iter()
                .any(|v| v["shape"] == "revolve" || v["mode"] == "revolve")
            {
                push(
                    "回转轮廓",
                    "优先识别共轴轴段、端面和内孔，必要时分别装夹".into(),
                    "同轴性、轴向台阶与肩部圆角",
                );
            }
            push(
                "外形与台阶",
                format!(
                    "目标外形 {:.3} × {:.3} × {:.3} mm。按粗、精两阶段评审余量",
                    dims[0], dims[1], dims[2]
                ),
                "按图纸尺寸逐项复测",
            );
        }
    }
    let count = cy.iter().filter(|c| c["internal"] == true).count();
    if count > 0 {
        push(
            "内圆柱面",
            format!("识别 {count} 个完整内圆柱面，按孔表和轴线分组。复核沉孔、盲孔和贯穿关系"),
            "确认孔径、深度与位置。分段孔可能对应多个面",
        );
        for (i, c) in cy.iter().enumerate() {
            if c["internal"] == true
                && c["length"].as_f64().unwrap_or(0.) > 3. * c["diameter"].as_f64().unwrap_or(0.)
            {
                warnings.push(format!(
                    "圆柱面 C{} 长径比超过 3，复核排屑和刀具刚性。",
                    i + 1
                ));
            }
        }
    }
    if features
        .iter()
        .any(|v| v["op"] == "cut" && v["shape"] != "cylinder")
    {
        push(
            "槽与型腔",
            "根据特征树检查毛坯可达性及清角条件".into(),
            "核查刀具干涉、内角与槽底尺寸",
        );
    }
    push(
        "去毛刺与终检",
        "结合零件用途明确边缘状态和表面处理，完成检测记录".into(),
        "核对版本、尺寸、公差及外观",
    );
    let mut draft = vec![];
    if let Some(items) = o.get("suggestions") {
        for item in items
            .as_array()
            .filter(|x| x.len() <= 8)
            .ok_or("最多八条补充意见")?
        {
            let v = item
                .as_str()
                .filter(|s| s.chars().count() <= 160 && !s.chars().any(char::is_control))
                .ok_or("工艺建议格式不正确")?;
            draft.push(v.to_owned());
            push("待审意见", v.to_owned(), "需工程师确认，未批准");
        }
    }
    let mut csv = "\u{feff}序号,工序,内容,检验\n".to_owned();
    for (i, line) in seq.iter().enumerate() {
        let quoted = line
            .iter()
            .map(|v| {
                format!(
                    "\"{}{}\"",
                    if v.trim_start().starts_with(['=', '+', '-', '@']) {
                        "'"
                    } else {
                        ""
                    },
                    v.replace('"', "\"\"")
                )
            })
            .collect::<Vec<_>>();
        writeln!(csv, "{},{}", (i + 1) * 10, quoted.join(","))?;
    }
    let details = json!({"steps":seq,"mass_g":vol*density/1e6,"density":density,"material":mat,"stock_mm":stock,"stock_mass_g":stock_volume*density/1e6,
        "utilization_pct":vol*100./stock_volume,"features":features.len(),"hole_faces":count,"warnings":warnings,"suggestions":draft});
    Ok((details, csv))
}
pub fn generate(
    mode: &str,
    tmp: &Path,
    o: &V,
    spec: &V,
    pr: &V,
    b: [f64; 6],
    vol: f64,
) -> Result<V> {
    let (mat, density, _, _) = material(o)?;
    let dims = [b[3] - b[0], b[4] - b[1], b[5] - b[2]];
    let cy = pr["cylinders"].as_array().ok_or("未提取圆柱面")?;
    if mode == "process" {
        let (summary, csv) = routes(spec, cy, dims, number(o, "allowance", 2., 0., 50.)?, vol, o)?;
        fs::write(tmp.join("process.csv"), csv)?;
        return Ok(summary);
    }
    let hidden = o["hidden"].as_bool().unwrap_or(true);
    let title = o["title"]
        .as_str()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or_else(|| spec["name"].as_str().unwrap_or("零件"));
    let fit = (130. / dims[0]).min(92. / dims[1]).min(79. / dims[2]);
    let scale = [
        100., 50., 20., 10., 5., 2., 1., 0.5, 0.2, 0.1, 0.05, 0.02, 0.01, 0.005, 0.002, 0.001,
    ]
    .into_iter()
    .find(|v| *v <= fit)
    .ok_or("尺寸超出绘图范围")?;
    let scale_tag = if scale >= 1. {
        format!("{scale:.0}:1")
    } else {
        format!("1:{:.0}", 1. / scale)
    };
    let mut svg = String::from(
        r##"<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 420 297">
    <style>text{font-family:'Microsoft YaHei UI',Arial,sans-serif;fill:#10263f}.edge,.hide,.dim,.axis,.border{fill:none;stroke-linejoin:round;stroke-linecap:round;stroke:#182d45;stroke-width:.35}.hide{stroke-width:.19;stroke-dasharray:2,1;stroke:#627186}.dim{stroke:#294d70;stroke-width:.17}.axis{stroke:#2e6094;stroke-dasharray:3,.9,.5,.9;stroke-width:.17}.border{stroke-width:.5}</style><rect width="420" height="297" fill="white"/><path class="border" d="M10 8H412V289H10ZM10 255H412M316 8V255M10 25H316"/></svg>"##,
    );
    svg.truncate(svg.len() - 6);
    txt(
        &mut svg,
        16.,
        19.,
        5.,
        "start",
        &format!(
            "WAO    /    {}",
            title.chars().take(28).collect::<String>()
        ),
    );
    txt(
        &mut svg,
        308.,
        19.,
        3.3,
        "end",
        "第三角投影     ·     尺寸单位 mm",
    );
    let mut dxf="0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1015\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n".to_owned();
    let centers = [(99., 196.), (99., 85.), (242., 196.), (242., 85.)];
    let mut count = 0;
    let mut top_off = [0.; 2];
    for (i, (cx, cy)) in centers.into_iter().enumerate() {
        let view = &pr["views"][i];
        let vis: Vec<Vec<[f64; 2]>> = serde_json::from_value(view["visible"].clone())?;
        let mut min = [f64::INFINITY; 2];
        let mut max = [f64::NEG_INFINITY; 2];
        for pt in vis.iter().flatten() {
            for a in 0..2 {
                min[a] = min[a].min(pt[a]);
                max[a] = max[a].max(pt[a]);
            }
        }
        let w = max[0] - min[0];
        let h = max[1] - min[1];
        let s = if i == 3 {
            (120. / w).min(92. / h)
        } else {
            scale
        };
        let ox = cx - (min[0] + max[0]) * s * 0.5;
        let oy = cy + (min[1] + max[1]) * s * 0.5;
        if i == 1 {
            top_off = [ox, oy];
        }
        let back: Vec<Vec<[f64; 2]>> = if hidden && i != 3 {
            serde_json::from_value(view["hidden"].clone())?
        } else {
            vec![]
        };
        for (class, paths) in [("hide", back), ("edge", vis)] {
            for line in paths {
                let mut cmd = String::new();
                let mut world = Vec::with_capacity(line.len());
                for [x, y] in line {
                    let px = ox + x * s;
                    let py = oy - y * s;
                    write!(
                        cmd,
                        "{}{px:.4},{py:.4}",
                        if cmd.is_empty() { "M" } else { "L" }
                    )?;
                    world.push([px / scale, (297. - py) / scale]);
                }
                write!(svg, r#"<path class="{class}" d="{cmd}"/>"#)?;
                if i != 3 {
                    dxf_path(
                        &mut dxf,
                        if class == "edge" { "PROFILE" } else { "HIDDEN" },
                        &world,
                    );
                }
                count += 1;
            }
        }
        let ww = w * s;
        let hh = h * s;
        if i == 0 {
            arrow(&mut svg, cx - ww / 2., cy + hh / 2., ww, dims[0], false, 1.);
            arrow(&mut svg, cx - ww / 2., cy + hh / 2., hh, dims[2], true, -1.);
        } else if i == 2 {
            arrow(&mut svg, cx - ww / 2., cy + hh / 2., ww, dims[1], false, 1.);
        }
        txt(
            &mut svg,
            cx,
            if i % 2 == 1 { 139. } else { 251. },
            3.1,
            "middle",
            ["主视图", "俯视图", "右视图", "轴测图 · 示意"][i],
        );
    }
    dxf.push_str("0\nENDSEC\n0\nEOF\n");
    txt(
        &mut svg,
        321.,
        19.,
        4.,
        "start",
        "内圆柱面表   /   XY 中心坐标",
    );
    let mut table = "\u{feff}face,internal,diameter,length,x0,y0,z0,x1,y1,z1\n".to_owned();
    let mut shown = 0;
    for (j, c) in cy.iter().enumerate() {
        let ends: [[f64; 3]; 2] = serde_json::from_value(c["ends"].clone())?;
        let [x, y, z] = ends[0];
        let [u, v, w] = ends[1];
        let diameter = c["diameter"].as_f64().ok_or("孔径缺失")?;
        let length = c["length"].as_f64().ok_or("孔长缺失")?;
        writeln!(
            table,
            "C{},{},{diameter},{length},{x},{y},{z},{u},{v},{w}",
            j + 1,
            c["internal"]
        )?;
        if c["internal"] != true {
            continue;
        }
        if shown < 17 {
            txt(
                &mut svg,
                321.,
                32. + shown as f64 * 8.2,
                2.85,
                "start",
                &format!(
                    "C{}   Ø{:.2}   L{:.2}    ({:.2}, {:.2})",
                    j + 1,
                    diameter,
                    length,
                    x,
                    y
                ),
            );
        }
        if (x - u).hypot(y - v) < 1e-5 {
            let (px, py) = (top_off[0] + x * scale, top_off[1] - y * scale);
            let r = diameter * scale / 2. + 1.6;
            write!(
                svg,
                r#"<path class="axis" d="M{} {py}h{}M{px} {}v{}"/>"#,
                px - r,
                2. * r,
                py - r,
                2. * r
            )?;
        }
        shown += 1;
    }
    let tol = if o.get("tolerance").is_some() {
        format!("±{} mm", size_label(number(o, "tolerance", 0., 0.001, 5.)?))
    } else {
        "待指定".into()
    };
    let finish = o["finish"]
        .as_str()
        .filter(|s| !s.is_empty())
        .unwrap_or("待指定");
    svg.push_str(r#"<path class="dim" d="M316 25H412M316 174H412M316 221H412M125 255V289M236 255V289M320 255V289"/>"#);
    for (j, line) in [
        format!("共 {shown} 个内圆柱面 · 明细见 CSV"),
        "中心坐标采用模型原点，斜孔以端点表为准。".into(),
        format!("外形尺寸公差    {tol}"),
        format!(
            "表面要求    {}",
            finish.chars().take(20).collect::<String>()
        ),
        "工程审阅稿 · 未签发".into(),
    ]
    .iter()
    .enumerate()
    {
        txt(&mut svg, 321., 182. + j as f64 * 8., 3.1, "start", line);
    }
    for (j, chars) in o["note"]
        .as_str()
        .unwrap_or("")
        .chars()
        .collect::<Vec<_>>()
        .chunks(24)
        .take(4)
        .enumerate()
    {
        txt(
            &mut svg,
            321.,
            230. + j as f64 * 6.3,
            3.1,
            "start",
            &chars.iter().collect::<String>(),
        );
    }
    for (x, k, v) in [
        (
            16.,
            "零件 / 版本",
            format!(
                "{}   /   {}",
                spec["id"].as_str().unwrap_or(""),
                spec["revision"].as_str().unwrap_or("")
            ),
        ),
        (
            131.,
            "材料 / 估算质量",
            format!("{mat} · {:.2} g", vol * density / 1e6),
        ),
        (242., "图幅 / 比例", format!("A3    {scale_tag}")),
        (326., "自动投影 / 审核", "WAO     1 / 1".to_owned()),
    ] {
        txt(&mut svg, x, 266., 3.4, "start", k);
        txt(&mut svg, x, 281., 4.4, "start", &v);
    }
    svg.push_str("</svg>");
    fs::write(tmp.join("drawing.svg"), svg)?;
    fs::write(tmp.join("drawing.dxf"), dxf)?;
    fs::write(tmp.join("elements.csv"), table)?;
    Ok(
        json!({"scale":scale_tag,"projection":"third-angle","curves":count,"dimensions_mm":dims,"material":mat,"mass_g":vol*density/1e6,"hole_faces":shown,"tolerance":tol,"finish":finish,
       "warnings":["工程审阅稿。SVG 标注外形与内圆柱面，DXF 为 1:1 三视图线条。工艺基准、形位公差与完整尺寸链需补充审核。"]}),
    )
}
