# Connect an agent to WAO CAD

**English** · [简体中文](agents.zh-CN.md) · [Project](../README.md) · [Tool definitions](../src/policy.rt) · [MCP transport](../src/catalog.rs)

Preview a six-hole hub, inspect its four features, then change the pattern to eight holes. The agent can do the first half with read-only access. The measured difference after the edit is **1,162.947229 mm³** of material removed.

## 1. Start a local server

Use the assembled `WAO-CAD-7.0-x64.exe`. [Install or build it](../BUILD.md) before connecting. Your MCP client must be able to launch a local process and communicate over **stdio**. It starts the executable itself. No HTTP server, API key or model provider is required by WAO CAD for these operations.

Example for clients using the `mcpServers` configuration format. Adapt the configuration keys to your client and replace both absolute paths.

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

- Choose a new, writable `WAO_HOME` for the trial. To share the workbench’s projects, launch both processes with the same root. Omitting `env` uses the process environment. If `WAO_HOME` is unset, WAO CAD uses `%LOCALAPPDATA%\WAO CAD 7`.
- After `initialize` and `notifications/initialized`, check `tools/list`. WAO CAD 7.0.1 exposes **36** read-only tools. `cad_studio_preview` should be present and `cad_studio_commit` absent. Allow extra time for first-run extraction.
- Read-only mode prevents design commits, restores, measurement logging and new study archives through this MCP process. It still unpacks libraries, initializes a sample flange and can write temporary data and audit records. A separate workbench, CLI or HTTP process can still write.

**Privacy.** A remote model or MCP client may receive prompts, feature definitions, file paths and tool results. For confidential work, use an approved local model and check client logs, telemetry and permissions. Keep the optional write-enabled HTTP server on loopback.

## 2. Preview the hub

Try this request with your client.

> In a fresh workspace, preview a stepped hub called `demo-hub` with a 100 mm outer diameter, 24 mm total height, 8 mm flange, 26 mm bore and six mounting holes. List the feature names, volume and STEP check result. Stop before saving.

Call `cad_studio_list` with `{}` to ensure the ID is free, then `cad_studio_describe` with `{}` to discover the feature grammar. The following object is the **params** of an MCP `tools/call` request. When using a tool form, enter just the `arguments` object.

```json
{
  "name": "cad_studio_recipe",
  "arguments": { "kind": "hub", "w": 100, "h": 24, "t": 8, "bore": 26, "count": 6 }
}
```

Use the returned name and full ordered array to build the arguments for `cad_studio_preview`. Coordinates and lengths here are in millimetres. The recipe computes the mounting hole diameter.

```python
# recipe is the structuredContent object from cad_studio_recipe.
part = {"id": "demo-hub", "name": recipe["name"], "features": recipe["features"]}
```

Check `saved == false`, `report.valid == true` and `report.step.valid == true`. Expect **96,476.636551 mm³**, 12 faces and four features. The preview creates no part revision.

## 3. Save only after review

Change the launch argument to `--mcp` and reconnect. This mode exposes **53 tools**. Writes can run without a desktop confirmation. Require approval in the client or workflow. If reconnecting loses the preview, repeat it and review the result before committing.

| Operation | Exact arguments and checks |
|---|---|
| Create | Send the reviewed `part` to `cad_studio_commit`. Omit `base` on creation. Require `saved == true` and retain the returned `id` and `revision`. A fresh run yields `P0001`. |
| Check the saved solid | Call `cad_studio_verify` with `{"id":"demo-hub","revision":"P0001"}`, substituting the actual revision. Check `step.valid` and compare `step.volume_mm3` with the preview. |
| Locate files | Call `cad_studio_exports` with the same pinned arguments. `files["part.step"]` and `files["project.zip"]` are local paths. |
| Read before editing | Call `cad_studio_inspect` with `{"id":"demo-hub"}` to get the latest `revision`, `features` and `history`. Confirm this is the reviewed hub. |

For **this fixture**, the fourth feature cuts the polar pattern. Keep every other feature and the order intact.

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

Preview `update` with `cad_studio_preview`. After approval send the same object to `cad_studio_commit`, then verify the returned revision. In the test run, `P0002` had **95,313.689322 mm³** and 14 faces. The first revision remained readable. A passing STEP check measures consistency with the saved solid. Engineering suitability still needs review.

## 4. Handle conflicts and errors

- Inspect the JSON-RPC `error` first. A direct write request to read-only mode returns `-32602` with `Read-only mode`. Wrong tool names and invalid argument types can also return `-32602`.
- For a tool result, check `result.isError` and `result.structuredContent.ok`. Read `code` and `message` on failure. Send only the fields from the tool’s `inputSchema`. For example, omit the recipe’s `note` from a preview.
- On `REVISION_CONFLICT`, stop. Inspect the latest part, compare its tree with the one reviewed, reapply the intended change, preview and request approval again. Blindly replacing `base` can overwrite intervening edits. After a timeout, inspect the history before retrying.
- Use IDs matching `^[a-z][a-z0-9_-]{0,23}$` and avoid Windows device names. Part tools use `P…` revisions. Assemblies, native files and the flange example have separate histories.

## 5. Try a native document

Open a **copy** and all required references in the workbench first. Discover projects with `cad_native_list` and `{}`. Inspect a returned ID with `cad_native_inspect`. Review `engine`, `revision`, diagnostics, dependencies and editable dimensions. The Studio preview above works on WAO parts. Native documents have a separate edit path.

In write mode, `cad_native_commit` takes `id`, the inspected `base` and **one** `edit`. Use only a supported edit from the [native document guide](../NATIVE.md). Stop on missing references, unsupported geometry or a stale base. Call `cad_native_verify` with the new `id` and `revision`. `hashes: true` confirms file integrity. Reopen a copy and inspect dimensions, geometry and references separately. [Native MCP test](../tools/test_mcp7.py)

## Optional SDK smoke test

This read-only check uses the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), a temporary workspace and no AI service. Save the Python block as `preview.py`. From that folder, use Python 3.11 and adjust the EXE path. Package installation needs a package source. The expected output is `36 tools | 96476.636551 mm³ | STEP valid`.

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

The [release test](../tools/test_release.py) exercises both access modes. For a separate CLI round trip with saved STEP exports, see the [pulley example](../examples/pulley_roundtrip.py). CLI operation names omit the MCP `cad_` prefix.
