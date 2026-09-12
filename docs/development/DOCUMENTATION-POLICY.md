# Documentation Policy

## 四种真相不要混写

### Current fact
来自当前源码/测试，写在 `CURRENT_STATE.md` / `architecture/CURRENT-ARCHITECTURE.md`。

### Product target
来自 PRD，写在 `product/`。

### Implementation plan
来自 L2/L3 Task，当前版本写在 `implementation/v1.5/`。

### Accepted durable decision
来自 ADR，写在根 `adr/`；仍被 ADR/gate 依赖的 supporting contract/evidence 保留原路径直到正式迁移。

## 状态规则

- planned/target 不能写成 implemented。
- 环境未运行不能写 PASS。
- 历史 test result 必须带日期/revision。
- active task status 只从 `implementation/v1.5/STATUS.md` 读取。
- 已完成旧版本的重复 task/refactor/result 文档不作为当前状态源。

## 历史资料规则

Git history 是默认历史归档。以下文件应从当前工作树删除，而不是复制进 `docs/archive/`：

- 已完成版本的重复 task pack；
- 已被当前架构/PRD取代的 refactor proposal；
- 一次性 replacement manifest / delete script；
- 已被更新审计报告取代的旧 audit；
- 对当前测试、ADR、运行或 release gate 没有引用价值的 execution result。

例外：如果一个历史文件仍被测试、ADR、机器可读 gate、runbook 或 migration 明确引用，它仍是当前 contract/evidence 的一部分，不能只为目录整洁而删除。

## 更新触发

改以下内容必须同步文档：

- public contract
- DB schema
- architecture boundary
- Harness primitive/lifecycle
- Rule/Form semantics
- AI Runtime/Cairn/dx contract
- release gate
- operator runbook
