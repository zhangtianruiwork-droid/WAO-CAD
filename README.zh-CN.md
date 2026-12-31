<p align="center"><a href="https://zhangtianruiwork-droid.github.io/WAO-CAD/?lang=zh"><img src="docs/assets/hero.svg" width="100%" alt="WAO CAD — Parametric CAD for AI agents"></a></p>

<p align="center">
  <a href="https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/latest"><strong>下载 Windows 版</strong></a>　·　
  <a href="https://zhangtianruiwork-droid.github.io/WAO-CAD/?lang=zh"><strong>在线查看三维剖面</strong></a>　·　
  <a href="README.md"><strong>English</strong></a>　·　
  <a href="CONTRIBUTING.md">参与贡献</a>
</p>

<p align="center">
  <a href="https://github.com/zhangtianruiwork-droid/WAO-CAD/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/zhangtianruiwork-droid/WAO-CAD/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="License MIT" src="https://img.shields.io/badge/license-MIT-17445e"></a>
  <img alt="Windows x64" src="https://img.shields.io/badge/Windows-x64-17445e">
  <a href="docs/agents.md"><img alt="Model Context Protocol" src="https://img.shields.io/badge/MCP-stdio-c64a13"></a>
</p>

**WAO CAD 是一款面向工程师和 AI 智能体的本地参数化 CAD。** 你可以让 AI 修改一个孔阵列，在特征树里复核修改，再读回导出的 STEP 验证体积。每次保存都会产生一个可以追溯的版本。

当前为 **7.0 工程预览版**，运行于 Windows x64，桌面界面使用简体中文。建模不需要 AI 账号或 SOLIDWORKS。模型和项目保存在本机，是否使用外部 AI 由你决定。

## 给 AI 一道可以验算的改图题

> 把带轮腹板上的六个减重孔改成八个，保持孔径 17 mm、分布圆直径 84 mm、键槽和轮毂盲孔不变。先预览，告诉我少了多少材料，等我确认后再保存。

![同一带轮从六孔改为八孔，保持分布圆、键槽和三个盲孔不变](docs/assets/pulley.svg)

[带轮设计](examples/pulley.json) 只有四个特征。修改第二个特征的阵列数量，另外三个特征的几何参数保持不变。腹板厚 14 mm，多两个孔，理论上减少的体积为 **2 × π × 8.5² × 14 ≈ 6,355.442 mm³**。

[示例脚本](examples/pulley_roundtrip.py) 会在全新目录里生成两版实体、回读 STEP、核对体积差和历史记录。安装好 WAO CAD 后，在源码目录运行以下命令。只有这个开发示例需要另备 Python 3.11 或更高版本。

```powershell
python examples/pulley_roundtrip.py C:\Apps\WAO-CAD-7.0-x64.exe --out .\pulley-output
```

| 版本 | 腹板孔数 | 实体体积 | STEP 回读 |
|---|---:|---:|---|
| P0001 | 6 | 184,162.910872 mm³ | 通过 |
| P0002 | 8 | 177,807.468934 mm³ | 通过 |

## 开始使用

1. 下载 [Windows x64 安装包](https://github.com/zhangtianruiwork-droid/WAO-CAD/releases/latest)，解压到有写入权限的空目录。
2. 运行 `WAO-CAD-Setup-x64.exe`。确认后，安装器从官方站点下载 Python 和两份 OCP 运行库，校验 SHA-256 后在本机生成便携程序。
3. 双击 `WAO-CAD-7.0-x64.exe`。在 **零件工作台 → 新建** 中导入示例零件和装配，修改一个尺寸并点预览。

安装完成后可以断网建模。当前预览版尚未进行代码签名。[工作台操作手册](GUIDE.zh-CN.md) · [离线安装和源码构建](BUILD.md) · [验收范围](ACCEPTANCE.md)

## 接入你自己的 AI

在支持本地 stdio 的 MCP 客户端中添加以下配置。请替换程序的实际绝对路径。

```json
{
  "mcpServers": {
    "wao": {
      "command": "C:\\Apps\\WAO-CAD-7.0-x64.exe",
      "args": ["--mcp-readonly"]
    }
  }
}
```

先用只读模式的 36 个工具查询版本、读取特征和预览。需要让 AI 保存时，将启动参数改为 `--mcp`，即可使用完整的 53 个工具。写入操作可以直接执行，请只向可信的客户端开放。企业图纸需要留在本机时，请同时检查模型服务、客户端和日志的数据去向。

[查看 AI 工具调用顺序、冲突处理和安全边界 →](docs/agents.md)

## 能做什么

| 工作 | 当前能力 | 适用范围 |
|---|---|---|
| 零件 | 约束草图、拉伸、旋转、阵列、圆角和 STEP 核验 | 从 STEP 导入的实体无法恢复源软件特征历史 |
| 原生文件 | 部分 SLDPRT、SLDASM、SLDDRW 的直接读取、修改、缓存核验和版本保存 | 跨拓扑修改需要同源变体或已保存的目标拓扑 |
| 装配 | 嵌套实例、刚性组、部分基准面配合、运动及 BOM | 原生写回受配合类型和移动方向限制 |
| 工程图 | 指定正视、俯视布局联动刷新，已有公差修改，派生 SVG、DXF | 当前原生刷新以特定矩形板件为主 |
| 工程分析 | 曲面检查、形位公差筛查、多物理场示例、三轴刀路审阅 | 仍需独立工程复核，未经实机试切或生产认证 |

请使用设计副本测试。WAO CAD 与 Dassault Systèmes 无关联，尚不能保证任意 SOLIDWORKS 文件无损往返。[原生文档](NATIVE.md) · [嵌套装配](ASSEMBLY7.md) · [关联工程图](DRAWING7.md)

## 技术与开源致谢

- [Rust 主程序](src) 提供桌面、命令行、本地 HTTP 和 MCP 接口，[原生文档进程](independent/src) 处理受支持的记录。
- `.rt` 模块采用 [Rattle](https://github.com/anthropics/rattle) 的 Rust 方言。Windows 构建使用 `rustc` 兼容编译，目前未进行形式化证明。
- [几何进程](engine) 通过 Python 和 CadQuery OCP 调用 Open CASCADE，三维视口使用 Three.js。

感谢 Open CASCADE、CadQuery OCP、cadmpeg、Rust、Rattle、Python、Three.js、Lucide、WebView2 绑定、MCP 等项目的维护者，也感谢 Sculta Rattle 带来的启发。所有直接和间接依赖、构建和验证工具详见 [开源致谢](THIRD_PARTY.md) 和 [完整依赖清单](licenses/DEPENDENCIES.md)。

## 一起把 WAO CAD 做得更好

机械设计师可以提供一个可复现的约束冲突，开发者可以补一个 STEP 回读测试，AI 工作流作者可以分享一次失败的工具调用。欢迎用中文或英文提交问题和 Pull Request。请用合成模型替换客户图纸，移除密钥和制造机密。

[贡献指南](CONTRIBUTING.md) · [报告建模问题](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=01-bug.yml) · [改进 AI 工作流](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=02-agents.yml) · [建议新功能](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=03-proposal.yml) · [安全政策](SECURITY.md)

WAO CAD 原创代码采用 **[MIT 许可证](LICENSE)**。第三方代码、资产和工具保留各自许可证。
