# Audio Platform 文档地图

当前文档以 v1.6 为事实源；历史文档仅在仍被 ADR、test 或 evidence gate 引用时保留。

## 当前阅读顺序

1. `../README.md`
2. `../ARCHITECTURE.md`
3. `CURRENT_STATE.md`
4. `product/PRD-v1.6.0.md`
5. `implementation/v1.6/README.md`
6. `implementation/v1.6/STATUS.md`
7. `implementation/v1.6/LIBRARY_SUPPORT_MATRIX.md`
8. `implementation/v1.6/LOCAL_TASK_PACK.md`
9. `validation/RELEASE-GATES.md`
10. `../adr/`

## 历史兼容资料

`implementation/v1.5/`、`product-specs/internal-app/`、`evidence/internal-app/` 和部分旧 exec-plan
仍被既有测试/ADR/evidence hash 引用，因此暂时保留。它们描述当时已接受的历史契约，**不是当前 runtime 事实源**。
涉及 Redis/RQ/PostgreSQL-required 的旧语义已经由 ADR-0034 与 v1.6 PRD supersede。

Git history 负责历史追溯；不要再新增重复 archive 镜像。
