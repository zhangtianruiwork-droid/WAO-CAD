# WAO 7.0 · 车间审阅用三轴后处理

**program.nc 包含可执行指令。** 软件只在本机生成文件，不与机床通信。已在原版 Grbl 解析器的离线宿主验证示例程序，未在 LinuxCNC 解释器、Grbl 控制板或实际机床验证，不能凭本程序的检查判定可以加工。请让熟悉本机床的工程人员独立审查加工策略、实际夹具、刀具、转速、进给、刀具长度和控制器状态。实际切削前还需要独立仿真和按现场规程空运行。原 CAM 的 simulation.nc 继续只含注释。

## 操作与字段

先对已保存的零件版本运行 **工程图与分析 → CAM 刀路**。在 CAM 后处理页面选择同一零件、版本和 CAM 记录，填写实际参数。两个模板为 LinuxCNC 和 Grbl 1.1（仅铣削模式）。均限定三轴、固定刀轴 +Z 和单把平底刀。不会写入控制器参数或修改机床偏移。

`cad_eng_post` 或 `POST /api/eng_post` 请求示例如下。示例值仅用于接口测试，除 machine 可省略外其余选项均为必填项。请将 cam 替换成实际 eng_cam 任务号。

```json
{
  "id": "demo01-mount",
  "revision": "P0001",
  "options": {
    "cam": "J0123456789abcdef",
    "controller": "linuxcnc",
    "rpm": 6000,
    "tool": {"number": 1, "diameter": 6, "stickout": 50, "holder": 25},
    "limits": [-300, -250, -120, 300, 250, 120],
    "offset": [35, -15, -60],
    "maxfeed": 1900,
    "maxrpm": 12000,
    "clamp": 1,
    "machine": {"speed": [3000,3000,2000], "acceleration": [260,230,140], "flute": 40, "shank": 8},
    "boxes": [[150, 140, 0, 160, 150, 50]]
  }
}
```

| 字段 | 含义 |
|---|---|
| controller | linuxcnc 或 grbl |
| tool | number 为核对刀号 1–99，diameter 为刀径，stickout 为从刀尖至刀柄下端的伸出长度，holder 为刀柄直径，长度单位 mm |
| limits | 实际可达的刀尖机床坐标 [X下限,Y下限,Z下限,X上限,Y上限,Z上限]，必须考虑已装刀具和机床构型 |
| offset | 实际 G54 原点的机床坐标，校核时刀尖机床坐标等于 G54 刀位加 offset。程序不写入该偏置 |
| clamp 和 boxes | clamp 为净距 mm，boxes 为 G54 坐标系的夹具包围盒，最多 64 个，顺序同 limits。传空数组时没有夹具保护 |
| rpm、maxrpm 和 maxfeed | 主轴转速及上限为 r/min，进给上限为 mm/min。切削或下刀超限将报错，转移与退刀超过上限时下调并警告 |

## 输出与验证

- 来源需为同一版本的 CAM，检查文件摘要、零件来源和刀径。刀位按 0.0001 mm 输出并在舍入后检查运动顺序、刀尖行程和安全平面。控制器的实际定位精度及动态跟随误差不在此建模范围内。
- 对每一整段运动进行连续线段与膨胀包围盒相交测试。刀刃和刀杆按与刀径相同的方柱近似。刀柄从伸出长度起向 +Z 无限延伸，使用刀柄外径包围方柱。检查刀具和刀柄相对于夹具的保护区，以及刀柄相对于未切毛坯的净距。保守近似可能拒绝实际可行路径。漏填夹具、错误尺寸、机床其他结构、刀柄以上几何、刀刃有效长度与切削过载无法由本测试保证。
- 按刀尖实测 G54 零点并预装刀，无自动换刀、无额外坐标变换。要求预先处于 post.json 指定的 first 起点，清除额外偏置和补偿。尤其注意程序头含 G49，现场须复核其影响。起点前与程序结束后的运动未做检查。
- 程序采用绝对坐标、公制、每分钟进给。LinuxCNC 额外使用 G61.1，Grbl 仅采用其子集。M0 暂停后恢复会启动主轴，G4 P3 等待三秒不构成转速确认。所有刀位按带 F 的 G1 写出，避免控制器自行选择快移速率。末端退至安全平面，关闭主轴与冷却并以 M2 结束。原始 minutes 只累加理想匀速段，5.0 的 replay.seconds 另计逐段加减速和主轴等待。
- `post.json` 记录参数、刀尖范围、G54 起点与终点、舍入偏差、运动数量和程序 SHA-256。`result.json` 另含来源归档摘要。出现任何变动后须重新复核。运行 `python -B -X utf8 tools\test_post.py dist\WAO-CAD-7.0-x64.exe` 可使用隔离项目生成 NC，逐行解码核对全部刀位、进给和方言，也覆盖错误参数、夹具穿越、刀柄干涉、来源变动和历史重开。此解码器只验证模板与 CAM 的一致性。


## 机床仿真与程序核验

生成 7.0 后处理记录后，在右侧选择 **机床仿真与程序核验**。页面重新核对原 CAM、模型与归档，再读取已解码的 NC 轨迹。可拖动滑杆、逐段前进或倒退、变速播放。展示刀尖的工件与机床坐标、直线运动瞬时速度、NC 行号、刀具、刀杆、刀柄、夹具、行程边界和随时间变化的毛坯。无 WebGL 环境使用俯视图。

`machine.speed` 是 XYZ 三轴各自的最大速度，单位 mm/min。`machine.acceleration` 是各轴加速度，单位 mm/s²。`flute` 为有效刃长，`shank` 为刀杆直径，单位 mm。未提供整个 machine 对象时按 maxfeed、演示加速度和全长刃估算并提示。额外的 shank 保护按未切毛坯作保守检查，有效刃长须能覆盖实际切深与要求的净距。

- 独立 Rust 方言模块复读实际 NC 文本，检查模式、起停顺序、转速、进给及每行 XYZ，核对舍入后刀位与原 CAM。它仅支持 WAO 模板中的线性指令。
- 加入 G54 偏置后逐段复核轴速度与刀尖行程。按三轴方向余弦约束合成加速度，使用从静止到静止的三角或梯形速度曲线，计入 3 秒等待，不计 M0 人工暂停。Grbl 实际前瞻和圆滑可能导致时长与路径不同。
- 在保守方形包络之外，另用圆柱分段复核刃部、刀杆、刀柄与夹具及毛坯。沿运动段对高度区间裁剪后求 XY 最短距离，检查两个终点之间的接触。
- 从 NC 实际坐标重新进行平底刀高度图切削，在独立采样网格上与目标实体上表面比较。采样检测到过切将阻止输出。未覆盖的采样间隙、倒扣、刀具跳动、未建模装夹与机床结构仍可能干涉。高度图不能独立放行加工。
- `trajectory.csv` 记录逐段程序行号、运动类型、刀尖坐标、时长、峰速和加速度。`replay.json` 含刀具、夹具、目标与毛坯高度图、轨迹和机床参数。旧版程序需重新生成 7.0 后处理记录才能回放。

## 开发者复验

以下步骤仅在开发者选择安装源码依赖并运行脚本时执行。正式软件不分发 Grbl 固件、解析器或额外库。用于测试的参考版本为 [Grbl 1.1h 固定提交](https://github.com/gnea/grbl/tree/40eb439bf2afc4c6f3003836c396e183ba72c45b)。在 Windows x64 MSVC 开发者命令提示符中从源码根目录运行以下命令。

```bat
git clone --depth 1 --branch v1.1h.20190825 https://github.com/gnea/grbl.git target\official-grbl
python -B -X utf8 tools\build_grbl_check.py
set "WAO_GRBL_PARSER=%CD%\target\grbl-check\parse.exe"
python -B -X utf8 tools\test_post.py dist\WAO-CAD-7.0-x64.exe
```

构建脚本核对参考树头文件及 C 源码摘要后，编译上游未修改的 gcode.c 和 nuts_bolts.c。硬件、串口、主轴与运动输出均以本机桩函数代替。校验程序把已去空格与注释的 ASCII 行交给官方 gc_execute_line，记录 mc_line 的参数并逐个比较坐标和进给。还会注入一条不支持的指令验证拒绝行为。该过程验证解析兼容性，未验证实际控制器的时序或电气行为。未设置环境变量时测试只运行内置复读器和独立 Python 检查。

另可执行 `node tools/test_machine_view.cjs 路径\replay.json`，比对实际页面的运动学与切削函数、倒退后重新播放及最终高度场。该测试不操作界面。

## 方言参考

程序中的路径控制、停顿和结束指令参照 LinuxCNC 官方文档。[G 指令](https://linuxcnc.org/docs/stable/html/gcode/g-code.html) · [M 指令](https://linuxcnc.org/docs/stable/html/gcode/m-code.html)

Grbl 模板按官方仓库的解析命令及模态组取交集。[Grbl 1.1 指令说明](https://github.com/gnea/grbl/wiki/Grbl-v1.1-Commands) · [解析器源码](https://github.com/gnea/grbl/blob/master/grbl/gcode.c)

## 单独复核案例

在源码目录执行 `python -B -X utf8 tools\verify_multi5.py 示例目录`，指定由 `demo_multi5.py` 生成的目录。脚本按审阅文本中的编号逐行核对摘要，读取两种模板的刀尖坐标，从进给与各轴加速度重算逐段停稳估时，并用刀具截圆与采样行的交点独立复算剩余高度和去除体积。只读取文件，不生成 NC，也不连接控制器。仿真与复核均使用同一组高度采样点，两者一致仍可能漏掉采样点之间的过切。
