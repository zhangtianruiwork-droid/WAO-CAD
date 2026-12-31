# WAO 7.0 原生装配

> 下面的原生文件名对应实验室合成样件。公开包不含这些原生图纸。请用自己的副本替换路径，先查看 [验收范围](ACCEPTANCE.md)。

本页介绍独立引擎读取、求解和写回 SLDASM 的范围。打开样件时，请从同一目录选择主文件和所有引用文件。三个样件目录中的 Plate.SLDPRT 分属不同文档，不能混用。

## 支持范围

| 能力 | 已实现 | 限制 |
|---|---|---|
| 嵌套装配 | 展开重复引用，按完整路径区分同名组件，合成局部与世界变换 | 最多展开 32 层、4096 个实例。实测最深 3 层 |
| 刚性锁定 | 求解锁定链、固定端、自由度与闭环残差，整组平移 | 子装配按刚体处理，不能单独拖动刚体内的零件 |
| 基准面配合 | 重合、字面距离、各轴平移许可和从动位移 | 同向、经过组件原点、法向为正 X、Y 或 Z 的基准面。暂不支持与锁定配合混用 |
| 原生写回 | 更新主文件的配置、组件树、显示、配合端点、包围盒，回读比对设计记录 | 限已识别的 19000 单配置、单位比例、无旋转、可见且未抑制的刚性装配。顶层 2–128 个组件，展开最多 512 个 |
| 工程校验 | 检查位置残差、约束秩、重复约束、引用和缓存一致性 | 位置容限为 0.0000001 mm。自由度针对当前方位。保留原缩略图，不用它判定实际位姿 |

柔性子装配、跨层配合、任意轴旋转和其他未知配合不开放写回。嵌套装配缺引用或发现子装配记录与主文件缓存冲突时，平移请求会失败，原版本不变。

## 三个操作示例

| 目录与主文件 | 同目录引用 | 请求 | 验收结果 |
|---|---|---|---|
| assembly / Nest.SLDASM | Block.SLDASM、Unit.SLDASM、Plate.SLDPRT | Block-2 平移 [32, -4, 11] mm | 3 层共 18 个实例，含 12 个零件。两条锁定配合联动 15 个实例，其余 3 个不动 |
| planes / Slide.SLDASM | Plate.SLDPRT | Plate-2 平移 [24, 0, 0] mm | 保持 3 个重合与 60 mm 距离。两个滑块各保留 X 向自由度。含 Y 或 Z 位移的请求整体拒绝 |
| coupled / Coupled.SLDASM | Plate.SLDPRT | Plate-2 平移 [24, 5, 0] mm | Plate-3 跟随 [24, 0, 0] mm，保持 X 方向 180 mm 间距 |

## AI 与命令行

从样件的 assembly 目录运行以下命令。示例假定 WAO-CAD-7.0-x64.exe 在命令搜索路径中，nest7 是未使用过的项目编号。

~~~text
WAO-CAD-7.0-x64.exe --open-native nest7 Nest.SLDASM Block.SLDASM Unit.SLDASM Plate.SLDPRT
~~~

将以下 JSON 作为 `native_commit` 的请求体。命令行入口为 `WAO-CAD-7.0-x64.exe --call native_commit`，通过标准输入传入单个 JSON 对象。后续编辑应把 base 改为当前版本。

~~~json
{
  "id": "nest7",
  "base": "N0001",
  "edit": {"type": "translate", "name": "Block-2", "value": [32, -4, 11]}
}
~~~

- `assembly_tree` 的 path 唯一标识实例。local 与 world 是 3×4 矩阵，最后一列为毫米坐标。编辑用的 name 取自顶层 components。
- `translation_groups` 给出可能联动的组件。存在 `translation_axes` 时，以各轴列表为准，空列表表示该方向受限。
- `assembly_solver` 包含 dof、rank、rows、redundant_rows、residual_mm 和 cycle_residual_mm。子装配独立求解结果位于 `subassembly_solvers`。
- 用 `native_verify` 和请求体 `{"id":"nest7","revision":"N0002"}` 核对版本文件哈希。再打开导出的主文件与引用文件，按 path 比对世界坐标、配合和残差。哈希核验只能证明文件未变。

## 实测边界

测试集含 SOLIDWORKS 2026 生成的 9 个装配文件。独立引擎完成 8 个样件的平移，另 1 个完全固定的样件拒绝移动。修改件在 SOLIDWORKS 34.0.0 上复开，并在强制重建前后核对位姿、包围盒、引用、固定状态和顶层配合数。闭环另做了三刚体数值测试，覆盖自由回路、锚定回路与 1 mm 闭合误差拒绝。数值测试未覆盖真实柔性机构，也不能证明所有原生文件均可无损编辑。
