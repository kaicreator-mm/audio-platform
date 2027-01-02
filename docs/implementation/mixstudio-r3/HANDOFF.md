# R3 本地执行合同

## 开始

1. 在原生 Windows 用 gh 读取父 Issue 与所有引用，执行 git fetch origin version/mixstudio-r3，确认规划 SHA 是当前版本头的祖先。建立独立 worktree，读取根 AGENTS.md 与本目录 README、标准固定修订及其 AGENTS、PRD-L1、L2、L3、TASKS、sources.json，离线打开原型。命令在本目录运行 python check.py。禁止使用聊天记忆补充合同。
2. 本地 agent 先负责规划落地。检查 ADS Plan/Freeze 记录、Issue body v3、类型、状态、review policy、版本和原生关系。先 python bind.py <规划SHA> 检查，再 python bind.py <规划SHA> --apply 仅补本版缺少的原生 blocked_by，再读回全部 32 条。使用 gh 已认证账号，拒绝错误仓、重复项、额外边和基线不符。类型/状态等按 ADS 既定控制方式补齐，不能用普通评论替代原生事实。资格缺失时先完成有权补齐的准备和修复，缺权限或冻结所需独立判断时给出最小阻塞事实，不可自签。
3. 在同一交接内继续所有合法可执行节点，从 A01 开始，直至 V01 和验证交接。父 Issue 仅协调。每个任务核对最新原生依赖、接受记录、基线、已接受 Claim 与当前 Execution Pack，再按 ADS JIT 从最新合格版本头建立 task/mixstudio-r3-<id> 独立工位。一个工位只执行一个已认领节点。集成后刷新，失效包不复用。缺审核时继续独立就绪项。禁止用 dag.json 自行宣布 ready、抢占或跳过依赖。
4. 全程 LOCAL_BUILDER。每个节点按 TASKS 的输入、写集、输出和失败条件执行。先做真实失败复现或红测，再契约、实现、错误恢复、验证和文档。除写集外只允许生成未跟踪临时证据，禁止修改原型、标准、阈值、旧应用和上游。跨写集需求先更新相应任务权威。测试夹具与真实 provider 结果隔离，禁止硬编码样片、固定对话路由、模拟成功或隐藏失败。

## 命令契约与交付

以下 npm 脚本由 A01 在 mixstudio/ 建立，后续任务必须接入，缺测试时失败。不是已有仓库命令。依赖打包先按 sources.json 在隔离目录完成，优先采用已核对的精确消费包，不要求发布 registry。前端、Host 和 worker 启动文档随 I02 交付。

- A01 建立 npm ci --ignore-scripts、npm run lint、npm run typecheck、npm run test:task -- <ID>、npm run build、npm run dev 入口。每个叶节点跑 lint、typecheck、本节点实际测试和 git diff --check。Python 变更另在相应 uv 环境执行 ruff、pytest 和边界检查。使用项目锁文件，记录工具版本和退出码。
- I01 增加 npm run test:integration，包括 SQLite 重启、并发、幂等、故障恢复、真实 FFmpeg 与受控 SDK 调用。I02 增加 npm run test:browser，包括 J1–J6、真实 UI 输入、无控制台错误、前后截图、导出文件解码与摘要。V01 提供 npm run verify 和 npm run benchmark，汇合全量回归，原仓根 uv sync --locked、uv run ruff check .、uv run pyright packages verticals tools apps、uv run pytest -q，保持既有 Woodpecker 约束。基线失败独立记录。不得编辑或打开外部 Hidden 包。
- 无凭据时离线优先完成可执行测试。live profile 仅使用已配置授权端点及允许的测试素材，记录请求 ID、结果摘要、计费来源和脱敏日志。无条件执行的真实门禁不可由 fixture 转绿。未授权付费、跨域外发、发布、合并 main 和破坏性迁移均不执行。
- 每节点预 PR 本地检验后按仓库流程推送任务分支、创建指向 version/mixstudio-r3 的 PR，记录精确 head/tree、基线、改动、命令、失败与修复、制品摘要、TASK_LEARNING 来源或 NONE_MATERIAL。独立 Review required。集成按 ADS 现有授权和门禁执行，作者不得替代独立验收。故障先在同一合法写集内修复，不能通过降低验收门槛消除失败。
- 最终回传 MIXSTUDIO_R3_LOCAL_DELIVERY_FOR_INDEPENDENT_ACCEPTANCE，含父与子 Issue/PR、基线与候选 SHA/tree、SDK/DE 实装摘要及实际调用、三条真实制作路径、J1–J6、模型/浏览器/编码/CI 分项 PASS、FAIL、BLOCKED 或 NOT_RUN、P0/P1/P2、产物位置和下一独立审核对象。仅真实执行并保留证据才能报 PASS。不得宣称资格发布。
