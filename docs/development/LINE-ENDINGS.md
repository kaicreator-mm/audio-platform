# Line-ending Policy

来源：P0-01 / PRD-v1.5.0 CLOSURE-05。Windows CRLF 漂移曾把大量未修改文件伪装成
"modified"，污染 release/audit diff（见 `docs/implementation/v1.5/SOURCE_CODE_AUDIT_2026-09-12.md`）。

## 规则

- `.gitattributes` 固定：所有 text 文件在 index 与 worktree 一律 LF
  （`* text=auto eol=lf`）。
- `*.sh` 强制 LF（CRLF 会让 shell 脚本直接失效）。
- 常见二进制后缀标记 `-text`，永不转换。
- 编辑器按 LF 保存文本文件；不要依赖 `core.autocrlf` 的本机差异。
- **不做** repo-wide renormalize 提交（会把无关改动卷进一次 commit）；
  个别文件确需修复时单独处理并说明。

## 诊断

```bash
git ls-files --eol                 # 每个 tracked 文件的 index/worktree EOL
git diff --ignore-space-at-eol     # 忽略 EOL 查看真实语义差异
```

## Gate

`uv run pytest tests/test_line_endings.py -q` 保证：

- index 中不存在 CRLF/mixed text blob；
- 当前 working tree 的 apparent diff 不允许是纯 EOL 噪声
  （`git diff` 与 `git diff --ignore-space-at-eol` 的文件集合之差必须为空）。
