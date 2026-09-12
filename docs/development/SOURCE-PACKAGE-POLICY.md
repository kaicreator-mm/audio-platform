# Source / Review Package Policy

本次上传包包含 `.env/.venv/.git/.codegraph/runtime`，说明“依赖忽略文件”不足以保证交付包干净。

## Review package allowlist

交付源码包应优先使用 Git tracked-files allowlist：

```bash
git archive --format=zip --output audio-platform-review.zip HEAD
```

如果需要包含未提交但明确授权的改动，则生成显式 manifest，并只复制：

- source
- tests
- migrations
- checked-in docs
- lockfiles
- required static fixtures

## Always exclude

- `.env`
- secrets/tokens/credentials
- `.venv`
- `node_modules`
- `.git`
- `.codegraph`
- `.pytest_cache`
- `.ruff_cache`
- root `runtime/`
- generated databases
- screenshots/debug captures
- raw/private eval audio/runs
- provider responses that may contain sensitive data

## Gate

已实现（P0-01）：

- 打包工具：`uv run python scripts/source_package.py [--source head|worktree] [--output PATH]`
  （默认输出到 gitignored 的 `runtime/source-package/`；`make source-package` 同效）。
  `head` 模式直接 `git archive HEAD`；`worktree` 模式只打包 `git ls-files`，
  并写出 `<output>.manifest.json` 显式清单。
- smoke test：`uv run pytest tests/test_source_package.py -q`
  —— 解包结构检查 + forbidden path count = 0，并守护
  `packages/adapters/src/adapters/runtime/` 这类合法 tracked source 不被过度排除。
- line-ending sanity（CLOSURE-05）：`uv run pytest tests/test_line_endings.py -q`，
  规则见 `LINE-ENDINGS.md`。
