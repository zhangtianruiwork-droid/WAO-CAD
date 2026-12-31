# Your first WAO CAD contribution

[简体中文](#第一次参与-wao-cad) · [Contribution guide](../CONTRIBUTING.md) · [Review a label / 校对界面](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=04-language.yml)

Pick one task. A reproducible result or a small pull request is welcome in English or Chinese. Use public examples only.

## [#3 · Try a two-file geometry check](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/3)

**Any STEP-capable solid modeler or OpenSCAD** · [Watch the edit](https://zhangtianruiwork-droid.github.io/WAO-CAD/watch.html?lang=en) · [Get the two STEP files](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.2/WAO-CAD-7.0.2-Pulley-Example.zip)

Open each pulley in your usual CAD tool. Record the solid count, validity and volume in mm³. Subtract the eight-hole volume from the six-hole volume. Does it match **6,355.442 mm³**? [Reply in #3](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/3) with your software version and method, including any import failure. For OpenSCAD, the issue gives a smaller annular part to construct and measure at different tessellations. Either test works without installing WAO CAD.

## Review one English label · Browser only

1. Find `爆炸视图` in [the assembly toolbar](../web/assembly.html) and [the English catalog](../locales/assembly.json). Check whether **Exploded view** accurately describes the control.
2. For a wording issue, [search existing reports](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues) or suggest a change to the English value. Keep the Chinese key and placeholders intact.

**Include** the screen, current wording, proposed wording and why it helps. If you ran the desktop app, switch languages in the header and note any clipping and your window size. A source-only review is fine.

## [#1 · Check a split clamp after a dimension change](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/1)

**Windows x64 · [WAO CAD executable](../BUILD.md) · Python 3.11+ standard library**

1. Copy [the pulley test](../examples/pulley_roundtrip.py) to `examples/clamp_roundtrip.py`. Keep its temporary `WAO_HOME`. Use [split-clamp.json](../examples/split-clamp.json) and project ID `clamp` throughout.
2. Replace the pulley edits with a loop over 7 and 8 mm. Set only `spec["features"][6]["diameter"]` for the two front mounting holes. Commit each revision and pass the first revision as `base` for the second.
3. Replace the volume check. The Ø12 counterbores start at Z = 7 mm, so only 7 mm of each hole changes. Expected volume removed is **2 × π/4 × (8² − 7²) × 7 ≈ 164.933614 mm³**.

**Submit** the script and run command with two history entries, both STEP verification results and the measured difference. State your tolerance, for example ±0.001 mm³. Leave generated files out of the PR.

## [#2 · Test a read-only AI session](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/2)

**Windows x64 · WAO CAD · A desktop MCP client with stdio support**

Use [the local configuration](agents.md) with `--mcp-readonly` and a new `WAO_HOME`. Confirm `cad_studio_preview` is available and `cad_studio_commit` is absent. Try this prompt.

> Record the sample assembly history (cad_history) and the part list (cad_studio_list). Use cad_studio_recipe with kind=hub, w=100, h=24, t=8, bore=26 mm and count=6. Preview the part as demo-hub. Change only the fourth feature’s pattern count to eight and preview again. Report both volumes and saved flags. Repeat both history and list checks. Do not save.

**Share** your client version, redacted configuration, prompt and results in #2. Check for two `saved=false` responses and unchanged revision IDs and part lists. Include where the model ran and what left the computer. Remove tokens, usernames and private paths.

---

## 第一次参与 WAO CAD

任选一项，用中文或英文提交可复现实测记录或小型 PR。只使用公开样件。提交前请阅读[贡献指南](../CONTRIBUTING.md)。

### [#3 · 用你常用的 CAD 复测带轮](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/3)

**支持 STEP 的实体建模软件或 OpenSCAD** · [观看中文实录](https://zhangtianruiwork-droid.github.io/WAO-CAD/watch.html?lang=zh) · [下载两份 STEP 样件](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/download/v7.0.2/WAO-CAD-7.0.2-Pulley-Example.zip)

分别打开两个版本，记录实体数量、有效性和体积。用六孔版本减去八孔版本，看看结果是否接近 **6,355.442 mm³**。欢迎在 [#3](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/3) 留下软件版本、测量方法和结果，导入失败也值得记录。如果使用 OpenSCAD，可按帖中尺寸独立建立环形腹板，比较不同细分数下的体积差。两种方式都无需安装 WAO CAD。

### 校对一个英文术语 · 只需浏览器

1. 在[装配工具栏](../web/assembly.html)和[英文词表](../locales/assembly.json)中搜索 `爆炸视图`，看看 **Exploded view** 能否准确描述按钮的作用。
2. 如果发现表达问题，可以[查找已有反馈](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues)或直接改英文译文，保留中文键名和占位符。

**提交时**写清页面、原文、建议译法和理由。只看源码也能参与。如果运行了桌面版，可以在顶栏切换语言，补充窗口尺寸和文字截断情况。

### [#1 · 验证开口夹座改孔后的 STEP 文件](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/1)

**需要 Windows x64、[WAO CAD 可执行程序](../BUILD.md) 和 Python 3.11 或更新版本，只用标准库。**

1. 把[带轮测试](../examples/pulley_roundtrip.py)复制为 `examples/clamp_roundtrip.py`，保留临时 `WAO_HOME`。输入换成 [split-clamp.json](../examples/split-clamp.json)，项目 ID 统一改为 `clamp`。
2. 将原来的带轮编辑逻辑改为依次取 7 和 8 mm，只改前排两个安装孔的 `spec["features"][6]["diameter"]`。两版分别保存，第二版的 `base` 填第一版的版本号。
3. 改写体积断言。Ø12 沉孔从 Z = 7 mm 开始，每个孔只有 7 mm 深度受影响。理论上少了 **2 × π/4 × (8² − 7²) × 7 ≈ 164.933614 mm³** 材料。

**提交时**附脚本、运行命令、两条历史记录、两版 STEP 回读结果和实测体积差。注明允许误差，例如 ±0.001 mm³。生成文件留在本机。

### [#2 · 实测一次只读 AI 会话](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/2)

**需要 Windows x64、WAO CAD 和支持 stdio 的桌面 MCP 客户端。**

按[本地接入指南](agents.zh-CN.md)配置 `--mcp-readonly` 和全新的 `WAO_HOME`。确认工具列表包含 `cad_studio_preview`，且没有 `cad_studio_commit`。试试下面的提示词。

> 记录示例装配历史（cad_history）和零件列表（cad_studio_list）。用 cad_studio_recipe 生成轮毂，参数为 kind=hub、w=100、h=24、t=8、bore=26、count=6，长度单位 mm。以 demo-hub 为编号预览。仅把第四个特征的阵列数量改为 8，再次预览。给出两次体积和 saved 值。重新查看历史与零件列表，全程不要保存。

**在 #2 分享**客户端版本、脱敏配置、提示词和实测结果。核对两次均为 `saved=false`，版本号和零件列表保持不变。说明模型运行位置和哪些数据离开了电脑。删去令牌、用户名和私人路径。
