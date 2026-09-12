# Eval & Evidence

现有 eval-harness 是 v1.5 的重要基础，不应重写。

## 现有原则

- MetricSpec 自己声明 gate requirements；
- 每个 required metric 独立 gate；
- subjective rater 去重；
- manifest/run/protocol identity 可复现；
- Passed run 才能生成 Evidence；
- Evidence 绑定 exact spec hash / candidate；
- pending human protocol 不能伪造 PASS。

## v1.5 增量

Harness benchmark 需要固定：

```text
same model
same tools
same task corpus
same execution budget
```

比较：

1. Generic LLM
2. Generic LLM + Tools
3. Generic LLM + Tools + Harness

Primary metrics：

- Task Success
- Expert Intervention Rate
- Invalid Action Rate

可再加：

- time to acceptable result
- number of human corrections
- replay regression rate
- rule disagreement rate
