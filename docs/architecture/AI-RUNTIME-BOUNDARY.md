# AI Runtime Boundary

## Audio Platform owns

- music/audio Goal
- Audio Context
- Domain Harness
- domain constraints
- FormSpec
- tool capability allowlist
- human gate
- domain validation
- Evidence
- domain replay/shadow

## AI Runtime owns

- model/provider selection
- weak/strong model assignment
- critic/judge
- multi-model review
- consensus
- escalation
- generic structured AI Operation execution

## Request boundary

Audio Platform 向 AI Runtime 提交：

```text
Goal
AudioContext
PinnedHarnessSnapshot
AllowedCapabilities
EvidenceRefs
OutputSchema
```

AI Runtime 返回结构化结果与 operation/trace identity。

## 禁止重复建设

Audio Platform 不再新增：

- provider SDK routing layer
- weak/strong mapping
- generic fallback matrix
- generic critic/judge/consensus

如果当前源码没有真实 AI Runtime contract：

`Port + Fake Adapter + Contract Test`

不要猜 URL、字段或认证方式。
