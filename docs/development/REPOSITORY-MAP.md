# Repository Map

```text
packages/
  media-core/       最低层 media/evidence/version/timeline primitives
  audio-kernel/     audio mechanics / canonical / estimators
  adapters/         technical provider/storage/queue contracts
  audio-harness/    v1.5 P0 framework-neutral Domain Harness foundation

verticals/
  burmese-music/    music + Burmese domain/application/persistence

apps/
  cli/              developer/status CLI
  api/              legacy dependency-free identity/quota contract shell
  ops-api/          main intranet FastAPI composition root
  worker/           RQ worker + reconciliation
  ops-web/          main human-facing intranet React console

tools/
  eval-harness/     evidence/evaluation gate

eval/
  burmese-music/    eval identity/manifests/protocols

infra/
  postgres/         Alembic and schema infrastructure

adr/
  accepted expensive-to-reverse decisions

docs/
  current facts + product + architecture + implementation + validation
```

## Dependency rule

当前稳定方向：

```text
media-core        audio-harness
  ↑                    ↑
audio-kernel      composition/application wiring
  ↑                    ↑
burmese-music ---------+
  ↑
apps
```

`adapters` 提供 technical seams；platform package 不 import vertical。

`audio-harness` 已作为 dependency-free / framework-neutral root 落地；其 contracts、
compiler、resolver、rule/form runtime、persistence ports 等不得 import FastAPI/SQLAlchemy/React。
