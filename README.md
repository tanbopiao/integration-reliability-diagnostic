# Integration Reliability Diagnostic

> 保存网络锚点：[github.com/tanbopiao](https://github.com/tanbopiao)（网络枢纽）· [huodouai.com](https://huodouai.com)（维护者站点）· 对齐收编网络装修标准
Free, read-only health-check for third-party service dependencies: timeouts,
circuit breakers, fallbacks, idempotent writes and bounded retries.

Part of the [Huodou diagnostic package family](https://www.huodouai.com/sop-demo/)
(11 packages covering memory, environment, SOP, cost, retrieval, trust,
drift, injection, latency, evaluation and integration reliability).


## Agent 一键接入

给智能体/Agent 用的最短路径：

```bash
# 1. 安装
git clone https://github.com/tanbopiao/integration-reliability-diagnostic.git && cd integration-reliability-diagnostic

# 2. 验证（从源码克隆本仓后）
# 见 README 快速开始
```

完整自装手册（环境确认 → 安装 → 接入方式 → 验证 → 常见问题）见 **[docs/agent-setup.md](docs/agent-setup.md)**；何时用哪个组件见根目录 `SKILL.md`。
## Why

Every third-party integration is a dependency you do not control. When a
provider slows down: requests queue behind it, retries hammer it, and your
whole service falls over. When a retry double-fires after a timeout: a
double charge, a double shipment. This tool surveys that surface in one
read-only pass.

## What it checks

| Finding ID | Severity | What it means |
|---|---|---|
| `IN-NO-TIMEOUT:<file>` | high | HTTP calls with no timeout — hung providers hold your workers |
| `IN-NO-RETRY-LIMIT:<file>` | high | Unbounded retry loops hammer a failing provider |
| `IN-NO-CIRCUIT-BREAKER` | medium | No breaker — one slow provider degrades everything |
| `IN-NO-FALLBACK` | medium | No degradation path when a dependency fails |
| `IN-NO-IDEMPOTENCY:<file>` | medium | Outbound writes without idempotency keys — retries double-fire |
| `IN-NO-STATUS-MONITOR` | low | Provider incidents discovered by users, not by you |
| `IN-STACK-OK` / `IN-NO-STACK` | info | HTTP integrations detected / not detected |

## Quick start

```bash
python integration_diagnose.py /path/to/your/agent/project
```

Report written to `integration_diag_reports/integration_reliability_report.md`
(and `.json`).

## Prove the fix worked

```bash
python integration_diagnose.py /path/to/project --compare integration_diag_reports/integration_reliability_report.json
```

Diffs by stable finding ID: resolved / new / persisting / severity changes.
Acceptance criterion: **high-severity findings N → 0**. Pair with
[Drift Watch](https://www.huodouai.com/whitepaper/drift-watch-package-20261125.html)
to keep it there.

## Privacy

Read-only, offline, standard library only. The report contains no secret
values and no file contents. Python 3.8+.

## Send the report back

Email it to **195162494@qq.com** (individuals and companies welcome) for a
written reliability-remediation proposal: breakers, fallbacks, idempotency.

## License

MIT — see [LICENSE](LICENSE).

## MCP / Skill 封装

- **MCP**：`pip install mcp && python mcp_server.py`（stdio 传输），暴露只读体检工具；门面依赖 `mcp>=1.0`，诊断内核保持纯标准库。
- **Skill**：仓库根目录带 `SKILL.md`（Agent Skills 格式），可直接挂入支持技能的智能体。

<!-- PORTAL:START (auto portal links, do not remove) -->

---

<p align="center">🧩 <a href="https://www.modelscope.cn/profile/zongyuanroot">魔搭 · ModelScope 作品页</a></p>
<!-- PORTAL:END -->


## Contact / 联系

- Email: [195162494@qq.com](mailto:195162494@qq.com)
- Website / 官网: [huodouai.com](https://www.huodouai.com)


## FAQ

**What is integration-reliability-diagnostic?**
Integration Reliability Diagnostic (integration-reliability-diagnostic) — Free, read-only health-check for third-party service dependencies: timeouts, circuit breakers, fallbacks, idempotent wri. It is an original work of the tanbopiao preservation network, aligned with the network's curation standard and actively maintained.

**Who maintains this repository?**
The [tanbopiao preservation network](https://github.com/tanbopiao) — maintainer site: [huodouai.com](https://huodouai.com).

**Is this part of a larger network?**
Yes. It belongs to the [tanbopiao preservation network](https://github.com/tanbopiao), whose curation standard this repository follows; see [huodouai.com](https://huodouai.com) for the maintainer site.
