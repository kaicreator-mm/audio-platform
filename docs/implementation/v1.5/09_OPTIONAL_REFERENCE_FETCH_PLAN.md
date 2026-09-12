# Optional L3 Reference Fetch Plan

用途：如果执行环境允许联网，可把参考仓库放到项目外的只读目录，例如 `../_references/audio-platform-v1.5/`。

**不要提交到 Audio Platform Git 仓库。**

建议优先只拉以下高价值参考，其他按 Task 需要再取：

## AGENTSKILLS
- Repo: `agentskills/agentskills`
- Pin: `69ef37e9424c0a7ea9dd2293b559e43ec8176379`
- License: Apache-2.0
- Paths: docs/specification.mdx, skills-ref/src/skills_ref/models.py, skills-ref/src/skills_ref/parser.py, skills-ref/src/skills_ref/validator.py, skills-ref/src/skills_ref/prompt.py, skills-ref/tests/test_parser.py

## MLFLOW
- Repo: `mlflow/mlflow`
- Pin: `80a960a03ad691ead0f1a414a1f349d6ab18b59d`
- License: Apache-2.0
- Paths: mlflow/store/model_registry/sqlalchemy_store.py, mlflow/tracking/client.py, tests/tracking/test_model_registry.py, tests/store/model_registry/test_sqlalchemy_store.py, docs/docs/classic-ml/model-registry/workflow.mdx

## RJSF
- Repo: `rjsf-team/react-jsonschema-form`
- Pin: `033a53f57e86b31af22e9361e6574eb646eaca03`
- License: Apache-2.0
- Paths: packages/utils/src/types.ts, packages/validator-ata/test/validator.test.ts, packages/docs/docs/api-reference/utility-functions.md

## PYJSONSCHEMA
- Repo: `python-jsonschema/jsonschema`
- Pin: `865c27fc3df08a082740d7743583795235fdfe81`
- License: MIT
- Paths: jsonschema/tests/test_validators.py, json/bin/jsonschema_suite

## CANONJSON
- Repo: `matrix-org/python-canonicaljson`
- Pin: `086e89950738046b3d4d63fff0b8ae9d1ea1975a`
- License: Apache-2.0
- Paths: tests/test_canonicaljson.py, src/canonicaljson/__init__.py

## OPENLINEAGE
- Repo: `OpenLineage/OpenLineage`
- Pin: `9ac19298c8ef518ed10c7a3af547c8ac86c2e012`
- License: Apache-2.0
- Paths: website/static/spec/1-0-1/OpenLineage.json, website/docs/client/python/usage.md, client/python/tests/test_http.py

## OTEL
- Repo: `open-telemetry/opentelemetry-python`
- Pin: `ab2267483ae402a7de09f89d999af11fa42f613b`
- License: Apache-2.0
- Paths: opentelemetry-sdk/tests/trace/test_trace.py, opentelemetry-configuration/tests/test_tracer_provider.py

## RQ
- Repo: `rq/rq`
- Pin: `861fbecaa85a4817a4e13afcd70927f89e4644c2`
- License: BSD-style 2-clause
- Paths: tests/test_retry.py, tests/test_worker.py, tests/test_results.py, tests/test_job_dependency.py

## REAPER_MCP
- Repo: `mthines/reaper-mcp`
- Pin: `4a01d1efe7b3b165e2354153445d515a101caf46`
- License: MIT
- Paths: README.md, CLAUDE.md, knowledge/plugins/, knowledge/genres/, knowledge/workflows/, knowledge/reference/

## MUSIC_SKILLS
- Repo: `bitwize-music-studio/claude-ai-music-skills`
- Pin: `b1b11a67e8ce5dd07691b68cf736cff8e4c55c87`
- License: CC0-1.0
- Paths: reference/SKILL_INDEX.md, skills/mix-engineer/, skills/mastering-engineer/, skills/lyric-reviewer/, skills/test/test-definitions.md, reference/mastering/

## LIBROSA
- Repo: `librosa/librosa`
- Pin: `f808bac0812469049fd8167c87f45813b7d57b32`
- License: ISC
- Paths: librosa/feature/, librosa/onset.py, librosa/beat.py, librosa/core/, tests/

## PYLOUDNORM
- Repo: `csteinmetz1/pyloudnorm`
- Pin: `b8d67bfd3ce5deef872f688fcfa491a0ca69fddd`
- License: MIT
- Paths: pyloudnorm/meter.py, pyloudnorm/normalize.py, tests/

## 禁止直接拉入代码复用的参考

- `PEDALBOARD` — GPL-3.0，Design-only。
- `COSMICPY` — GitHub metadata NOASSERTION，Design-only。
- ITU/EBU 标准 — 只做来源/实现事实引用，不复制全文。