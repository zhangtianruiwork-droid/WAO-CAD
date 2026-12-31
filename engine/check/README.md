# WAO 本地设计规则

## 已验证的范围

`src/main.rt` 使用 [Rattle 的 Rust 方言](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/dialect/README.md)。本目录的 Windows x64 程序由 `rustc 1.95.0` 编译。构建脚本检查并去掉首行方言声明，保留下方的所有计算逻辑。**本次没有运行原生 Rattle 工具链，没有完成形式证明。**

`check.evaluate(spec)` 接受以毫米为单位的模型参数。翻译层将长度转为整数微米，启动独立命令行程序，再与 Python 参考实现逐项比对。版本报告中的 `checks.engine` 表明本次运行的路径。

| 标识 | 运行方式 |
|---|---|
| `rustc-compat` | 默认 Windows `wao-check.exe` 或 Linux `wao-check` |
| `rattle-native` | 仅在 Linux 存在 `wao-check-native` 时优先选用。当前随包未提供该二进制 |
| `python` | 本模块的可执行文件不存在时，采用 Python 计算。其他 CAD 模块依然有自己的依赖 |

可执行文件已选择但运行失败、超时或结果对不上时，本模块将报告错误。相邻孔净距比较允许 10⁻⁸ µm 的浮点计算差异，其余值、建议和诊断列表都要一致。

## 规则定义

命令行按固定顺序接收十六个整数。孔数 `count` 和转速 `rpm` 保持整数，其余单位均为 µm。完整输入边界由 `domain.py` 校验，长度最多三位小数（mm）。直接调用 `evaluate` 时如有更细数值会按半进位转换至 µm。`rise`、`offset`、`rpm`、`runout` 仅保持共同参数顺序，相应几何、运动和端跳另有模块处理。

```text
outer thickness pcd count hole bore boss rise fillet bush journal offset rpm tol position runout
110000 14000 86000 8 9000 40000 54000 12000 2000 28000 27900 0 60 20 100 50
```

下表尺寸均用 mm 说明。所有阈值属于本演示的建模规则，实际应用应由设计者按图纸、公差、材料与工况另行确认。

| 拒绝码 | 检查值 | 通过条件 |
|---|---|---:|
| OUTER_WEB | (外径 − 分度圆直径 − 孔径) / 2 − 圆角半径 | ≥ 3 |
| INNER_WEB | (分度圆直径 − 孔径 − 凸台直径) / 2 | ≥ 3 |
| HOLE_SPACING | 分度圆直径 × sin(π / 孔数) − 孔径 | ≥ 3 |
| COLLAR_SEAT | (凸台直径 − 中心孔径 − 8) / 2 | ≥ 1 |
| FILLET_LIMIT | 板厚 − 两倍外缘圆角半径 | ≥ 1 |
| SLEEVE_WALL | (中心孔径 − 轴套内径) / 2 | ≥ 2 |

名义直径间隙为轴套内径减轴径，极限间隙为名义值 ± 2 倍对称尺寸公差。名义负间隙报 `INTERFERENCE`，名义非负而极限间隙最小值为负报 `FIT_RISK`，最小值刚好为零报 `LINE_FIT`。套壁扣除公差后不足 2 mm 报 `THIN_SLEEVE`。内外边任一扣除孔位置度直径的一半后不足 3 mm 报 `POSITION_RISK`。警示与直接拒绝分开。实体是否相交仍需检查几何报告。

`limits` 提供每次仅修改一个参数时的边界建议，单位仍为整数微米。外缘和内侧各预留半个位置度直径，孔间净距按名义弦长计算，未分析两孔实际偏移叠加。`min_pcd_um > max_pcd_um` 说明仅改分度圆无法同时满足规则。`max_journal_um` 允许最小间隙恰好为零，要求严格正间隙时还要继续减小轴径。建议值需要和客户端参数范围取交集，修改后应再次预检。

## 复现

从项目根目录执行以下命令。重建 Windows 二进制需要 rustc 和 MSVC x64 链接环境；已带二进制时直接执行两项测试即可。

```powershell
python -B check/build_compat.py
python -B check/test_rules.py
python -B check/test_agent.py
```

`test_rules.py` 覆盖默认设计、15 组边界、6 组非法输入及 140 组固定种子随机设计。`test_agent.py` 在独立临时项目中调用 11 个本地 stdio MCP 工具，验证中英文指令预检、变更、拒绝、旧版本冲突、测量、审核、导出和恢复。它需要本项目完整的运行依赖。该测试使用程序化客户端与模拟量测输入，没有使用外部模型服务或真实测量仪器。

## 原生 Rattle 研究路径

使用 x86-64 Linux，按 [Anthropic 的源码构建说明](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md#building-from-source) 准备相同快照的工具链和 Bazel 工作区。下方最后一个路径指向上游仓库内含 `bazel/rules.bzl` 的内层 `rattle` 目录。

```sh
python3 -B check/build_native.py /path/to/rattle/rattle
python3 -B check/build_native.py /path/to/rattle/rattle --contract
```

首条命令会尝试在上游工作区的临时 Bazel 包内构建本模块，并在通过本机对照测试后将产物安装为 `check/wao-check-native`。第二条命令单独构建 `proof/` 的 `rim_ok` 契约目标。候选命题是外缘余量扣除位置偏差后至少有 3 mm，等价于外径不小于分度圆直径、孔径、两倍圆角半径、6 mm 和位置度直径之和。回归脚本也会核对该计算函数体与工作版本相同。

两条命令均为待验证的原生构建路径，可能需要调整语法或补写证明。请检查 Bazel 输出、证明和公理。独立谓词即使通过，也不能证明其余命令行操作、OCCT 实体、整机配合或制造质量。参阅 [Rattle 语言指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md) 与 [信任范围](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md)。
