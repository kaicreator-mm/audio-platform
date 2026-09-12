# Active execution plans

这里只有当前仍有效、仍被 gate/test 使用，或仍管理外部 human/data blocker 的计划。

- `1500-v1.5-domain-harness.md`：v1.5 总执行计划。
- `0001-phase0-real-evals.md`：仍未完成的真实数据/人工证据 gate。
- `0002-phase2-3-technical-debt.md`：仍被 internal-app compatibility plan 引用的技术债输入。
- `0003-internal-app-gates.toml` + `0003-internal-app-luna-work-packages.md`：v1.4 internal-app accepted gate/contract machinery；不是 v1.5 新 feature plan，但当前测试和 ADR 仍依赖固定路径。

已完成且不再被 current gate/ADR/runtime 引用的计划不复制到仓库内 archive；通过 Git history 追溯。
