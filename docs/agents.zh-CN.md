# 用 MCP 把 AI 助手接入 WAO CAD

[English](agents.md) · **简体中文** · [项目首页](../README.zh-CN.md) · [工具定义](../src/policy.rt) · [MCP 通信实现](../src/catalog.rs)

先让 AI 预览一个带六个安装孔的轮毂，核对四个特征。确认后再保存，把安装孔改为八个，最后重读 STEP。这个例子实测减少了 **1,162.947229 mm³** 材料。只想看第一次预览时，全程使用只读模式即可。

## 1. 连接本机程序

先[安装或构建](../BUILD.md)程序，找到组装完成的 `WAO-CAD-7.0-x64.exe`。MCP 客户端需要支持启动本地进程并通过 **stdio** 通信。客户端会自行启动程序。WAO CAD 处理这些操作无需另开 HTTP 服务、填写 API 密钥或指定大模型。

下面的示例适用于采用 `mcpServers` 配置格式的客户端。请按客户端要求调整配置字段，并修改两个绝对路径。

```json
{
  "mcpServers": {
    "wao": {
      "command": "C:\\Apps\\WAO-CAD-7.0-x64.exe",
      "args": ["--mcp-readonly"],
      "env": { "WAO_HOME": "C:\\CAD\\wao-sandbox" }
    }
  }
}
```

- 首次试验时，将 `WAO_HOME` 指向一个新的可写目录。要和桌面工作台共用项目，请让两个进程使用相同的数据根目录。省略 `env` 时会使用进程已有的环境变量。未设置 `WAO_HOME` 时默认为 `%LOCALAPPDATA%\WAO CAD 7`。
- 完成 `initialize` 和 `notifications/initialized` 后，检查 `tools/list`。WAO CAD 7.0.2 的只读模式应列出 **36 个工具**，其中有 `cad_studio_preview`，没有 `cad_studio_commit`。首次启动需要解压运行库，请预留时间。
- 只读模式禁止该 MCP 进程提交设计、恢复版本、录入实测值或新增工程计算归档。程序仍会解压运行库、初始化法兰示例，还可能写入临时文件和审计记录。其他桌面、命令行或 HTTP 进程仍可写入。

**数据边界。** 云端模型或 MCP 客户端可能收到提示词、特征定义、文件路径和工具结果。处理保密项目时，请使用企业批准的本地模型，并核对客户端日志、遥测和权限。可选的 HTTP 服务支持写入，请仅对本机开放。

## 2. 只读预览轮毂

可以把下面的要求发给 AI 助手。

> 在新工作区预览一个阶梯轮毂，项目 ID 为 `demo-hub`。外径 100 mm，总高 24 mm，法兰厚 8 mm，轴孔直径 26 mm，安装孔 6 个。列出特征名称、体积和 STEP 核验结果。先不要保存。

用 `{}` 调用 `cad_studio_list`，确认项目 ID 未被使用，再用 `{}` 调用 `cad_studio_describe` 获取特征规则。下面是 MCP `tools/call` 请求的 **params** 对象。如果客户端已经选好了工具，只需填写 `arguments` 中的参数。

```json
{
  "name": "cad_studio_recipe",
  "arguments": { "kind": "hub", "w": 100, "h": 24, "t": 8, "bore": 26, "count": 6 }
}
```

用返回的名称和完整、有序的特征数组构造 `cad_studio_preview` 的参数。坐标和长度均以毫米为单位。安装孔直径由模板计算。

```python
# recipe is the structuredContent object from cad_studio_recipe.
part = {"id": "demo-hub", "name": recipe["name"], "features": recipe["features"]}
```

核对 `saved == false`、`report.valid == true` 和 `report.step.valid == true`。应得到 **96,476.636551 mm³**、12 个面、4 个特征。预览不会创建零件版本。

## 3. 审核后保存和修改

将启动参数切换为 `--mcp` 并重新连接。这时会开放 **53 个工具**，客户端可以直接写入，桌面端不会逐次弹窗确认。请在客户端或工作流程中设置写入审批。如果重连后丢失了预览内容，先重新预览并核对，再提交。

| 操作 | 参数和核对方法 |
|---|---|
| 新建零件 | 将审核过的 `part` 传给 `cad_studio_commit`。新建时省略 `base`。确认 `saved == true` 并记录返回的 `id` 和 `revision`。新项目首版为 `P0001`。 |
| 核验已保存实体 | 用 `{"id":"demo-hub","revision":"P0001"}` 调用 `cad_studio_verify`，版本号以实际返回值为准。检查 `step.valid`，将 `step.volume_mm3` 与预览体积比较。 |
| 找到导出文件 | 用同一组项目和版本参数调用 `cad_studio_exports`。`files["part.step"]` 和 `files["project.zip"]` 返回本机路径。 |
| 修改前读取 | 用 `{"id":"demo-hub"}` 调用 `cad_studio_inspect`，获取最新的 `revision`、`features` 和 `history`，确认当前设计仍是已审核的轮毂。 |

**在这个样件中**，第四个特征是圆周阵列切除。保留其余特征和顺序，仅修改孔数。

```python
from copy import deepcopy

# current is the latest structuredContent from cad_studio_inspect.
features = deepcopy(current["features"])
holes = features[3]
if holes["op"] != "cut" or holes["pattern"]["type"] != "polar" or holes["pattern"]["count"] != 6:
    raise ValueError("Review the current feature tree")
holes["pattern"]["count"] = 8
update = {
    "id": current["id"], "base": current["revision"],
    "name": current["name"], "features": features
}
```

用 `cad_studio_preview` 预览 `update`。审核后将同一对象提交给 `cad_studio_commit`，按返回的版本号核验。实测 `P0002` 体积为 **95,313.689322 mm³**，共有 14 个面，第一版仍可读取。STEP 核验用于检查保存前后的实体一致性，实际工况与可制造性仍需工程复核。

## 4. 错误与版本冲突

- 先检查 JSON-RPC 的 `error`。只读模式下直接要求写入会返回 `-32602` 和 `Read-only mode`。工具名或参数类型有误也可能返回 `-32602`。
- 收到工具结果后检查 `result.isError` 和 `result.structuredContent.ok`。失败时读取 `code` 和 `message`。只传工具 `inputSchema` 允许的字段。例如，预览时要省略模板返回的 `note`。
- 遇到 `REVISION_CONFLICT` 时暂停写入。重新读取最新设计，比较特征树，在最新设计上重新应用预期改动，再预览和审核。仅替换 `base` 就重试可能覆盖他人的改动。提交超时后，先查看历史，确认是否已经保存。
- ID 要匹配 `^[a-z][a-z0-9_-]{0,23}$`，避开 Windows 保留设备名。零件版本以 `P` 开头，装配、原生文档和法兰示例各有独立的版本历史。

## 5. 试用原生文件

先在工作台打开**文件副本**和所有必要引用件。用 `{}` 调用 `cad_native_list`，选取返回的项目 ID，传给 `cad_native_inspect`。检查 `engine`、`revision`、诊断、依赖关系和可编辑尺寸。前面的零件预览工具用于 WAO 设计，原生文件有单独的编辑流程。

写入模式下，`cad_native_commit` 需要 `id`、刚读取的 `base` 和**一个** `edit` 对象。操作必须在[原生文件支持范围](../NATIVE.md)内。遇到引用缺失、几何不受支持或版本过期时停止提交。用返回的 `id` 和 `revision` 调用 `cad_native_verify`。`hashes: true` 表示文件完整性核对通过。还需要重开副本，分别核对尺寸、几何和引用。[查看原生文档 MCP 测试](../tools/test_mcp7.py)

## 可选的 SDK 连接测试

这个只读测试使用 [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) 和临时工作区，无需连接 AI 服务。将下方 Python 代码保存为 `preview.py`。在该文件所在目录使用 Python 3.11 执行以下命令，按实际情况更换 EXE 路径。安装依赖需要可用的软件包源。预期输出为 `36 tools | 96476.636551 mm³ | STEP valid`。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install "mcp==1.26.0"
.\.venv\Scripts\python.exe -X utf8 preview.py "C:\Apps\WAO-CAD-7.0-x64.exe"
```

```python
import asyncio, sys, tempfile
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def preview(exe, home):
    server = StdioServerParameters(
        command=str(exe), args=["--mcp-readonly"], env={"WAO_HOME": home}
    )
    async with stdio_client(server) as (rx, tx), ClientSession(rx, tx) as session:
        await session.initialize()
        tools = {t.name for t in (await session.list_tools()).tools}
        if len(tools) != 36 or "cad_studio_commit" in tools:
            raise RuntimeError("Check the version and access mode")

        async def call(name, args):
            reply = await session.call_tool(name, args)
            data = reply.structuredContent or {}
            if reply.isError or not data.get("ok"):
                raise RuntimeError(data.get("message", name))
            return data

        recipe = await call("cad_studio_recipe", {
            "kind": "hub", "w": 100, "h": 24, "t": 8, "bore": 26, "count": 6
        })
        part = {"id": "demo-hub", "name": recipe["name"], "features": recipe["features"]}
        result = await call("cad_studio_preview", part)
        report = result["report"]
        if result["saved"] or not (report["valid"] and report["step"]["valid"]):
            raise RuntimeError("Unexpected preview result")
        print(f'{len(tools)} tools | {report["volume_mm3"]:.6f} mm³ | STEP valid')

with tempfile.TemporaryDirectory(prefix="wao-demo-") as home:
    asyncio.run(preview(Path(sys.argv[1]).resolve(strict=True), home))
```

[发行版测试](../tools/test_release.py)覆盖只读和可写两种模式。想用命令行试验两次修改并保留 STEP 文件，可运行[带轮示例](../examples/pulley_roundtrip.py)。命令行操作名省略 MCP 的 `cad_` 前缀。
