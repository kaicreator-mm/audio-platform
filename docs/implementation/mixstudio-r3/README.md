# MixStudio R3 · 从可编辑样片到可交付工程

本目录是 audio-platform 的前瞻版本规划。先看 PRD-L1.md、L2.md，再看 L3.md 和 TASKS.md。sources.json 的键均属于 kaicreator-mm。MixStudio-R2.html 是原始交互基准，sha256 为 5a1284f28fbd11f46948543759b75a04ce0eed34d0c53658561b8b120e281536。桌面浏览器离线打开。R3 增量以 PRD 为准。运行 python check.py 检查计划图、追溯与参考行为。

## 范围与权威

- 仅此版本采用 ai-development-standard 4.19.0，精确修订见 sources.json 和本目录 .dev-standard/VERSION。根 AGENTS.md 的运行和验证边界继续有效，v1.6 的历史验收不变。该规划不替外部仓库升级标准。分支 version/mixstudio-r3 独立集成，使用 Git monorepo，先复用兼容层，禁止直接覆盖 main 或合并两仓历史。
- L1 产品约束来自产品定义、R2 与明确的 R3 决策。候选基线用于审核和本地实施准备。规划提交给出固定设计输入，未声称 Owner、独立 Review、原生 DAG、CI、产品验收或 RQ 已通过。见 HANDOFF.md。开发图与用户在 MixStudio 内创建的制作图严格分开。
- 核对仓库 AGENTS、上级及目标路径规则，按固定 ADS 的 AGENTS、DEVELOPMENT_WORKFLOW、GITHUB_AGENT_INTERACTION_PROTOCOL、GITHUB_WORK_ITEM_CONTRACT_STANDARD、TASK_DECOMPOSITION_STANDARD、EXECUTION_PACK_STANDARD、LOCAL_AGENT_HANDOFF_PROTOCOL、VALIDATION_STANDARD 与 RELEASE_STANDARD 办理各阶段。若发现既有更高优先级 pin 或架构冲突，回报具体差异，不隐式改针。
