# Target Monorepo Layout

```text
packages/
  audio-harness/                 # NEW bounded context
    pyproject.toml
    src/audio_harness/
      contracts/
      bundle/
      compiler/
      resolver/
      rules/
      validation/
    tests/

  media-core/                    # existing
  audio-kernel/                  # existing
  adapters/                      # existing

verticals/
  burmese-music/
    harness/
      overlays/                  # vertical/locale-specific only

apps/
  ops-api/
    <existing package>/
      application/
        harness/
        audio_operations/
        reviews/
      persistence/
        repositories/
      transport/
        http/

  worker/
    <existing package>/
      harness_replay/
      harness_shadow/
      knowledge_sync/

  ops-web/
    src/
      features/
        harness/
        production/
        review/
      components/
        form-runtime/

eval/
  harness/
    cases/
    baselines/
    reports/
```

## Rules

- `packages/audio-harness` framework-neutral。
- SQLAlchemy/FastAPI 留在现有 application/infrastructure。
- frontend 业务类型尽量从 OpenAPI 生成。
- generic audio Harness 不放 `burmese-music` vertical。
- 不为了匹配本文目录而移动稳定代码。
