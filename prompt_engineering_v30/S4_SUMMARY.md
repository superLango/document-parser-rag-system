# S4 阶段总结（类别取证）

> 版本：v1.1 ｜ 日期：2026-12-11 ｜ 模型：Qwen4-35B-A3B-FP8（非思考，128K）
> 目录：`prompt_engineering_v30/s4_evidence/`
> 状态：**暂停在当前版本**（冒烟通过，未做批量/评测）

---

## 1. 阶段定位与边界

**S4 做什么：** 给定文档全文 + 一个类别（来自 S3），选出该类别证据，绑定 12 字段的原文出处，记录跨标准委托与缺口。

**S4 不做什么：** 不做表计划（S5-B1）、不补公共证据（S5-B2）、不改写原文。

**输入：**

```json
{
  "doc_meta": {"doc_id","title","standard_no","scope"},
  "category": {"name","aliases","items","units","cues","excludes"},
  "s3": {"evidence":[chunk_id], "cross_standard":[...]},   // 可选先验
  "chunks": [{"chunk_id","type","title","section_path","text","html"}]
}
```

**输出：**

```json
{
  "category": "...",
  "status": "ok | not_found",
  "evidence": [{"chunk_id","kind","role","items","used_for_fields","quote"}],
  "field_evidence": {"字段": [{"chunk_id","quote"}]},
  "cross_standard": [{"chunk_id","quote","standard"}],
  "gaps": [...],
  "checks": {"quote_in_source","cs_in_evidence","refs_in_chunks","no_fabricated_values"}
}
```

---

## 2. 最终产物清单

| 文件 | 作用 |
|---|---|
| `s4_evidence/README.md` | 规格：输入输出、R1–R11、选择顺序、跨标准口径、校验 |
| `s4_evidence/prompt.md` | prompt 正文（任务/输入/选择顺序/evidence/field_evidence/cross_standard/边界案例/自检） |
| `s4_evidence/schema.json` | 输出 JSON Schema（含 checks） |
| `s4_evidence/examples.jsonl` | 3 条真实 few-shot（简单表 / field_evidence 越界 / 跨标准委托） |
| `scripts/build_s4_examples.py` | 从冻结训练数据生成 few-shot |
| `scripts/run_s4_one.py` | 单 (文档, 类别) 运行器：结构化输出 + clean_pred + repair + 校验 |
| `validators/validate.py --stage s4` | 确定性校验 |
| `registry.yaml` | s4 → v1.1 / draft |

---

## 3. Prompt 设计要点

### 3.1 规则（R1–R11）

```text
R1  只从输入 chunks 选；chunk_id 必须存在
R2  数据表/续表/附录表必选；方法/取样/检验条款作 supplement
R3  跨类别数据表不进 evidence，但 field_evidence 可直接指向（refs ⊆ chunks）
R4  引用条款自带参数时 role=data，不因引用外部标准降级
R5  quote ≤120 字，原文子串；用可见文本，不带 <eq>、&quot; 等标记
R6  field_evidence 只写文档实际给出证据的字段；没有的进 gaps
R7  cross_standard 仅当「无本地标准要求 + 明确按/应符合 XXX」；chunk 必须在 evidence 内
R8  status=ok ⇒ evidence 非空；status=not_found ⇒ evidence=[]
R9  证据不足写 gaps，不编造数值/单位/牌号
R10 只输出 JSON；items 优先用 category.items 的规范名
R11 供应状态/交货状态中的热处理状态（退火/正火/固溶+时效/淬火+回火）算热处理制度证据（supplement），即使只在图框/标题栏
```

### 3.2 选择顺序

```text
1. 先找本类别数据表（表标题/表头命中 category.cues / items）
2. 再看表附近条款（续表说明/试样状态/取样方向/试验温度/试验方法）
3. 材料牌号/标准号来源放 field_evidence
4. 跨类别表只用于字段证据
5. 最后检查 gaps（应有而缺的字段）
```

### 3.3 few-shot（3 条，来自冻结 S4 训练数据）

| 示例 | 来源 | 教什么 |
|---|---|---|
| 简单表 | 0EA.640.0615--C : 低温冲击 | 2 块 evidence、字段绑定 |
| field_evidence 越界 | 0Cr13Ni8Mo2Al : 夏比冲击 | 试样状态 ref 指向 evidence 外的块（SEC_00019） |
| 跨标准 | 12_11AZ04101… : 热处理制度 | `11-CL-050B` 委托 + chunk 在 evidence 内 |

---

## 4. 工程链路

```text
vLLM（Qwen4 FP8，128K，8 并发，FP8 KV）
  → structured_outputs（schema 约束解码）
  → clean_pred（去 HTML/LaTeX 标记、HTML 实体、压缩空白）
  → validator 校验（chunk 存在、quote 子串、role/kind、字段、cs⊆evidence、refs⊆chunks、status 一致）
  → 失败一次 repair（带错误清单）
  → 保存 pred / validation / usage
```

---

## 5. 冒烟结果

### 5.1 0Cr13Ni8Mo2Al / 室温拉伸（基线）

```text
耗时 72.9s（含 1 次 repair，2 个 quote 错误）
prompt 23,011 token / completion 1,012
evidence 5：TBL_00016(data) + SEC_00015/SEC_00057/TBL_00051/SEC_00019(supplement)
字段 10/12；gaps 尺寸厚度、取样说明；校验 0
```

### 5.2 三个类型冒烟（验证正确性）

| 用例 | 结果 | evidence（对 silver） | 字段 | 跨标准 | 校验 | 耗时 |
|---|---|---|---|---|---|---|
| 热处理制度（12_11AZ…） | ok | 3/4 重叠（TBL_00084、SEC_00083、SEC_00068） | 4 | **11-CL-050B ✓** | 0 | 25.9s |
| 化学成分（0Cr13） | ok | 5/6 重叠（SEC_00008 替代 SEC_00002） | 7/7 一致 | [] ✓ | 0 | 28.2s |
| 低温冲击（0EA.640.0705--D） | ok | **5/5 全中** | 10（superset） | []（silver 的 GB/T 229 是方法引用，严格口径不记）✓ | 0 | 40.0s |

**核对结论：**

- 热处理：跨标准条目与 silver 一致（11-CL-050B），evidence 覆盖 3/4；gaps 正确列出缺失的工艺参数；
- 化学成分：字段完全一致，evidence 差异只是补充块选择不同；
- 低温冲击：evidence 全中，字段是 silver 的超集（多了取样位置/取样说明，属补充）；
- 三个用例均无编造、无越界引用。

---

## 6. 问题记录（现象 → 根因 → 修复）

### P1 quote 带 HTML/LaTeX 标记，校验失败

- 现象：模型引用表头时输出 `<eq>\delta</eq>5%`、`<eq>\psi</eq> %`，`QUOTE_NOT_FOUND`。
- 根因：表格 HTML 里是 `<eq>` 包裹的公式，模型原样抄了标签；校验器只对 chunk 去标签，没对 quote 去标签。
- 修复：
  1. `run_s4_one.py` 增加 `clean_pred()`：去标签、HTML 实体、压缩空白；
  2. `validate.norm()` 先去标签再比对；
  3. prompt 增加 R5 补充：quote 用可见文本，不带 `<eq>`、`&quot;`。
- 结果：repair 一次后通过。

### P2 “供应状态：退火”未被当作热处理制度证据

- 现象：12_11AZ… 首次跑 `status=not_found`、evidence 空，但 silver 认为有热处理制度（含 11-CL-050B 委托）。
- 根因：该文档的热处理信息只在图框/图纸说明里（“供应状态 退火”+“锻件技术条件 11-CL-050B”），没有工艺参数；模型认为无证据。
- 修复：
  1. cues 增加 **退火、供应状态**；
  2. 新增 **R11**：供应状态/交货状态中的热处理状态算热处理制度证据（supplement），即使只在图框/标题栏；
  3. 边界案例增加对应行。
- 结果：重跑 status=ok，跨标准 11-CL-050B 正确，evidence 3/4。

### P3 silver 的 cross_standard 含方法引用

- 现象：低温冲击 silver 记了 `GB/T 229`，模型输出 `[]`。
- 根因：silver 把“试验方法标准”也记成跨标准；我们的严格口径只记“验收要求委托”。
- 判定：**模型正确**，silver 需要修正；验证时不能把这类算成漏。
- 处理：S4/S3 规则保持严格口径；评测时对 silver 的 cross_standard 做二次过滤。

### P4 silver 的 evidence 有噪声

- 现象：化学成分 silver 有 `SEC_00002`（标题/范围），模型选了 `SEC_00008`；热处理 silver 有 `SEC_00040`（试制描述），模型没选。
- 根因：silver 是模型产出 + 部分复核，补充块选择不稳定。
- 处理：evidence 重叠率作为参考指标，不追求 100%；关键看数据表（role=data）是否命中。

### P5 not_found 时仍输出 field_evidence

- 现象：热处理首次跑 `status=not_found`，但 `field_evidence` 里有材料牌号/试样状态。
- 根因：规则只约束了 evidence，没有约束 field_evidence 与 status 的关系。
- 待修（未落地）：`status=not_found ⇒ field_evidence={} 且 gaps=全部 12 字段`；或在 prompt 中明确。

### P6 prompt 体积与延迟

```text
0Cr13 室温拉伸: prompt 23,011 token / 72.9s（含 repair）
热处理:        prompt 27,918 token / 25.9s
化学成分:      prompt ~? / 28.2s
低温冲击:      prompt ~? / 40.0s
```

- 3 条 few-shot + 全文导致 prompt 23–28k；大文档（>50k）会更慢；
- 大文档建议开 prefix cache（同文档多类别复用），并考虑按类别裁剪 few-shot。

### P7 热处理制度没有项目词表

- `category_items.json` 中热处理制度 items 为空（派克项目表无对应项），靠 cues + 12 字段规则工作；
- 当前冒烟可用；后续若要做字段级校验，需要人工补该类的项目清单。

---

## 7. 验证方法（本次采用）

1. **格式校验**：`validators/validate.py --stage s4`（chunk/quote/枚举/字段/cs⊆evidence/refs⊆chunks/status 一致）；
2. **对 silver 的重叠**：evidence 集合重叠率、字段 key 一致率、cross_standard 标准号比对；
3. **人工语义核对**：数据表是否 role=data、跨标准是否真实委托、gaps 是否合理；
4. **反例检查**：方法引用不算跨标准；no_fabricated_values 必须为 true。

---

## 8. 已知缺口与下一步

| 缺口 | 说明 |
|---|---|
| not_found 与 field_evidence 一致性 | P5，未修 |
| 批量验证 | 仅 4 个用例，未做 10 份 × 多类别 |
| cross_standard 精确率 | 未系统统计；silver 含方法引用，需过滤后比较 |
| 大文档延迟 | 未压测 50k+ prompt |
| 热处理制度 items | 空，靠 cues |

**下一步建议：**

```text
1. 修 P5（not_found ⇒ field_evidence 空、gaps 全字段）
2. 10 份文档 × 3–5 类别小批量，统计 evidence 重叠/字段完整度/耗时
3. 通过后进入 S5-B1（表计划）
```

---

## 9. 结论

1. S4 的输入/输出契约、规则、few-shot、运行器、校验器已成型，4 个冒烟用例全部通过（校验 0、无编造）；
2. 发现并修复了两个真实规则缺口：quote 标记清洗、供应状态/退火计入热处理制度；
3. silver 的 cross_standard/evidence 噪声已确认，验证时按“参考而非真值”处理；
4. 当前版本 **v1.1 draft**，暂停在冒烟通过状态，待批量验证后冻结。
