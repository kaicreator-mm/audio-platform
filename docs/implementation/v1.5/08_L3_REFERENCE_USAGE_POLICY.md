# L3 Reference Usage Policy

## Task-level reading order

每个 Task 必须按以下顺序使用参考：

```text
1. Current project tests / existing contracts
2. External reference tests
3. Contract / interface
4. Core implementation
5. Failure / edge-case implementation
6. Examples / docs
```

## Reference Pack 不是“照抄列表”

执行模型必须在完成报告中写出：

- 实际读取了哪些参考文件；
- 借鉴了什么；
- 明确没有借鉴什么；
- 是否引入新依赖；
- License 是否允许代码复用；
- 如果只借鉴思想，必须写 `DESIGN-ONLY`。

## License Gate

### 可以作为实现参考
Apache-2.0 / MIT / ISC / BSD 类许可证，仍需遵守 attribution 和项目自身政策。

### 只读设计参考
- GPL-3.0（如 spotify/pedalboard）；
- NOASSERTION/不明确；
- 标准文档全文；
- 商业/限制性资料。

这些内容不得被低成本模型直接复制到源码。

## Domain Fact Gate

即使代码许可证允许，**领域事实也不能因为某个开源项目这么写就自动成为规范**。

例如：

```text
某项目写 -14 LUFS
≠
所有音乐发行必须 -14 LUFS
```

必须：

```text
Source
→ Cairn provenance
→ applicability
→ dx reasoning where needed
→ Harness Proposal
→ replay/review/shadow
```

## No Reference Creep

Task 只读该 Task 指定的最小 Reference Pack。不要把所有参考仓库都拉入 context。
