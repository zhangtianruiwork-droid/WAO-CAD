# WAO CAD 7.0 · 空间闭环机构

## 快速上手

1. 点击「平面机构」旁的「空间机构」或直接打开 `/spatial.html`。默认示例为偏轴摇杆带动斜导轨滑块，三维坐标由闭环几何约束求得。左键拖动旋转，右键平移，滚轮缩放。右下角可切换顶视、前视、右视和等轴测。WebGL 2 不可用时使用二维画布显示同一三维计算的投影。
2. 修改质量、曲柄起止角、转轴、基准点、分支、外力或导轨方向，点击「重新求解」。设计 JSON 中可以增减支链或建立分叉。时间轴按等角度采样，播放使用实际计算时间。点击节点切换观测点。右侧曲线可显示驱动力矩、轴功率、节点坐标、速率或加速度模长。点击曲线跳到相应角度。
3. 选择「绑定零件」引用本地已保存的零件版本，也可「保存机构」自动生成简化件。实体检查基于当前姿态和 `checks` 个单独的等角度采样，使用 OCCT 计算实体交叠体积。机械简图中的球铰、支承和轨道用来解释运动。自动生成的几何仅包含两端留空的圆柱杆和滑块。夹具、轴承、实体球铰和导轨需要单独建模。
4. 在「装配」页打开相同编号可以检查实际实体。保存机构会固定零件版本、当前帧、运动学与质量参数、检查结果和完整轨迹。历史版本可以载入成草稿再提交。输出的 STEP 保存一个静态姿态。工程 ZIP 包含零件 STEP、设计参数、BOM、位姿矩阵、干涉报告以及 `trace.csv`。每一帧的系统力矩、功率和能量会重复写入该帧各节点行，请按帧取一次。

## AI 和本机调用

CLI 的 `--call`、MCP、HTTP 工作台共用装配命令及参数。只读客户端只能执行相应的只读操作。示例命令如下。

```powershell
$schema = .\WAO-CAD-7.0-x64.exe --call asm_describe | ConvertFrom-Json
$p = $schema.spatial.examples.compound
$p.drive.alpha = 0.3
$p.payload = 0.5
@{params=$p} | ConvertTo-Json -Depth 24 -Compress | .\WAO-CAD-7.0-x64.exe --call asm_linkage
```

- `asm_describe.spatial.examples` 提供 `rssr`、`rssp` 和 `compound`。`params.spatial` 必须为 `true`。`stages` 按求解次序排列，允许 1 至 6 个支链。`from=0` 连接曲柄端 B，`from=1` 连接第一个输出 P1，以此类推，只能引用已经求解的节点。
- `drive.origin`、`stage.center` 采用世界坐标，单位 mm。`drive.reference` 在垂直于转轴的平面上的投影定义零角。角度按转轴右手定则，`rpm` 是正的初始转速大小，扫角方向由起止角决定。`alpha` 单位 rad/s²，表示转速大小的变化率。输入转速减至零的工况会被拒绝。
- `rocker` 的运动端是以 `center` 为圆心、`axis` 为法向、`radius` 为半径的圆与定长连杆球面的交点。`slider` 的运动端位于通过 `center`、方向为 `axis` 的直线上。`branch` 取 +1 或 −1，整个区间保持同一交点分支。既支持串联，也支持多个输出使用同一上游节点。
- `asm_linkage` 返回 `frames`、`members`、`labels` 和 `summary`。`xyz`、`v`、`acc` 每行顺序与 `labels` 一致，单位 mm、mm/s 和 mm/s²。`output` 按支链给出摇杆相对局部基向量的角度（°，主值）或滑块沿轴的有符号位移（mm）。`critical` 和 `reversals` 的支链编号从 0 开始。
- 用 `studio_commit` 提交 `members[].features`，再设置 `params.bindings[member.key] = {part,revision,span}`。局部 +X 沿杆轴，滑块 +X 沿导轨。可选 `pivot:[x,y,z]` 指定局部首端基准点，`roll` 为绕 +X 的滚转角（°）。`span` 填返回的杆长，滑块为 0。自选零件的真实铰孔位置和尺寸需人工复核。`features` 为空时须手动绑定。
- `asm_linkage_preview` 接收已绑定的 `params`，`asm_linkage_commit` 还需要装配编号 `id`，追加版本必须提供 `base`。`pose` 是从 0 开始的静态帧索引。`asm_inspect` 取回设计与版本历史，`asm_verify` 复核 STEP 哈希、实体合法性、数量、体积和包围盒。`asm_restore` 以历史参数重算，并新增一个版本。

## 自由度和逆动力学

每个运动节点用三维笛卡尔坐标表示，机架不参与自由度计数。对圆、导轨和连接距离约束构造雅可比矩阵，列数减秩得到节点瞬时自由度 `dof`，增加锁定曲柄后的结果为 `locked`。普通姿态通常为 1 和 0。连接两球铰的细杆可绕自身轴自由转动，这种自旋不改变节点位置，另计入 `summary.passive_spins`。简化模型忽略自旋惯量。

以输入角 q（rad）为自变量对位置解析求一、二阶导数。速度为 r′ω，加速度为 r″ω² + r′α。曲柄、连杆和摇杆是质量均匀的理想细杆，滑块和附加负载是质点。细杆采用两点高斯积分，位移换算为米。给定位移规律后按下式求使其成立的输入轴力矩（N·m）和轴功率（W）。

```text
τ = ∫ (a − g) · r′ dm − F · r′末端 + sign(ω) × drag
P = τω
```

`mass`、`out_mass` 和 `payload` 的单位为 kg。`force` 为作用在最后输出点的世界系恒力（N），`gravity` 的单位为 m/s²。质量由参数给定，独立于零件材料和几何。`inertia`、`gravity` 和 `load` 三项相加得到 `torque`。力矩符号按曲柄正向。轴功率为负表示需要吸收机械能。验证用例之一为 40 mm 曲柄、100 mm 连杆、X 向直线滑块，仅施加 +X 向 200 N 外力。90° 时端点导数为 −0.04 m/rad，所需力矩为 +8 N·m，60 rpm 时轴功率为 16π W。

传动角小于 5° 时标记近奇异，交点相切或锁定后仍有自由度时标记奇异。奇异位置保留几何并将导数、力矩标为空。运动端速度过零且有非零加速度时记录换向。不可达、解不唯一或数值不稳定的帧会阻止保存。每次最多计算 361 帧，独立干涉检查最多 16 个采样位置。区间内其他死点或碰撞可能被遗漏。该求解器适用于指定单输入支链，未求通用多刚体接触、柔性、间隙、轴承反力、任意互相依赖的闭环或力驱动正动力学。

## 复验

```powershell
python -B -X utf8 tools/test_spatial.py <7.0-EXE>
python -B -X utf8 tools/demo_spatial5.py <7.0-EXE> <空目录>
node tools/test_spatial_ui.mjs
python -B -X utf8 tools/test_migrate_v4.py <4.0-EXE> <7.0-EXE> [4.0原生测试归档目录]
```

第一个脚本经本机 HTTP 运行发布版。也可用 `runtime\python.exe -B -X utf8 tools/test_spatial.py` 直接测试引擎。UI 脚本使用模拟 DOM、Canvas 投影、真实 THREE 数学和本地引擎，未覆盖显卡驱动或浏览器布局。迁移脚本需先关闭其他 WAO CAD 进程，使用隔离临时目录，核对全部文件摘要、损坏拒收、目标冲突和临时上传排除。可选目录应仅包含受信任的 4.0 原生测试 ZIP，省略时以占位字节测试归档完整性。迁移不打开 SOLIDWORKS。
