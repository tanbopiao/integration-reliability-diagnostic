---
name: integration-reliability-diagnostic
description: 对智能体项目做第三方集成可靠性体检：熔断、回退、幂等是否到位。
---

# 集成可靠体检（Integration Reliability Diagnostic）

当用户要检查项目对接第三方服务时的熔断、回退、幂等处理是否健壮时使用。只读扫描。

## 用法

```bash
python3 integration_diagnose.py <project_dir> [--json]
```

## 输出说明

生成报告目录下的 Markdown 与 JSON 报告；findings 带稳定编号与整改建议。
