# WAO CAD 7.0.1 tool reference

**53 operations** · **36 in read-only MCP** · [Agent guide](agents.md) · [中文接入指南](agents.zh-CN.md) · [First part / 第一个零件](first-part.md)

[Parts / 零件](#parts) · [Fabrication / 制造](#fabrication) · [Assemblies / 装配](#assemblies) · [Studies / 工程分析](#studies) · [Native files / 原生文件](#native-files) · [Flange / 法兰](#flange)

## Calling a tool

Use the **Operation** column as `op`. The same JSON object works across all three interfaces. This example generates a hub feature list without saving a design.

下表的 **Operation** 是操作名 `op`。三种接口共用一个 JSON 参数对象。下面以生成轮毂特征列表为例，不提交设计。

| Interface / 接口 | Name / 名称 | Hub example / 轮毂示例 |
| --- | --- | --- |
| CLI | `--call <op>` | Pipe `{"kind":"hub"}` to `--call studio_recipe` on stdin. |
| Local HTTP | `POST /api/<op>` | `POST /api/studio_recipe` with `Content-Type: application/json` and body `{"kind":"hub"}` |
| MCP over stdio | `cad_<op>` | `tools/call` with `params` set to `{"name":"cad_studio_recipe","arguments":{"kind":"hub"}}` |

```powershell
'{"kind":"hub"}' | .\WAO-CAD-7.0-x64.exe --call studio_recipe | ConvertFrom-Json
```

- **CLI and HTTP.** Check the returned `ok` field even on exit code 0 or HTTP 200. Run `--serve --port 8799` for the write-enabled loopback service. Fetch its schema at `GET http://127.0.0.1:8799/openapi.json`. Send a JSON object of at most 1 MiB with a known content length. Use `{}` for no arguments.
- **MCP.** After initialization, use `tools/list` to discover names, `inputSchema` and `annotations.readOnlyHint`. Check for JSON-RPC errors, then `result.isError` and `result.structuredContent.ok`. Select `--mcp-readonly` for the **Read** rows or `--mcp` for all rows.
- **CLI 与 HTTP** 即使退出码为 0 或 HTTP 返回 200，也要检查 `ok`。用 `--serve --port 8799` 启动本机可写服务，访问 `/openapi.json` 获取定义。请求体需要明确长度，最大 1 MiB。无参数时传 `{}`。
- **MCP** 初始化后用 `tools/list` 查询名称、参数和只读标记。先检查 JSON-RPC 错误，再检查 `result.isError` 和 `result.structuredContent.ok`。`--mcp-readonly` 仅开放 **Read** 行，`--mcp` 开放全部操作。

## Reading the tables

| Mode / 模式 | Count / 数量 | Effect on success / 成功后的影响 |
| --- | ---: | --- |
| **Read** | 36 | Reads or computes without saving a design, study or measurement.<br>读取或计算，不提交设计、分析任务或测量记录。 |
| **Save** | 9 | Creates a revision, including when restoring an older design.<br>生成新版本，恢复历史设计时也保留原有版本。 |
| **Job** | 7 | Saves a local study archive for a specific part revision.<br>为指定零件版本保存独立的工程任务档案。 |
| **Log** | 1 | Records supplied readings in the flange audit log.<br>将提交的实测数据记入法兰审计日志。 |

**Read-only is scoped to that MCP process.** Startup can unpack the runtime, create databases and seed a sample flange. Calculations may use temporary files. The flange `verify` call appends an audit event. Other processes can still write. Set a separate `WAO_HOME` before launching for an isolated workspace.

**只读限制仅作用于该 MCP 进程。** 启动时可能解包运行库、建库并创建示例法兰，计算时可能使用临时文件。法兰的 `verify` 还会追加审计记录。其他进程仍可写入。需要隔离时，请在启动前指定独立的 `WAO_HOME`。

**Fields are top-level JSON keys.** A dash means none. Nested objects have their own rules. Start with the corresponding `*_describe` tool. Optional `revision` defaults to the latest. For a new part or assembly, omit `base`. **Updates require the current `base`**, even when shown as optional for creation. On a conflict, inspect the new revision, merge and preview again before saving. For a restore, `base` is current and `revision` is the version to recover.

**字段只列出 JSON 顶层键。** 横线表示无此类字段。嵌套对象还有各自的规则，请先查询对应的 `*_describe`。可选的 `revision` 默认为最新版本。新建零件或装配时省略 `base`，**更新时必须传入当前版本作为 `base`**。若发生冲突，请重新读取、合并修改并再次预览后再保存。恢复时 `base` 指当前版本，`revision` 指要恢复的历史版本。

## Parts

**零件** · `P…` · [Mounting plate / 安装板](first-part.md) · [NURBS / 曲面](../SURFACE.md)

Send the full ordered `features` list (1–32 entries) when previewing or saving. A partial list can discard existing features.

预览和保存都要按顺序提交完整的 `features` 列表（1–32 项）。局部列表可能丢掉已有特征。

| Operation / 操作 | Mode / 模式 | Required / 必填 | Optional / 可选 | Purpose / 用途 |
| --- | --- | --- | --- | --- |
| `studio_describe` | Read | — | — | Read feature types, units, sketch rules and examples.<br>查询特征类型、单位、草图规则和示例。 |
| `studio_recipe` | Read | `kind` | `w` `d` `h` `t` `bore` `module` `count` | Generate gear, tray or hub features. Gears use a polygonal approximation.<br>生成齿轮、托盘或轮毂特征。齿轮采用多边形近似。 |
| `studio_solve` | Read | `sketch` | — | Solve a constrained 2D sketch.<br>求解二维草图及约束。 |
| `studio_surface` | Read | `surface` | `refine` `probe` | Evaluate, probe or refine a rational spline surface.<br>计算、采样或细化有理样条曲面。 |
| `studio_list` | Read | — | — | List parts and their latest revisions.<br>列出零件和最新版本。 |
| `studio_inspect` | Read | `id` | `revision` | Read features, revision history and the saved report.<br>读取特征、历史和已保存的报告。 |
| `studio_preview` | Read | `id` `features` | `base` `name` | Build the proposed part and measure its geometry and STEP readback.<br>试建零件并测量实体和回读的 STEP。 |
| `studio_commit` | Save | `id` `features` | `base` `name` `note` | Save a complete part and its exports.<br>保存完整零件和导出文件。 |
| `studio_restore` | Save | `id` `base` `revision` | `note` | Rebuild an earlier part as a new revision.<br>用历史零件重建新版本。 |
| `studio_verify` | Read | `id` | `revision` | Reopen the saved STEP and check mass properties.<br>回读已保存的 STEP 并核对质量属性。 |
| `studio_exports` | Read | `id` | `revision` | Locate existing STEP, STL, JSON and ZIP files.<br>获取已有 STEP、STL、JSON 和 ZIP 的本地路径。 |

## Fabrication

**制造特征** · [Fabrication guide / 制造指南](../MANUFACTURE.md)

Use the feature returned by `fab_plan` first in a part’s `features` list. Save with `studio_commit`.

将 `fab_plan` 返回的制造特征放在零件 `features` 列表首位，用 `studio_commit` 保存。

| Operation / 操作 | Mode / 模式 | Required / 必填 | Optional / 可选 | Purpose / 用途 |
| --- | --- | --- | --- | --- |
| `fab_describe` | Read | — | — | Read parameter ranges and defaults for fabrication templates.<br>查询制造模板的参数范围与默认值。 |
| `fab_plan` | Read | `kind` | `params` | Plan a sheet, weldment, loft or fastener and return editable features.<br>规划钣金、焊件、放样或紧固件，返回可编辑特征。 |

## Assemblies

**装配与机构** · `A…` · [Mates / 配合](../ASSEMBLY.md) · [Planar / 平面机构](../LINKAGE.md) · [Spatial / 空间机构](../SPATIAL.md)

Pin each part revision. For a mechanism, `asm_linkage` can generate recipes first. Previewing and saving require actual components in `params.bindings`. Collision checks cover sampled poses.

请明确指定零件版本。机构可先用 `asm_linkage` 生成零件定义。预览和保存前要在 `params.bindings` 绑定实际零件。干涉检查覆盖采样姿态。

| Operation / 操作 | Mode / 模式 | Required / 必填 | Optional / 可选 | Purpose / 用途 |
| --- | --- | --- | --- | --- |
| `asm_describe` | Read | — | — | Read mate, pattern and mechanism schemas with examples.<br>查询配合、阵列和机构的参数定义及示例。 |
| `asm_list` | Read | — | — | List saved assemblies and their latest revisions.<br>列出装配和最新版本。 |
| `asm_inspect` | Read | `id` | `revision` | Read pinned components, solve results, parameters and history.<br>读取引用零件版本、求解结果、参数和历史。 |
| `asm_solve` | Read | `instances` | — | Solve reference frames, mates and patterns.<br>求解坐标系、配合和阵列。 |
| `asm_preview` | Read | `instances` | — | Solve the assembly and check solid interference.<br>求解装配并检查实体干涉。 |
| `asm_commit` | Save | `id` `instances` | `base` `name` `note` | Save an assembly and its pinned part references.<br>保存装配及其引用的零件版本。 |
| `asm_linkage` | Read | `params` | — | Solve a planar or spatial closed chain and report motion and dynamics.<br>求解平面或空间闭环机构，返回运动和动力学结果。 |
| `asm_linkage_preview` | Read | `params` | — | Check bound parts for interference at sampled poses.<br>检查已绑定零件在采样姿态下的干涉。 |
| `asm_linkage_commit` | Save | `id` `params` | `base` `name` `note` | Save a closed-chain mechanism with its component bindings.<br>保存闭环机构和零件绑定。 |
| `asm_restore` | Save | `id` `base` `revision` | `note` | Restore an earlier assembly or mechanism as a new revision.<br>将历史装配或机构恢复为新版本。 |
| `asm_verify` | Read | `id` | `revision` | Read back the saved assembly STEP.<br>回读已保存的装配 STEP。 |
| `asm_exports` | Read | `id` | `revision` | Locate existing STEP, BOM, motion and report files.<br>获取已有 STEP、物料清单、运动数据和报告的路径。 |

## Studies

**工程分析与质量** · `P…` → `J…` · [GD&T / 形位公差](../GDT.md) · [Fields / 多物理场](../MULTI.md) · [CAM post / 后处理](../POST.md)

Supply the saved **part** `id` and exact `revision`. For `eng_gdt`, pass a drawing job in `options.drawing`. For `eng_post`, pass a CAM job in `options.cam`. Each parent must belong to the same part revision. See `quality_describe` for the remaining setup fields. Post-processing writes executable NC for independent review. WAO CAD does not control the machine.

传入已保存的 **零件** `id` 和明确的 `revision`。`eng_gdt` 的 `options.drawing` 指向工程图任务，`eng_post` 的 `options.cam` 指向 CAM 任务，必须来自同一零件版本。其余设置见 `quality_describe`。后处理会生成含可执行指令的 NC 文件，需独立审查。WAO CAD 不控制机床。

| Operation / 操作 | Mode / 模式 | Required / 必填 | Optional / 可选 | Purpose / 用途 |
| --- | --- | --- | --- | --- |
| `eng_describe` | Read | — | — | Read units, settings and limits for engineering studies.<br>查询工程分析的单位、选项和适用范围。 |
| `quality_describe` | Read | — | — | Read GD&T controls and post-processor settings.<br>查询形位公差及后处理选项。 |
| `eng_drawing` | Job | `id` `revision` | `options` | Create orthographic views, dimensions and notes.<br>生成正投影视图、尺寸和说明。 |
| `eng_gdt` | Job | `id` `revision` `options` | — | Add tolerance controls and an inspection record to a drawing study.<br>基于工程图生成公差标注和检验记录。 |
| `eng_process` | Job | `id` `revision` | `options` | Estimate material, operations and inspection points.<br>估算用料，规划工序和检验点。 |
| `eng_fea` | Job | `id` `revision` | `options` | Screen linear static elasticity on a 3D mesh.<br>用三维网格进行线弹性静力初筛。 |
| `eng_multi` | Job | `id` `revision` | `options` | Screen electrical, thermal and elastic response.<br>初步评估电、热和弹性响应。 |
| `eng_cam` | Job | `id` `revision` | `options` | Plan and simulate three-axis roughing toolpaths.<br>规划并模拟三轴粗加工刀路。 |
| `eng_post` | Job | `id` `revision` `options` | — | Generate an offline Grbl or LinuxCNC program for review.<br>生成待审查的 Grbl 或 LinuxCNC 离线程序。 |
| `eng_runs` | Read | `id` `revision` | — | List archived jobs for the specified part revision.<br>列出指定零件版本的已归档任务。 |
| `eng_inspect` | Read | `id` `revision` `job` | — | Read a job’s inputs, results and output paths.<br>查看任务输入、结果和文件路径。 |
| `eng_verify` | Read | `id` `revision` `job` | — | Check input, output and applicable parent-job digests.<br>核对输入、输出及关联上游任务的校验值。 |

## Native files

**原生文件** · `N…` · [Supported edits / 编辑范围](../NATIVE.md) · [Assemblies / 装配](../ASSEMBLY7.md) · [Drawings / 图纸](../DRAWING7.md)

Use `--open-native <id> <primary> [refs...]` to index local documents. This separate CLI action writes an archive. Inspect the project before editing. `native_build` needs the desktop adapter and installed SOLIDWORKS. The public kit omits that adapter. Check `native_list.desktopAdapter` before offering this operation.

用 `--open-native <id> <primary> [refs...]` 为本地文件建立索引。该独立 CLI 命令会写入档案。修改前先读取项目支持的编辑项。`native_build` 依赖桌面适配器和已安装的 SOLIDWORKS。公开包不含该适配器，调用前请检查 `native_list.desktopAdapter`。

| Operation / 操作 | Mode / 模式 | Required / 必填 | Optional / 可选 | Purpose / 用途 |
| --- | --- | --- | --- | --- |
| `native_list` | Read | — | — | List indexed native projects and desktop adapter availability.<br>列出原生项目并查询桌面适配器状态。 |
| `native_inspect` | Read | `id` | `revision` | Read a native revision, diagnostics and allowed edits.<br>读取原生版本、诊断和允许的修改。 |
| `native_commit` | Save | `id` `base` `edit` | — | Apply one supported edit to a new native revision.<br>将受支持的修改保存为原生新版本。 |
| `native_verify` | Read | `id` | `revision` | Compare archived files against their recorded hashes.<br>核对原生归档文件和清单中的哈希值。 |
| `native_build` | Save | `id` `part` `revision` | — | Build a new native part from a pinned WAO part via the desktop adapter.<br>通过桌面适配器从指定 WAO 零件版本生成新原生件。 |

## Flange

**示例法兰装配** · `R…`

These unprefixed operations address the built-in flange, sleeve and shaft assembly. Use `changes` for individual assignments. Supply only real measurements in millimetres. The audit log also records failed commit, restore, verify and measurement attempts.

这组无前缀的操作针对内置法兰、轴套和轴装配。可在 `changes` 中只提交需要修改的字段。测量数据必须来自真实读数，单位为毫米。提交、恢复、校验和实测登记的失败尝试也会写入审计日志。

| Operation / 操作 | Mode / 模式 | Required / 必填 | Optional / 可选 | Purpose / 用途 |
| --- | --- | --- | --- | --- |
| `describe` | Read | — | — | Read flange dimensions, units, materials and allowed ranges.<br>查询法兰尺寸、单位、材料和可选范围。 |
| `inspect` | Read | — | `revision` | Read saved parameters, status and warnings.<br>读取已保存的参数、状态和警告。 |
| `intent` | Read | `text` | `base` | Parse explicit Chinese or English parameter assignments locally and preflight.<br>在本地解析中英文参数赋值并预检。 |
| `preview` | Read | `changes` | `base` | Check proposed parameter changes against design rules.<br>按设计规则预检参数变更。 |
| `commit` | Save | `base` `changes` | `note` | Save the reviewed changes against the current base.<br>基于当前版本保存已复核的变更。 |
| `history` | Read | — | — | List revisions from newest to oldest.<br>按时间倒序列出版本。 |
| `restore` | Save | `base` `revision` | `note` | Create a new revision from an older flange design.<br>将历史法兰设计恢复为新版本。 |
| `verify` | Read | — | `revision` | Reopen the assembly and three STEP parts. Logs an audit event.<br>回读装配和三个零件的 STEP，并写入审计事件。 |
| `measure` | Log | `revision` `dx` `dy` `reading_min` `reading_max` | — | Evaluate and log physical inspection readings.<br>评估实测数据并记入审计日志。 |
| `audit` | Read | — | — | List up to 150 recent flange events, including failed attempts.<br>读取最近最多 150 条法兰事件，包括失败记录。 |
| `exports` | Read | — | `revision` | Locate saved STEP, DXF, drawings, BOM, motion and reports.<br>获取已有 STEP、DXF、工程图、物料清单、运动数据及报告的路径。 |

---

[Operation definitions / 操作定义](../src/policy.rt) · [MCP and OpenAPI schemas / 接口定义](../src/catalog.rs) · [HTTP server / 本机服务](../src/http.rs) · [CLI / 命令行](../src/main.rs)
