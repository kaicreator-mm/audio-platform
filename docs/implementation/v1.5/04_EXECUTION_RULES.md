# Low-cost Model Execution Rules

1. 每次只执行一个 Task。
2. Tests → Contract → Interface → Core Implementation → Failure Handling → Docs。
3. 不猜 Cairn / dx-service / AI Runtime API。
4. 没有真实 contract 时：Port + Fake Adapter + Contract Test。
5. 不增加 Neo4j / Temporal / Kafka / LangGraph / OPA server。
6. 新用例走 `Use Case → Port/UoW → Scoped Repository`。
7. 禁止新增 `service.repository.*` 风格依赖。
8. 不 reset/clean 用户工作区。
9. 不处理无关 formatting/lockfile。
10. 每个 task 必须报告修改文件、测试、未运行项和风险。
11. 不自行启动下一 Task。
