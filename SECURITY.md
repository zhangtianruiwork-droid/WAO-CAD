# Security and design privacy

## Reporting a vulnerability

Please keep sensitive reports out of public issues, pull requests and discussion threads. If you see **Report a vulnerability** on the [Security tab](https://github.com/zhangtianruiwork-droid/WAO-CAD/security), use [GitHub's private reporting flow](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately). If the option is missing, open a public issue titled **Private security contact requested** with only a request for a private channel. Wait for that channel before sharing details.

请勿在公开讨论中发布漏洞细节、客户模型或访问凭据。如仓库的 Security 页面提供私密报告入口，请使用该入口。若未提供，请只发帖请求私下联络方式，确认渠道后再提交详情。

For a private report, include the version or commit, Windows build, affected interface, expected access boundary, observed effect and a minimal synthetic reproduction. Mention any mitigations you have tested. Leave out live credentials and production files. If a credential has already been exposed, revoke it with the provider.

## Working with project data

| Interface | What to check |
| --- | --- |
| CAD files and archives | Work on copies of trusted files. Imported models can contain private properties, embedded images, drawing notes and links to other documents. |
| MCP | Start with `--mcp-readonly`. A client can pass tool results to its configured model. Use `--mcp` only with clients you trust to save revisions. |
| AI assistant | Check the endpoint and the proposed payload. Use an approved local model for work that must stay on the device. |
| Local HTTP service | Keep the service on loopback. It accepts write operations and has no per-user authentication. Avoid port forwarding or exposing it through a proxy. |
| Logs and examples | Reproduce issues with invented values. Inspect screenshots, filenames, prompts and diagnostic output before sharing. |

For a calculation or drawing discrepancy with no security impact, use the [bug form](https://github.com/zhangtianruiwork-droid/WAO-CAD/issues/new?template=01-bug.yml). Pause use of the affected output and have a qualified person review it before manufacturing.
