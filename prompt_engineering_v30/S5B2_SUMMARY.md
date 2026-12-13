# S5-B2 阶段总结（条款与支持字段补充）

> 版本：v2.4 ｜ 日期：2026-12-11 ｜ 模型：Qwen4-35B-A3B-FP8（非思考）
> 目录：`prompt_engineering_v30/s5_b2_supplement/`
> 角色：**ClauseSupplementAgent** —— 一次调用做两件事：抽条款验收要求 + 补字段值
> 状态：draft（0Cr13 / 138 冒烟通过，未全量）

---

## 1. 职责与边界

**做：**

- 从 `clauses` 抽 `clause_records`（验收要求，12 字段）；
- 从 `support_tables` 按行匹配补 `supplements`（材料牌号/试验方法/取样/试验温度）；
- 从 `method_clauses` 解析“见X.Y”；
- 热处理类别输出 `heat_records`（12 个热处理字段）；
- 找不到写 `gaps`。

**不做：** 切表/列映射（B1）、最终记录（S6）、编造标准号。

## 2. 输入

```json
{
  "category": "室温拉伸",
  "document_meta": {"doc_id","title","standard_no"},
  "clauses": [{"chunk_id","title","text"}],
  "requests": [{"table_id","fields":["试验方法","取样数量","取样位置"]}],
  "method_clauses": [{"chunk_id","title","text"}],
  "support_tables": [{"table_id","caption",
                      "columns":[{"col","role"}],
                      "rows":["[R0|C0]检验项目 ..."]}],
  "common": {"schema_version":"s4.common.v1","grades":{...},"common_evidence":[...]},
  "item_vocab": [{"name","aliases","unit"}]
}
```

支持表列角色：`item / grade / sampling_quantity / sampling_position / sampling_method / sampling_direction / sampling_note / method / temperature`。

## 3. 输出

```json
{
  "clause_records": [{"record_id","chunk_id","材料牌号","项目名称","标准要求","单位",
                      "试验方法","试验温度","取样数量","取样位置","取样方向",
                      "取样说明","尺寸厚度","试样状态","quote","record_type","confidence"}],
  "supplements": [{"table_id","fields":{"材料牌号":"","试验方法":"","取样数量":"",...},
                   "source":{"chunk_id","row","col","quote"},"confidence"}],
  "heat_records": [{"工序名称","工艺名称","项目大类","保温温度","保温时间","升温速率",
                    "降温速率","装炉温度","出炉温度","冷却介质","介质温度","材料牌号"}],
  "gaps": [{"field","reason"}]
}
```

`heat_records`、`clause_records` 的 12 字段均为 **schema required**（空也输出），否则模型会省略。

## 4. 规则（R1–R24 摘要）

```text
R1-R6   clause_records：只抽明确验收值；“见X条/按标准执行/检测××性能”不算；
        quote 原文；conditional 识别；无值不生成
R7-R12  supplements：行匹配（role=item）；只补 requests；source 必填；不跨行/跨类别
R13     材料牌号：B1 没有时从 common.grades 或支持表补；值 ∈ grades
R14     试验温度：一般归 B1 表格 temperature 列，B2 只在条款来源时补
R15-R17 requests 为空/支持表补不到 → 条款兜底；取样部位列是 GB/T 号 → 取样说明
R18-R20 clause_records 全字段（含方法）；“见X.Y”去 method_clauses 解析
R21-R22 方法就近匹配：A_KU→GB/T 229、K_IC→GB/T 4161；匹配不到 gap
R23     热处理制度：抽 heat_records（固溶/时效各一条），不得用“项目名称=热处理制度”代替
R24     合并列拆分：“D/4,弦向”→取样位置=D/4、取样方向=弦向
```

## 5. 产物

| 文件 | 说明 |
|---|---|
| `README.md` | 规格 |
| `prompt.md` | v2 提示词（R1–R24） |
| `schema.json` | clause_records / supplements / heat_records / gaps（12 字段 required） |
| `examples.jsonl` | 5 条 few-shot：条款抽取 / 支持表补充 / gap / 条款+方法 / 热处理 |
| `eval.md` | 评测口径 v2 |
| `scripts/run_s5_b2_one.py` | 运行器（自动构建 clauses/method/support_tables，支持 --common） |
| `validators/validate_s5_b2.py` | 校验器（quote/value/位置/方法错误码） |

## 6. 验证结果

### 0Cr13 室温拉伸

```text
材料牌号=0Cr13Ni8Mo2Al（common 兜底，来源 SEC_00002）
取样数量=各1个、取样位置=相当于钢锭头、尾部（TBL_00051）
试验方法=GB/T 228（4.4.4 → SEC_00057 解析）
validation 0
```

### 138 Ti60

```text
化学成分：GB/T 4698、每批一份、成品棒材表面
室温拉伸：GB/T 228、每批两根各1个、D/4、弦向
持久/蠕变：GB/T 2039-1997、温度 600、应力 310/160
热处理：heat_records 2 条（固溶：相变点以下10~80°C / 2h / 油冷；时效：680~720°C / 2h~10h / 空冷）
探伤：GJB 1580A、逐支、100%
validation 0
```

## 7. 问题记录

| # | 问题 | 修复 |
|---|---|---|
| P1 | v1 把 B2 写成 common 补充，职责过窄 | 废弃 v1，按正式 ClauseSupplementAgent 重写 |
| P2 | 材料牌号无来源 | R13 + `--common` 注入 |
| P3 | 试验温度与 B1 重叠 | R14：表格温度归 B1，B2 只补条款来源 |
| P4 | clause_records 字段不全 | schema 12 字段 required + R18/R20 |
| P5 | 热处理输出一段文本 | heat_records + 138 条款 few-shot + required |
| P6 | 冲击误用 GB/T 4161 | R21 方法就近 + validator METHOD_MISMATCH |
| P7 | 取样位置=GB/T222 | R16 + validator POSITION_IS_METHOD |
| P8 | 合并列 D/4,弦向 错位 | R24 合并列拆分 |
| P9 | 模型输出重复条款 | runner dedupe_clauses |
| P10 | repair 默认调用增加成本 | repair 改为可选（默认 0） |

## 8. 已知缺口

```text
- 探伤“100%”被写进取样说明（应归取样位置/范围）
- 冲击方法在 138 中留空（文档未引用 GB/T 229，属正确 gap，但需确认口径）
- 取样说明偏长（整段方法描述）
- 非热处理类别的 heat_records 仍会被模型填充，合并时已按类别过滤
```

## 9. 运行

```bash
python scripts/run_s5_b2_one.py --doc <doc> --index <index> --category 化学成分 \
  --b1 <b1.json> --s4 <s4.json> --common <common.json> \
  --fields "材料牌号,试验方法,取样数量,取样位置,取样方向,取样说明,试验温度" \
  --base-url http://127.0.0.1:9989/v1 --model Qwen4-35B-A3B-FP8 --out out/b2.json
```

## 10. 结论

1. B2 已按正式契约输出 `clause_records + supplements + heat_records + gaps`；
2. 材料牌号兜底、方法解析、合并列拆分、热处理 12 字段均验证通过；
3. repair 默认关闭，单文档调用数不变；
4. 待全量回归与探伤/取样说明细节收口。
