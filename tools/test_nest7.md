# WAO 7.0 原生装配验收

## 文件与接口

生产路径由 independent/src/nest.rt、placement.rs、assembly_cache.rs、nest_solver.rs 和 nest_plane.rs 实现。nest.rt 使用项目已有的 Rattle Rust 方言构建步骤。下文的 COM 程序独立于应用，只在有许可的 SOLIDWORKS 验证机上生成测试数据和复核修改件。

在同一份工作副本中放置主文件和全部被引用文件。调用 wao-io.exe 时向标准输入发送如下 JSON，省略 edit 可只读。folder 需要指向工作副本。引擎会在该目录保存更新的主文件、design.json 和预览。

~~~json
{
  "folder": "C:\\cases\\nest",
  "file": "Nest.SLDASM",
  "files": ["Nest.SLDASM", "Block.SLDASM", "Unit.SLDASM", "Plate.SLDPRT"],
  "edit": {"type":"translate","name":"Block-2","value":[32,-4,11]}
}
~~~

- assembly_tree 按 path 区分多层重复实例。local 和 world 为 3×4 矩阵，最后一列是毫米坐标。components 保留顶层，便于旧客户端继续使用。
- translation_groups 给出可能一起移动的顶层刚体集合。存在 translation_axes 时，应按轴查询，空数组表示该方向受约束。若请求包含任何禁止的方向，整笔事务拒绝。
- assembly_solver 报告顶层刚体在当前方位的自由度、约束行数、秩、冗余行和位置残差。subassembly_solvers 按外部文档列出自身求解结果。嵌套刚体平移不会把内部自由度加到主装配上。
- design.json 的 writeReport 记录移动的实例路径、更新的配合端点和缓存数量。重开时从原生文件重新解析。所有依赖文件保持不变。
- 仅支持已核对的 19000 记录。写回要求单配置、可见、未压缩、非柔性、单位比例、无旋转的顶层刚体。一次移动整棵刚体子树。支持纯锁定配合链，或同向、经过组件原点的正交基准面重合和字面距离。锁定与基准面混合、其他配合、柔性跨层配合、任意轴旋转及子装配内部改配合仍需其他工具。旧缩略图、配合选择时的历史记录会保留；不据此判定当前几何。
- 闭环测试为三个刚体的解析约束图。没有用闭环数值测试代替真实 SOLIDWORKS 样件复开测试。

## 验收样件

| 主文件 | 核对重点 |
|---|---|
| Chain | 5 个组件中 3 个自由组件组成两条锁定边，任意端驱动整链 |
| Block | 首个组件固定，第二个锁定到首个，拒绝平移 |
| Unit | 重复使用同一个 Block，其中一个实例平移，另一个保持原位 |
| Tray | 3 层共 22 个实例，15 个零件；一次平移 9 个实例 |
| Nest | 3 层共 18 个实例，12 个零件；两个锁定配合联动 15 个实例 |
| Flush | 1 个基准面重合，禁止 Z 轴移动 |
| Spacing | 重合加 60 mm 距离 |
| Slide | 3 个重合加 60 mm 距离，两个滑块仅允许沿 X 滑动 |
| Coupled | 保持 180 mm 距离；主动件沿 X/Y 移动 24/5 mm，从动件只沿 X 移动 24 mm |

## 不依赖 COM 的测试

以下命令在工程目录内运行。三个样件包各自使用本包的 Plate.SLDPRT，不要跨包混用。带 --compare 时，程序会比对修改件的 SHA-256 与已有原生审计，并检查实际重建前后的组件、配合个数、固定状态、包围盒和位姿。可先去掉 --compare，生成第一组待审计的修改件。

~~~powershell
python -B -X utf8 tools/test_nest7.py --compare target/nest7/test --out target/nest7/comparison
python -B -X utf8 tools/test_nest7_planes.py --compare target/nest7/planes-edited --out target/nest7/planes-comparison
python -B -X utf8 tools/test_nest7_planes.py --fixtures target/nest7/coupled --compare target/nest7/coupled-edited --out target/nest7/coupled-comparison
~~~

要使用单独编译的独立引擎，在以上命令末尾添加 --io target/nest7/wao-io.exe。约束闭环单元测试在 independent 下运行 cargo test --offline --release --bin wao-io -- placement::solver::test。

## 仅供有 SOLIDWORKS 的样件机

下列三条创建命令要求输出目录尚不存在。创建后运行上面的 Python 测试生成待审计的工作副本。去掉 --compare 后请同时把 --out 分别改成 target/nest7/test、target/nest7/planes-edited、target/nest7/coupled-edited。然后运行最后四条 audit 命令，再回到上面的 --compare 测试。

~~~powershell
python -B -X utf8 tools/fixture_nest7.py create target/nest7/input
python -B -X utf8 tools/fixture_nest7.py planes target/nest7/planes2
python -B -X utf8 tools/fixture_nest7.py coupled target/nest7/coupled

python -B -X utf8 tools/fixture_nest7.py audit target/nest7/test/edited
python -B -X utf8 tools/fixture_nest7.py audit target/nest7/test/unit Unit.SLDASM
python -B -X utf8 tools/fixture_nest7.py audit target/nest7/planes-edited Flush.SLDASM Spacing.SLDASM Slide.SLDASM
python -B -X utf8 tools/fixture_nest7.py audit target/nest7/coupled-edited Coupled.SLDASM
~~~
