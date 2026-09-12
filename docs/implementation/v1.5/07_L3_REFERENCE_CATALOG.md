# L3 Task-level Reference Catalog

研究冻结日期：**2026-09-11**。

## 使用规则

1. 当前 Audio Platform 源码始终是第一参考；外部实现用于验证模式，不覆盖已有正确架构。
2. GitHub 参考固定到 commit；执行模型不得自动跟随 main/master 最新内容。
3. 优先阅读 Tests → Contract/Interface → Core Implementation → Failure Handling → Examples/Docs。
4. GPL/许可证不明确项目只允许 Design-only，禁止复制代码。
5. 音频领域经验必须区分 Standard / Constraint / Rule / Technique / Heuristic / Pattern / Convention / Preference / Creative Exception。
6. 外部项目中的固定参数、阈值、genre convention 不得未经来源核验直接成为 Audio Platform Rule。

## INT — Current Audio Platform v1.4 source tree

- **Type**: internal
- **Repo/Source**: current repository
- **Pinned version**: `project HEAD at task execution time; P0-00 freezes it`
- **License**: project license
- **Copy policy**: PRIMARY — prefer existing code/tests over external patterns
- **Why**: 现有 UoW、scoped repositories、durable jobs、Evidence/Eval、OpenAPI、React patterns 是所有 v1.5 实现的第一参考。
- **Risk**: 当前 giant LibraryService/compatibility repository 只作为迁移源，不能作为新代码模板。
- **Read targets**:
  - `tests/test_codex_harness.py`
  - `**/application/library.py`
  - `**/application/analysis/run.py`
  - `**/persistence/repository.py`
  - `**/persistence/repositories/artifacts.py`
  - `**/application/ports/artifacts.py`
  - `**/*unit_of_work*.py`
  - `**/*dispatcher*.py`
  - `**/*worker*reconcil*.py`
  - `**/*evidence*.py`
  - `**/*eval*.py`
  - `apps/ops-web/src/**`
- **URL**: internal

## AGENTSKILLS — agentskills/agentskills

- **Type**: github
- **Repo/Source**: agentskills/agentskills
- **Pinned version**: `69ef37e9424c0a7ea9dd2293b559e43ec8176379`
- **License**: Apache-2.0
- **Copy policy**: May adapt structure with attribution/license compliance
- **Why**: Progressive disclosure、metadata discovery、parser/validator/tests 的最接近 Harness package 参考。
- **Risk**: 不要把自由 Markdown 或 scripts 直接升级为生产 runtime truth。
- **Read targets**:
  - `docs/specification.mdx`
  - `skills-ref/src/skills_ref/models.py`
  - `skills-ref/src/skills_ref/parser.py`
  - `skills-ref/src/skills_ref/validator.py`
  - `skills-ref/src/skills_ref/prompt.py`
  - `skills-ref/tests/test_parser.py`
  - `skills-ref/tests/test_validator.py`
  - `skills-ref/tests/test_prompt.py`
- **URL**: https://github.com/agentskills/agentskills

## MLFLOW — mlflow/mlflow

- **Type**: github
- **Repo/Source**: mlflow/mlflow
- **Pinned version**: `80a960a03ad691ead0f1a414a1f349d6ab18b59d`
- **License**: Apache-2.0
- **Copy policy**: May adapt concepts; avoid importing registry complexity wholesale
- **Why**: Immutable version、mutable alias、SQL registry、alias tests、promotion workflow。
- **Risk**: Audio Harness 不是 Model Registry；不要复制 ML artifact/storage/server 体系。
- **Read targets**:
  - `mlflow/store/model_registry/sqlalchemy_store.py`
  - `mlflow/tracking/client.py`
  - `tests/tracking/test_model_registry.py`
  - `tests/store/model_registry/test_sqlalchemy_store.py`
  - `docs/docs/classic-ml/model-registry/workflow.mdx`
- **URL**: https://github.com/mlflow/mlflow

## RJSF — rjsf-team/react-jsonschema-form

- **Type**: github
- **Repo/Source**: rjsf-team/react-jsonschema-form
- **Pinned version**: `033a53f57e86b31af22e9361e6574eb646eaca03`
- **License**: Apache-2.0
- **Copy policy**: Reference or dependency candidate; preserve local design system
- **Why**: JSON Schema → deterministic React form、conditional validation、uiSchema 分层。
- **Risk**: 不要让 UI schema 承载权威业务规则；未知 widget 必须 fail closed。
- **Read targets**:
  - `packages/utils/src/types.ts`
  - `packages/validator-ata/test/validator.test.ts`
  - `packages/docs/docs/api-reference/utility-functions.md`
- **URL**: https://github.com/rjsf-team/react-jsonschema-form

## PYJSONSCHEMA — python-jsonschema/jsonschema

- **Type**: github
- **Repo/Source**: python-jsonschema/jsonschema
- **Pinned version**: `865c27fc3df08a082740d7743583795235fdfe81`
- **License**: MIT
- **Copy policy**: Safe implementation reference / dependency candidate
- **Why**: Draft 2020-12 validator 和 if/then/else 的服务器端 validation 参考。
- **Risk**: 仅允许 PRD/FormSpec 规定的 JSON Schema subset，避免无限扩张 contract surface。
- **Read targets**:
  - `jsonschema/tests/test_validators.py`
  - `json/bin/jsonschema_suite`
- **URL**: https://github.com/python-jsonschema/jsonschema

## CANONJSON — matrix-org/python-canonicaljson

- **Type**: github
- **Repo/Source**: matrix-org/python-canonicaljson
- **Pinned version**: `086e89950738046b3d4d63fff0b8ae9d1ea1975a`
- **License**: Apache-2.0
- **Copy policy**: Implementation/reference candidate
- **Why**: Canonical serialization 与稳定 content hash 的小而清晰的参考。
- **Risk**: 先确认当前项目已有 canonical/hash 工具；不要无必要新增依赖。
- **Read targets**:
  - `tests/test_canonicaljson.py`
  - `src/canonicaljson/__init__.py`
- **URL**: https://github.com/matrix-org/python-canonicaljson

## JSONLOGIC — jwadhams/json-logic-js

- **Type**: github
- **Repo/Source**: jwadhams/json-logic-js
- **Pinned version**: `master snapshot reviewed 2026-09-11`
- **License**: MIT
- **Copy policy**: Design reference; implement typed Python AST locally
- **Why**: 小型 JSON AST rule representation / recursive evaluator 参考。
- **Risk**: 原项目动态 operator surface 比本 PRD 宽；Audio Rule 必须 typed、bounded、无扩展代码。
- **Read targets**:
  - `logic.js`
  - `tests/tests.js`
- **URL**: https://github.com/jwadhams/json-logic-js

## OPA — Open Policy Agent

- **Type**: docs
- **Repo/Source**: open-policy-agent/opa
- **Pinned version**: `docs/current at research date 2026-09-11`
- **License**: Apache-2.0
- **Copy policy**: Architecture/test-pattern reference only for v1.5
- **Why**: Policy 与 enforcement 分离、revision、decision log、policy tests。
- **Risk**: P0–P2 不引入 OPA/Rego service。
- **Read targets**:
  - `docs: management-bundles`
  - `docs: management-decision-logs`
  - `docs: policy-testing`
- **URL**: https://www.openpolicyagent.org/docs/policy-testing

## CEDAR — Cedar Policy

- **Type**: docs
- **Repo/Source**: cedar-policy/cedar
- **Pinned version**: `docs/current at research date 2026-09-11`
- **License**: Apache-2.0
- **Copy policy**: Validation-design reference only
- **Why**: Policy activation 前 schema/type validation 思路。
- **Risk**: Cedar 是授权 DSL；不要把 authorization semantics 硬套到 Audio Domain Rule。
- **Read targets**:
  - `docs: policy schema validation`
- **URL**: https://docs.cedarpolicy.com/policies/validation.html

## CEL — Common Expression Language

- **Type**: docs
- **Repo/Source**: google/cel-*
- **Pinned version**: `docs/current at research date 2026-09-11`
- **License**: Apache-2.0 family implementations
- **Copy policy**: Safety-model reference only
- **Why**: 无副作用、安全嵌入表达式的边界设计参考。
- **Risk**: P0 不要求引入 CEL runtime。
- **Read targets**:
  - `cel.dev language definition / non-Turing-complete expression model`
- **URL**: https://cel.dev/

## OPENLINEAGE — OpenLineage/OpenLineage

- **Type**: github
- **Repo/Source**: OpenLineage/OpenLineage
- **Pinned version**: `9ac19298c8ef518ed10c7a3af547c8ac86c2e012`
- **License**: Apache-2.0
- **Copy policy**: Data-model reference
- **Why**: Run/Input/Output/Facet lineage；适合映射 AudioOperation Evidence。
- **Risk**: 不增加 OpenLineage backend；Evidence 仍是项目领域对象。
- **Read targets**:
  - `website/static/spec/1-0-1/OpenLineage.json`
  - `website/docs/client/python/usage.md`
  - `client/python/tests/test_http.py`
- **URL**: https://github.com/OpenLineage/OpenLineage

## OTEL — open-telemetry/opentelemetry-python

- **Type**: github
- **Repo/Source**: open-telemetry/opentelemetry-python
- **Pinned version**: `ab2267483ae402a7de09f89d999af11fa42f613b`
- **License**: Apache-2.0
- **Copy policy**: Trace correlation reference / existing dependency if already used
- **Why**: trace/span/link 关联跨 Audio Platform、AI Runtime、Cairn、dx-service。
- **Risk**: Telemetry 不能替代业务 Evidence。
- **Read targets**:
  - `opentelemetry-sdk/tests/trace/test_trace.py`
  - `opentelemetry-configuration/tests/test_tracer_provider.py`
- **URL**: https://github.com/open-telemetry/opentelemetry-python

## RQ — rq/rq

- **Type**: github
- **Repo/Source**: rq/rq
- **Pinned version**: `861fbecaa85a4817a4e13afcd70927f89e4644c2`
- **License**: BSD-style 2-clause
- **Copy policy**: Existing runtime/reference
- **Why**: Retry、failed job、worker heartbeat/recovery、execution metadata。
- **Risk**: 项目已经有 Postgres durable truth + RQ reconciliation；不要反转成 Redis truth。
- **Read targets**:
  - `tests/test_retry.py`
  - `tests/test_worker.py`
  - `tests/test_results.py`
  - `tests/test_job_dependency.py`
- **URL**: https://github.com/rq/rq

## REAPER_MCP — mthines/reaper-mcp

- **Type**: github
- **Repo/Source**: mthines/reaper-mcp
- **Pinned version**: `4a01d1efe7b3b165e2354153445d515a101caf46`
- **License**: MIT
- **Copy policy**: Domain/workflow reference; re-model into typed Harness
- **Why**: 最接近 Audio Domain Harness 的真实早期实现：skills + knowledge + workflow + verify + lessons。
- **Risk**: 其 lesson → hard rule 的直接提升机制不够治理化；本项目必须经过 Cairn/dx + replay + review + shadow。
- **Read targets**:
  - `README.md`
  - `CLAUDE.md`
  - `knowledge/plugins/`
  - `knowledge/genres/`
  - `knowledge/workflows/`
  - `knowledge/reference/`
  - `knowledge/lessons/mixing/`
  - `skills/reaper-mixer/`
  - `skills/reaper-mastering/`
  - `skills/reaper-critique/`
- **URL**: https://github.com/mthines/reaper-mcp

## MUSIC_SKILLS — bitwize-music-studio/claude-ai-music-skills

- **Type**: github
- **Repo/Source**: bitwize-music-studio/claude-ai-music-skills
- **Pinned version**: `b1b11a67e8ce5dd07691b68cf736cff8e4c55c87`
- **License**: CC0-1.0
- **Copy policy**: Workflow/checklist reference; independently validate domain claims
- **Why**: 音乐生产 skill、quality gate、测试定义、mix/master workflow 的直接产品形态参考。
- **Risk**: 其中诸如固定 streaming loudness target 不能直接当跨平台标准；所有工程阈值必须绑定 Profile/Source。
- **Read targets**:
  - `reference/SKILL_INDEX.md`
  - `skills/mix-engineer/`
  - `skills/mastering-engineer/`
  - `skills/lyric-reviewer/`
  - `skills/test/test-definitions.md`
  - `reference/mastering/`
  - `README.md`
- **URL**: https://github.com/bitwize-music-studio/claude-ai-music-skills

## LIBROSA — librosa/librosa

- **Type**: github
- **Repo/Source**: librosa/librosa
- **Pinned version**: `f808bac0812469049fd8167c87f45813b7d57b32`
- **License**: ISC
- **Copy policy**: Audio analysis implementation/reference
- **Why**: 通用音乐/音频分析，适合 Measurement/Observation 层和测试数据参考。
- **Risk**: Feature measurement 不等于专业判断；不得从单一 feature 直接推导艺术结论。
- **Read targets**:
  - `librosa/feature/`
  - `librosa/onset.py`
  - `librosa/beat.py`
  - `librosa/core/`
  - `tests/`
- **URL**: https://github.com/librosa/librosa

## PYLOUDNORM — csteinmetz1/pyloudnorm

- **Type**: github
- **Repo/Source**: csteinmetz1/pyloudnorm
- **Pinned version**: `b8d67bfd3ce5deef872f688fcfa491a0ca69fddd`
- **License**: MIT
- **Copy policy**: Implementation/reference candidate
- **Why**: ITU-R BS.1770 loudness 与 LRA 的 Python 实现参考。
- **Risk**: 该项目版本说明基于 BS.1770-4 起步；生产规范必须以当前 BS.1770-5/Profile 为 truth，而非库 README。
- **Read targets**:
  - `pyloudnorm/meter.py`
  - `pyloudnorm/normalize.py`
  - `tests/`
- **URL**: https://github.com/csteinmetz1/pyloudnorm

## PEDALBOARD — spotify/pedalboard

- **Type**: github
- **Repo/Source**: spotify/pedalboard
- **Pinned version**: `master snapshot reviewed 2026-09-11`
- **License**: GPL-3.0
- **Copy policy**: DESIGN-ONLY / DO NOT COPY CODE into incompatible project
- **Why**: Audio effects chain、plugin hosting、参数和批处理的高质量设计参考。
- **Risk**: GPL-3.0；除非项目许可证策略明确兼容，否则只读设计，不复制实现代码。
- **Read targets**:
  - `pedalboard/`
  - `tests/`
  - `documentation/`
- **URL**: https://github.com/spotify/pedalboard

## ITU1770 — ITU-R BS.1770-5

- **Type**: standard
- **Repo/Source**: ITU
- **Pinned version**: `BS.1770-5 (11/2023), in force as verified 2026-09-11`
- **License**: standards/document terms; reference only
- **Copy policy**: Do not redistribute full standard; encode derived implementation facts with provenance
- **Why**: Loudness/true-peak measurement authority。
- **Risk**: 算法定义与 delivery target 不同；不要把测量标准当目标 Profile。
- **Read targets**:
  - `Algorithms to measure audio programme loudness and true-peak audio level`
- **URL**: https://www.itu.int/rec/R-REC-BS.1770

## EBUR128 — EBU R 128 v5.0

- **Type**: standard
- **Repo/Source**: EBU
- **Pinned version**: `Version 5.0, November 2023`
- **License**: EBU publication terms; reference only
- **Copy policy**: Reference and derived structured facts only
- **Why**: Broadcast loudness profile 与 programme loudness/LRA/true-peak descriptor 参考。
- **Risk**: 不能把 -23 LUFS 或其它 profile target 泛化成所有 streaming/music mastering 的统一目标。
- **Read targets**:
  - `Loudness normalisation and permitted maximum level of audio signals`
- **URL**: https://tech.ebu.ch/publications/r128

## COSMICPY — cosmicpython/code

- **Type**: github
- **Repo/Source**: cosmicpython/code
- **Pinned version**: `master snapshot reviewed 2026-09-11`
- **License**: NOASSERTION in GitHub metadata
- **Copy policy**: DESIGN-ONLY unless license independently cleared
- **Why**: Python Repository/UoW/Service Layer/Ports 的清晰架构参考。
- **Risk**: 许可证元数据未声明；只借鉴架构，不复制代码。
- **Read targets**:
  - `chapter_04_service_layer/`
  - `chapter_06_uow/`
  - `chapter_08_events_and_message_bus/`
  - `chapter_13_dependency_injection/`
- **URL**: https://github.com/cosmicpython/code
