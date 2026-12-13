# S5-B2 评测口径（v2）

> 对象：ClauseSupplementAgent 输出（`clause_records` / `supplements` / `gaps`）。

## 1. 指标

| 指标 | 定义 | 门槛 |
|---|---|---|
| clause 准确率 | 项目名称、标准要求、record_type 均正确 | ≥0.95 |
| supplement 准确率 | 字段值正确 + 行匹配正确 | ≥0.95 |
| 来源合法率 | quote 原文、value ⊆ source | 100% |
| 补错率 | 跨行 / 跨类别 / 编造 | 0 |
| gap 召回 | 该补未补的字段是否进 gaps | ≥95% |
| conditional 误判率 | conditional 被标成 requirement | ≤2% |

## 2. 分层

```text
L1 clause_records：明确验收值（数值/范围/≤≥）
L2 clause_records：conditional（当…时/需方要求时）
L3 supplements：取样数量/位置/方向/说明（支持表行匹配）
L4 supplements：试验方法（method 列 + “见X.Y”解析）
L5 gaps：找不到/无列/无明确值
```

## 3. 校验规则（validator）

```text
clause_records：chunk 存在、quote 子串、record_id 格式、标准要求非“见/按…执行”
supplements：chunk 存在、quote 子串、fields 键 ∈ 6 类、value ⊆ source（空白归一）
gaps：field/reason 非空
```

## 4. 失败处理

| 现象 | 处理 |
|---|---|
| quote 不在原文 | 丢弃该条，记 gap |
| value 不在 source | 丢弃该字段，记 gap |
| sampling_method 被当试验方法 | 规则 R8 + few-shot 反例 |
| “见8.2”未解析 | 进 gaps，不拿相邻列代替 |
| 跨行取值 | 行匹配失败 → gap |

## 5. few-shot 覆盖

```text
0Cr13:条款抽取       → clause_record（≤363 HB）
0Cr13:支持表补充     → 取样数量/位置 + 见 4.4.4 → GB/T 228
0Cr13:gap            → 支持表无方向列
```
