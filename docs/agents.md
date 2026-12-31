# A reviewable CAD agent

WAO CAD runs a local Model Context Protocol server over stdio. The agent works on the same project history as the Windows workbench when both use the same data directory. Coordinates and lengths in these examples are in millimetres.

[English](../README.md) · [中文工作台说明](../GUIDE.zh-CN.md) · [Tool definitions](../src/policy.rt)

## 1. Connect with read-only access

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

Change both paths. For the normal desktop projects, omit `env` and use the same Windows user. The default data root is `%LOCALAPPDATA%\WAO CAD 7`. Start the desktop with the same `WAO_HOME` if using a sandbox. Do not use a customer project as a first test.

A read-only MCP server exposes 36 tools. It can initialize local sample data, unpack libraries and write diagnostic records. It cannot commit a new design through MCP. A separate desktop session or HTTP process has its own access policy.

## 2. Start with a bounded request

> Inspect the part grammar and generate a hub recipe. Preview it in millimetres. Report volume and STEP validity and list the feature names. Wait for review. Do not save, publish files or send data to another service.

| Tool | How to use it |
|---|---|
| `cad_studio_describe` | Discover supported features and limits before creating a plan. |
| `cad_studio_recipe` | Try `{"kind":"hub"}`. The result contains editable features. |
| `cad_studio_preview` | Provide a new `id` such as `hub-demo` and the returned `name` and `features`. Require `report.valid` and `report.step.valid`. |
| `cad_studio_inspect` | For an existing part, read its active revision, feature tree and history. |

## 3. Opt into writes for a trusted client

Change the launch argument to `--mcp` and restart the connector. This exposes 53 tools. The server does not pause for a person to approve each client write. Put that approval step in your client or workflow.

1. Preview the **entire** feature array, preserving untouched operations and their order.
2. After approval, call `cad_studio_commit` with the same parameters. For a new part omit `base`. To edit an existing part, pass the latest revision as `base`. If the version changed, inspect and preview again.
3. Use `cad_studio_verify` with the returned `id` and `revision`. Confirm `step.valid`. Use `cad_studio_exports` to locate that revision's STEP, STL and design files.
4. Report the revision, measurements and check results. A successful calculation does not validate the intended load case or manufacturing process.

The [pulley script](../examples/pulley_roundtrip.py) exercises the same operations using the CLI. The CLI omits the MCP `cad_` prefix and accepts a JSON object on stdin.

```powershell
$exe = '.\WAO-CAD-7.0-x64.exe'
'{"kind":"hub"}' | & $exe --call studio_recipe | ConvertFrom-Json
'{}' | & $exe --call studio_list | ConvertFrom-Json
```

## Native file trials

Open a test copy and its references in the workbench first. Then use `cad_native_list`, `cad_native_inspect` and `cad_native_verify`. Changes in write mode use `cad_native_commit` with the project ID, current `base` and one explicit edit. Stop on unsupported geometry, missing references or a stale base. [Native operations](../NATIVE.md) and [MCP regression](../tools/test_mcp7.py) describe the limited subset.

## Keep data local

The desktop, CLI and stdio server run on the workstation. A cloud-backed client can transmit prompts, project names, features, paths and tool outputs. For confidential work, choose an approved local model and check client logging and telemetry. The optional loopback HTTP server supports writes and is intended for the local user. Do not expose it through a tunnel or public interface.
