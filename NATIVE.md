# 7.0 原生文档使用指南

> 下面的原生文件名对应实验室合成样件。公开包不含这些原生图纸。请用自己的副本替换路径，先查看 [验收范围](ACCEPTANCE.md)。

独立包可以直接读取受支持的 SLDPRT、SLDASM 和 SLDDRW。打开时不要求 STEP、索引或原软件。原始文件按字节复制到第一版。所有写入都创建新版本，源目录保持不动。默认项目位于 `%LOCALAPPDATA%\WAO CAD 7\projects\native`。命令行、桌面和 MCP 共用同一个 WAO_HOME 时才能看见同一套项目。

## 支持范围

| 文件 | 已验证的操作 | 写回边界 |
|---|---|---|
| SLDPRT | 直接打开，查看已识别的特征、配置、草图、参数、方程和网格。可改部分轴向拉伸、孔底或切除尺寸，修复特定旧缓存。新增椭圆与三次样条轮廓的拉伸件、通孔与盲孔切换。 | 新增写回以 19000 版、单配置单实体样件为准。圆角、倒角和阵列样例测试的是上游尺寸变化。任意修剪曲面、布尔运算、面引用迁移、多配置同步均无普遍保证。 |
| SLDASM | 展开重复子装配，按实例路径合成位姿，解算刚性锁定链、支持的重合与距离约束，更新主文件的组件和位置缓存。 | 受支持的基准面与固定方向平移。子装配按刚体处理。混合锁定和基准面配合、任意转动或柔性联动不开放写回。见 [装配操作](ASSEMBLY7.md)。 |
| SLDDRW | 图页名、部分比例、成对视图和已有尺寸公差。支持单独刷新旧图，或在一次提交中联动更新矩形拉伸件和图纸。 | 正视与俯视、指定版式和数值宽度。不可任意增删公差或刷新剖面、装配图、明细表和形位公差。见 [图纸操作](DRAWING7.md)。 |

## 跨越孔底的原生写回

普通厚度修改可直接用一个文件。`Wave` 的通孔改盲孔、`Row` 的三孔同时改变时会增加面，旧实体没有可供移动的孔底。此时请提供同源零件的目标拓扑变体，或同项目已经存过的目标拓扑版本。该变体必须包含所需结构，尺寸不必与目标一致。实测用 18 mm 厚的变体生成 16 mm 厚的零件。返回 11 mm 时可取 12 mm 的首版为依据。

引擎会核对可识别的来源、配置、参数、草图与特征关系，核算目标尺寸，重建变体中对应的实体和显示记录，再写入当前源设计的新版本，同步已识别的质量记录。主文件可以单独复开。变体缺失、引用越界、设计不匹配、回读不一致时不会提交。匹配规则有意收窄，不能凭两个外形相似的零件互换内部数据。缩略图等未参与更新的内容可能保留旧状态。

样条样例是由三次非周期多项式样条及直线围成的平面轮廓，沿 Z 方向拉伸。检查覆盖完整且可确定端点的曲线。独立验证使用边界积分和 OCCT 重建结果互检。体积吻合并不能排除局部几何偏差，仍要检查关键截面、孔深和配合界面。

原生设计和 WAO 派生设计分别保留。对已支持的历史可选择重建可编辑 WAO 零件。使用 STEP 创建的派生件只能追加建模，不能恢复 STEP 里没有的历史。不会自动将派生件反写到原生文件。不要把引用件自动替换、文件扩展名或缩略图当作修改验证。

## 先核对几何再交付

1. 在文件页检查 `nativeVolume`、`rebuild.volume`、`cache.status`、`configurationFlag` 和解析诊断。独立的体积积分只对支持的轴向棱柱、圆柱、椭圆和特定样条拉伸边界有定义。其它实体可能只能读取显示网格或由历史重建。未解析的文档内容可能不在特征树中。
2. 驱动尺寸变更须经过原生记录写入、OCCT 单实体重建、STEP 回读、水平面匹配和原生几何回读。程序按解析出的点、直线、圆、平面、圆柱和受支持的曲线及拉伸曲面载体修改支持的实体分区，并按完整显示条带和质量记录更新缓存。重读校验不通过则中止写入。相同高度的不同孔底按轮廓位置和面积区分。
3. 已提交的 `refreshed` 表示更新了识别的原生实体、显示条带和质量记录。`consistent` 表示本次没有需要移动的实体端面，例如贯穿切除延长后结果相同。`volume_matched` 只表示独立积分与重建体积相符。`outdated` 表示检查发现体积不符，支持的旧版文件可以试用“修复旧版实体缓存”。`unverified` 或字段缺失表示证据不足。
4. `stale=false` 仅表示当前检查没有标记出过期。不应把此值解释为全部配置、工程图、轻量化数据、显示包围盒、缩略图或其他程序缓存均已刷新。保留原生配置更新标记，以便来源程序重新求解未验证数据。装配请另查 `position_cache_verified`、`assembly_box_mm`、`translation_groups` 和引用件哈希。
5. 下载“原生主文件”后在空项目中再次打开，核对特征、受约束参数和体积。装配和工程图需带同组引用件。归档中的 `design.json` 保存解析得到的设计记录，`summary.json` 包含诊断、缓存结果、文件摘要和操作信息。`native_verify` 校验存档完整性，不判定零件满足实际工况。重要图纸交付前需在接收方系统复核配置、截面、干涉、尺寸、公差和 BOM。

## 原生方程

`nativeEquations` 保存支持的配置记录中识别到的原始文本。`rebuild.equations` 表示独立求值器可计算的表达式。数值常量可能在中间设计数据中折叠，例如 `"D1@Seed"=3mm + 3mm` 仍可保留原式并锁定该从属尺寸。已验证两种方程文件修改无关基体厚度后，原式及求值在重开时一致。未知函数、跨文档变量、设计表和任意联动方程编辑未覆盖。

## 本地命令

在 Windows 包目录打开 PowerShell。图形界面也支持将原生文件直接拖到 EXE 图标上，不修改系统文件关联。以下脚本只在新编号上执行，重复运行会产生不同项目。

```powershell
$exe = ".\WAO-CAD-7.0-x64.exe"
$id = "trial-" + (Get-Date -Format "MMddHHmmss")
$src = ".\native-examples\input\Mount.SLDPRT"
$doc = & $exe --open-native $id $src | ConvertFrom-Json
$doc | Select-Object id,revision,file,nativeVolume,cache
$change = @{id=$id; base=$doc.revision; edit=@{type="dimension";name="D19@AXIS_04_Cut";value=24}}
$next = $change | ConvertTo-Json -Depth 8 -Compress | & $exe --call native_commit | ConvertFrom-Json
$next | Select-Object ok,revision,nativeVolume,cache,message
@{id=$id} | ConvertTo-Json -Compress | & $exe --call native_verify
```

装配主文件放在第二个参数，引用件按顺序追加。每个输入上限 96 MiB，合计 256 MiB，最多 128 个文件。可用 `--open-native` 读取同名组内的零件。独立版不会自行扫描企业共享盘查找缺失引用。

## AI 工作流程

先由工程师在本机选择文档。AI 调用 `cad_native_list` 和 `cad_native_inspect` 获取明确项目、版本及允许尝试的字段。只读取时使用 `--mcp-readonly`。连接云端模型前需单独评估是否允许向该模型传送参数、设计结构和诊断。离线环境请使用本地模型和本地 MCP 客户端。

写入时使用 `cad_native_commit`，传入 `id`、当前 `base` 和单一 `edit`。示例均省略外层参数。禁止在版本冲突后自动覆盖他人的变更。

| 操作 | edit 对象 |
|---|---|
| 改尺寸 | `{"type":"dimension","name":"D19@AXIS_04_Cut","value":24}` |
| 变体提供目标拓扑 | `{"type":"dimension","name":"D1@AxisBase","value":16,"variant":"WaveDeep.SLDPRT"}` |
| 用首版拓扑重新计算 | `{"type":"dimension","name":"D1@AxisBase","value":11,"variantRevision":"N0001"}` |
| 改图纸尺寸偏差 | `{"type":"drawingTolerance","name":"RD1@TopAxis","lower_mm":-0.29,"upper_mm":0.31}` |
| 联动零件与视图 | `{"type":"drawingRefresh","model":"Plate.SLDPRT","partEdit":{"type":"dimension","name":"D1@AxisBase","value":17}}` |
| 用已选新版模型刷新 | `{"type":"drawingRefresh"}` |
| 修复旧缓存 | `{"type":"repair"}` |
| 改零件特征名 | `{"type":"rename","name":"AxisBase","value":"AxisHead"}`，要求 UTF-8 与 UTF-16 长度均不变 |
| 移动组件 | `{"type":"translate","name":"Plate-3","value":[6,5,-2]}`，先检查会随动的组件 |
| 批量改图页 | `{"type":"sheets","changes":[{"name":"QA-sheet","value":"QA-panel"},{"name":"QA-other","value":"QA-details-2026"}]}` |
| 改比例 | `{"type":"sheetScale","name":"QA-sheet","numerator":1,"denominator":2}` |
| 另存历史版本 | `{"type":"restore","revision":"N0001"}` |

最后运行 `cad_native_verify`，检查新版本、文件摘要、方程、几何回读、受影响的配合和引用关系。设计未经人工复核不得自动发布。完整测试边界见 [验收记录](ACCEPTANCE.md)。
