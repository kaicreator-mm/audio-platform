# Getting Started

## 先确认当前工作树

```bash
git status --short --branch
git rev-parse HEAD
```

本次审计包的 HEAD 是 `0a70f20...`，但存在 `adapters.runtime` 删除 blocker。

在该 blocker 未解决前，不要把 import/test failure 归因于 v1.5 Harness。

## 正常开发环境

```bash
uv sync --locked
make preflight
make arch
make test
make check
```

Frontend：

```bash
pnpm --dir apps/ops-web install --frozen-lockfile
pnpm --dir apps/ops-web test:run
pnpm --dir apps/ops-web build
```

## v1.5 开发入口

1. `../CURRENT_STATE.md`
2. `../product/PRD-v1.5.0.md`
3. `../implementation/v1.5/STATUS.md`
4. 选 first READY task
5. 阅读该 task 的 L3 Reference Pack
6. targeted tests
7. phase gate

## External services

没有真实 Cairn/dx-service/AI Runtime contract 时：

**不要猜 endpoint。**

实现 Port + Fake Adapter + Contract Test，等待真实 contract 接入。
