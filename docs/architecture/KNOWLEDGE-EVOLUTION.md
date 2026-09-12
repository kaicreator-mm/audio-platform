# Cairn + dx-service Knowledge Evolution

## 分工

### Cairn

负责：

- Knowledge Source
- Assertion
- Relation
- Provenance
- Version
- Evidence
- knowledge lifecycle

### dx-service

负责：

- conflict reasoning
- applicability refinement
- generalized pattern
- exception analysis
- candidate decision model
- candidate rule / harness revision proposal

### Audio Platform

负责：

- Domain Harness contract
- compile/resolve
- replay
- human review
- shadow
- promotion
- execution evidence

## 正确闭环

```text
real AudioOperation
   ↓
Evidence / Human Override / Validation
   ↓
Cairn
   ↓
versioned knowledge
   ↓
dx-service
   ↓
HarnessProposal
   ↓
compile
   ↓
impact replay
   ↓
human rule review
   ↓
shadow
   ↓
ACTIVE alias
   ↓
new AudioOperation
```

## 硬边界

禁止：

```text
Cairn → direct ACTIVE mutation
dx-service → direct ACTIVE mutation
one repeated lesson → automatic hard rule
runtime operation → synchronous required Cairn/dx call
```

Cairn/dx 暂时不可用时，本地最后一个 ACTIVE Harness 仍应正常工作。
