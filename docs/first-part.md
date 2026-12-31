# Your first part

[简体中文](#安装板建模) · [PowerShell script](../examples/mounting_plate.ps1) · [Project](../README.md)

Build an **80 × 50 × 8 mm** plate with four **Ø6 mm** through holes. Then thicken it to **12 mm** and check that all four holes still go through. You’ll have two STEP files to exchange and an editable project with both revisions.

## Run the example

1. On Windows x64, [set up WAO CAD 7.0.1](../BUILD.md#windows-setup-kit). The example runs locally without a separate Python installation, AI account or CAD application.
2. **The 7.0.1 release ZIP predates this script.** Open [mounting_plate.ps1 on main](https://github.com/zhangtianruiwork-droid/WAO-CAD/blob/main/examples/mounting_plate.ps1) and choose **Download raw file**. If you already have the current main branch, copy `examples\mounting_plate.ps1` from it instead.
3. Save the script beside the assembled `WAO-CAD-7.0-x64.exe`. Review the script, open PowerShell 7 in that folder and run the command below.

```powershell
.\mounting_plate.ps1 -Exe .\WAO-CAD-7.0-x64.exe -OutDir .\plate-run
```

Keep `plate-run\workspace` for the feature definitions and revision history. The script gives each WAO CAD process that private `WAO_HOME` and leaves your shell’s setting untouched. First use may take a moment while the runtime unpacks. To repeat, choose a fresh folder such as `-OutDir .\plate-run-2`. The script refuses to reuse any existing directory, including a partial run.

## Check the two exports

| STEP file in `plate-run` | Thickness | Faces | Volume (mm³) |
| --- | ---: | ---: | ---: |
| `plate-P0001.step` | 8 mm | 10 | 31,095.221316 |
| `plate-P0002.step` | 12 mm | 10 | 46,642.831974 |

Each solid has six outer faces and four cylindrical walls. The script checks validity and face count on the preview and the saved STEP readback. It compares each volume with **(80 × 50 − 4 × π × 3²) × thickness** to within **0.00001 mm³**. This tolerance applies to the example’s numerical check only. The extra 4 mm adds **15,547.610658 mm³** of material.

The box is centered on X and Y, with its base at Z = 0. Each row starts at X = −30 mm and repeats once at a 60 mm pitch. The rows lie at Y = −15 and +15 mm. In `New-PlateFeatures` each cutter starts at Z = −1 mm and ends 1 mm above the top face. The script recalculates both cutter heights when the plate changes. Each revision stores the resulting dimensions. If you edit the box alone later, update the cutters too.

## Inspect the saved design

Run this in the same folder. For a different output directory, change the path on the third line.

```powershell
$previousHome = $env:WAO_HOME
try {
    $env:WAO_HOME = (Resolve-Path -LiteralPath .\plate-run\workspace -ErrorAction Stop).Path
    $plate = '{"id":"plate"}' | .\WAO-CAD-7.0-x64.exe --call studio_inspect | ConvertFrom-Json
    $plate.history | Select-Object revision, base, actor | Format-Table -AutoSize
    $plate.features | Select-Object op, shape, h, diameter, x, y | Format-Table -AutoSize
} finally {
    $env:WAO_HOME = $previousHome
}
```

Expect `P0002` first with `base = P0001`. The current feature heights are `12, 14, 14` mm. The script passes the previous revision as `base` when it commits the full updated feature list. To try this workflow with an AI client, see [Connect an agent](agents.md).

---

## 安装板建模

[English](#your-first-part) · [脚本源码](../examples/mounting_plate.ps1) · [项目首页](../README.zh-CN.md)

先做一块 **80 × 50 × 8 mm** 的安装板，开四个 **Ø6 mm** 通孔，再把板厚改到 **12 mm**。完成后可以对比两份 STEP，并在工作区里查看和继续编辑两版设计。

### 运行示例

1. 在 Windows x64 上[完成 7.0.1 安装](../BUILD.md#windows-setup-kit)。整个示例在本地运行，无需另装 Python、其他 CAD 软件或登录 AI 账号。
2. **已发布的 7.0.1 压缩包没有这个新增脚本。** 打开 [main 分支的 mounting_plate.ps1](https://github.com/zhangtianruiwork-droid/WAO-CAD/blob/main/examples/mounting_plate.ps1)，选择 **Download raw file** 下载原文件。已有最新 main 分支源码时，也可以直接复制其中的 `examples\mounting_plate.ps1`。
3. 将脚本放到生成的 `WAO-CAD-7.0-x64.exe` 同一目录。检查脚本内容后，在该目录打开 PowerShell 7，执行下面的命令。

```powershell
.\mounting_plate.ps1 -Exe .\WAO-CAD-7.0-x64.exe -OutDir .\plate-run
```

请保留 `plate-run\workspace`，其中有可编辑的特征和版本历史。脚本只为启动的 WAO CAD 进程指定独立的 `WAO_HOME`，当前终端的设置保持不变。首次运行需要等待解包。脚本会拒绝使用任何已存在的输出目录。重新运行或中途出错后，请换一个新目录，例如 `-OutDir .\plate-run-2`。

### 核对两版 STEP

| `plate-run` 中的文件 | 板厚 | 面数 | 体积（mm³） |
| --- | ---: | ---: | ---: |
| `plate-P0001.step` | 8 mm | 10 | 31,095.221316 |
| `plate-P0002.step` | 12 mm | 10 | 46,642.831974 |

板的六个外表面加上四个圆柱孔壁，共十个面。脚本会检查预览与保存后回读的 STEP 是否有效，核对面数，并用 **(80 × 50 − 4 × π × 3²) × 板厚** 计算理论体积。增厚后材料体积增加 **15,547.610658 mm³**。示例允许的体积计算误差为 **0.00001 mm³**，这个数值只用于数值复核，不能作为加工公差。

板的底面在 Z = 0，长宽分别关于 X、Y 原点对称。两排孔位于 Y = −15 和 +15 mm。每排从 X = −30 mm 开始，沿 X 正方向以 60 mm 间距阵列出第二个孔。`New-PlateFeatures` 将切削圆柱从板底下方 1 mm 延伸到板顶上方 1 mm。板厚变化时，脚本会重算两个切削特征的高度。各版本保存的是计算后的尺寸，日后单独修改板厚时也要同步调整切削高度。

### 查看设计历史

在同一目录执行下列命令。如果修改过输出目录，请同步修改第三行的路径。

```powershell
$previousHome = $env:WAO_HOME
try {
    $env:WAO_HOME = (Resolve-Path -LiteralPath .\plate-run\workspace -ErrorAction Stop).Path
    $plate = '{"id":"plate"}' | .\WAO-CAD-7.0-x64.exe --call studio_inspect | ConvertFrom-Json
    $plate.history | Select-Object revision, base, actor | Format-Table -AutoSize
    $plate.features | Select-Object op, shape, h, diameter, x, y | Format-Table -AutoSize
} finally {
    $env:WAO_HOME = $previousHome
}
```

最新版本 `P0002` 排在首位，它的 `base` 为 `P0001`。当前三个特征的高度依次为 `12、14、14` mm。脚本保存第二版时会提交完整的特征列表，并通过 `base` 指定上一版。想让 AI 接手同类操作，可继续阅读 [MCP 接入指南](agents.zh-CN.md)。
