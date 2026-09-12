# Hidden Validation Policy

Hidden Validation Pack 必须与 implementation repository 分离。

## 为什么

如果低成本实现模型能看到所有隐藏 case，它可能针对测试题目写实现，而不是满足产品/架构不变量。

## 公开仓库可以知道

- 会验证 immutable snapshot；
- 会验证 alias race；
- 会验证 Rule/Form security；
- 会验证 replay/shadow non-mutation；
- 会验证 governance bypass；
- 会验证 external-service outage isolation；
- 会验证 Pattern/Rule separation；
- 会验证 creative anti-homogenization。

## 公开仓库不能包含

- hidden case IDs
- exact adversarial payload
- exact expected assertions
- hidden adapter implementation
- hidden fixture corpus

Phase closeout 时由 Strong Model / independent validator 在仓库外运行。
