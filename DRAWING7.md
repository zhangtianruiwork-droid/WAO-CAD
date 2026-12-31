# WAO 7.0 原生工程图

> 下面的原生文件名对应实验室合成样件。公开包不含这些原生图纸。请用自己的副本替换路径，先查看 [验收范围](ACCEPTANCE.md)。

打开 `Plate.SLDDRW` 时一并选择 `Plate.SLDPRT`。WAO 在本机读取图纸、核对所选零件的激活配置并生成关联投影。每次提交创建新版本，源文件保持不动。只打开图纸时可以读取已识别的标注，无法核对零件变化。

## 支持矩阵

| 操作 | 已验证范围 | 边界 |
|---|---|---|
| 图页与引用 | 单页多视图索引、多页改名、每页单视图的图页比例 | 多页视图无法唯一匹配时，停止关联写入 |
| 关联尺寸 | 线性参考尺寸、名义值、上下偏差及极限尺寸，单位 mm | 仅改写已存在的对称或双向公差，精度 0.01 mm，保持文字长度和类型。无公差标注不能追加公差块 |
| 原生刷新 | 已识别的 SW 19000 版，同一页正视与俯视，同配置、截面不变的单向矩形拉伸件 | 实测无标注、两个普通尺寸及两个带公差尺寸的布局。有标注时新厚度限两位整数毫米，还需满足视图比例和箭头空间要求 |
| 派生导出 | `views.svg`、`views.dxf` 可复核所选零件的线段、圆弧投影和已关联的外形尺寸 | 视图分开排列，显示所有边，圆弧按折线近似。未复原原图框、文字排版、消隐、剖面、明细表或完整形位公差 |

原生刷新会核对模型范围、视图变换和显示轮廓，更新适用的顶点、尺寸线、标注文字、备份与 PMI 语义记录。嵌入的文件缩略图仍可能显示旧状态。请用回读尺寸与投影核查结果。复杂曲面、装配工程图和任意拓扑变化后的无损写回尚未验证。

## 在发布目录运行示例

在 PowerShell 中用新的项目 ID 运行以下命令。示例按顺序使用 `N0001` 和 `N0002`。重复试验时换用新 ID，并以实际返回的 `revision` 作为下一次提交的 `base`。

```powershell
$axis = '.\WAO-CAD-7.0-x64.exe'
$files = '.\native-examples\v7\drawing'
& $axis --open-native drawtest7 "$files\Plate.SLDDRW" "$files\Plate.SLDPRT"
'{"id":"drawtest7","base":"N0001","edit":{"type":"drawingTolerance","name":"RD1@TopAxis","lower_mm":-0.29,"upper_mm":0.31}}' | & $axis --call native_commit
'{"id":"drawtest7","base":"N0002","edit":{"type":"drawingRefresh","model":"Plate.SLDPRT","partEdit":{"type":"dimension","name":"D1@AxisBase","value":17}}}' | & $axis --call native_commit
'{"id":"drawtest7"}' | & $axis --call native_verify
```

## AI 接口与回读

MCP 工具 `cad_native_commit` 使用与 `native_commit` 相同的 JSON 参数。提交前检查以下字段。

- `drawing_dimensions` 返回 `name`、`editable`、`kind`、`nominal_mm`、`model_mm`、`lower_mm`、`upper_mm` 和 `limit_mm`。偏差相对名义值输入，下偏差为负，上偏差为正，对称公差要求两者等幅。
- `drawing_links` 每个视图一项。核对 `model`、`configuration`、`cached_mm` 和 `projected_mm`。矩形范围依次为最小 X、最小 Y、最大 X、最大 Y，单位 mm。范围一致只说明外框匹配。
- `drawing_linked_editable` 为真时，可用返回的 `driver_name`、`driver_mm` 规划零件和图纸联动修改。已有新版零件且 `drawing_refreshable` 为真时，直接提交 `{"type":"drawingRefresh"}` 作为 `edit`。
- 检查 `drawing_warning`、`drawing_link_warnings` 及 `drawing_projection.views` 与 `total_views`。缺少引用、几何记录冲突或出现版本冲突时，重新读取当前版本并核对引用。

## 实测结果

示例零件原始尺寸为 80 × 40 × 12 mm。提交后俯视厚度为 17 mm，偏差为 −0.29 / +0.31 mm，极限尺寸为 16.71 至 17.31 mm。俯视轮廓下界从 77 变为 72 mm，正视宽度保持 80 ±0.16 mm。

最终独立版回归覆盖 7 组项目和 11 个拒绝写入用例，复测脚本为 `tools/test_drawing7_final.py`。另用装有 SOLIDWORKS 2026 的参考机复开上述联动样本，打开警告为零，强制重建前后两视图的轮廓、变换、标注位置、尺寸与公差一致。此项交叉验证限该样本。
