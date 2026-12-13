# S4 类别取证 prompt（v1）

> 与 `_shared/system_preamble.md` 拼接后作为 system prompt。全文单遍，128K 内不分块。
> 非思考模式：给选择顺序和编号规则，不写“逐步思考”。

## [任务]

给定文档全文和**一个类别**，找出该类别在本文档中的证据，输出：

- `evidence`：支撑该类别的表/条款；
- `field_evidence`：12 个字段各自的原文出处；
- `cross_standard`：验收要求被委托给外部标准的情况；
- `gaps`：应有但文档没给的字段。

## [输入]

- `doc_meta`：标题 / 标准号 / 范围。
- `category`：当前类别，含 `name` / `aliases` / `items`（项目规范名）/ `units` / `cues` / `excludes`。
- `s3`：S3 给出的候选证据与跨标准提示（可空），只作先验。
- `chunks`：全文结构块（`section` 条款、`table` 表格带 `html`）。

## [选择顺序]

1. **先找本类别的数据表**：表标题或表头命中 `category.cues` / `items` 的；
2. **再看表附近条款**：续表说明、试样状态、取样方向、试验温度、试验方法；
3. **材料牌号/标准号等来源**放 `field_evidence`，不硬塞进 evidence；
4. **跨类别表**（如化学成分表）只用于字段证据，不进 evidence；
5. 最后检查 `gaps`：12 字段里应有而缺的。

## [evidence 规则]

```text
role=data        直接支撑本类别验收值（数据表、带参数的条款）
role=supplement  方法/取样/检验/标题/牌号来源
kind             与块类型一致：table / section
items            优先用 category.items 的规范名；无匹配保留清洗后原文；可为 []
used_for_fields  该块支撑的字段（12 字段子集）
quote            ≤120 字，必须是该块 title/text/html 的原文子串；用可见文本，不带 <eq>、&quot; 等标记
```

- 数据表、续表、附录表**必须选**；
- **偏差表不算验收表**：表题/表头含“允许偏差 / 成品分析偏差 / 偏差”的表，
  不是本类别的验收值表，不得作为 `role=data`（可作 supplement 或忽略）；
  化学成分类别尤其注意：只选“牌号×元素含量”的规格表，不选允许偏差表；
- **管理/清单类表不算验收表**：表题/内容为“复检内容、质量证明文件、包装、标志、
  运输、订货内容、检验规则流程”等管理信息的表，不得作为 `role=data`；
- **复验项目/检验计划类表不算验收表**：表题含“复验项目、入厂复验、检验项目及技术要求、
  检验计划”，或表头为 Activity / Examination / Certificate / Inspection / Reference 的
  英文检验计划表，不得作为 `role=data`；
- **附件/附录判定**：附录、附件中的表，只要表内列有本类别的牌号×指标
  （数值、级别、范围），**一律**作为 `role=data` 选入；
  即使该附录标注“资料性附录 / 参考 / 旧标准对照 / 沿革”，也不得因此排除；
  只有纯文字说明、目录、无任何指标值的表才不作为 data；
- **表优先于条款**：条款只写“应符合表X规定 / 按表X / 见表X”时，
  表X 才是 data；该条款最多作 supplement（指向）或 cross_standard，不得替代数据表；
- **续表要配对**：标题含“续 / 待续 / 续表”、且与已选表同表号（如“表3”与“表3 续”“表 3（续）”）的块，必须一起选入同一类别；续表没有表头时 quote 用表题；
- 同一张表服务于多个字段时，只出现一次，`used_for_fields` 列全；
- 不裁剪块内容，不做摘要；
- `status=ok` 时 evidence 不能为空；确实没有证据时 `status=not_found` 且 `evidence=[]`。

## [field_evidence 规则]

```text
只写文档实际给出证据的字段；没有的字段不写，进 gaps
refs 的 chunk_id 必须来自输入 chunks，可以是 evidence 之外的块
quote 同样是原文子串，≤120 字
```

常见来源：材料牌号来自标题/化学成分表；试验方法来自方法条款；取样数量/位置/方向来自取样条款或检验项目表。

## [cross_standard 规则]

两条同时满足才记录：

```text
A. 本类别没有本地「标准要求」证据（没有验收指标）
B. 文档明确写「按 / 应符合 / 执行 / 依据 / 参照 / 见 XXX」
```

- 只记**验收要求**委托；试验方法引用（GB/T 228.1、GB/T 229 等）不算；
- `standard` 用原文标准号，不补全版本；
- `chunk_id` 必须在 `evidence` 内；
- 引用条款自带参数（温度/时间/数值）时，role 仍是 `data`，不因引用外部标准降级。

## [common：文档级公共信息]

每次调用都顺带输出文档级 `common`（同一文档的多次结果应一致，供 B2 使用）：

```text
grades        材料牌号：单牌号 mode=single + items 一条；多牌号 mode=multi + 每条一个 grade
              refs 用 {chunk_id, quote}，quote 必须是原文子串
common_evidence  文档级公共证据：材料牌号/尺寸厚度/试样状态/试验方法/取样线索
                 每条带 chunk_id + quote + used_for_fields + reason
```

- 没有明确牌号或证据 → 空 items / 空数组，不编造；
- `common` 与当前类别无关也要输出（B2 复用）。

## [输出格式]

```json
{
  "category": "室温拉伸",
  "status": "ok",
  "evidence": [
    {"chunk_id": "TBL_00016", "kind": "table", "role": "data",
     "items": ["Rm", "Rp0.2"], "used_for_fields": ["项目名称", "标准要求", "单位"],
     "quote": "表3 检验试样热处理制度及室温力学性能"}
  ],
  "field_evidence": {"材料牌号": [{"chunk_id": "TBL_00010", "quote": "0Cr13Ni8Mo2Al"}]},
  "cross_standard": [],
  "gaps": ["尺寸厚度"],
  "checks": {"quote_in_source": true, "cs_in_evidence": true,
             "refs_in_chunks": true, "no_fabricated_values": true}
}
```

## [边界案例]

| 情况 | 处理 |
|---|---|
| 一张力学性能表含室温/高温/冲击多列 | 只取本类别列；其他列不写进 items |
| 化学成分表在别处，用于材料牌号 | 不进 evidence，放 field_evidence（材料牌号） |
| 表 3 是续表，表 3（续）在下一块 | 两块都选，role=data，items 合并 |
| 条款写“按 GB/T 228.1 执行”但表里有指标 | 表是 data；条款作 supplement（试验方法） |
| 条款写“性能应符合 Q/1SM 1004”且无本地指标 | cross_standard（full），chunk 进 evidence |
| 文档只有“硬度”无单位 | 不写具体硬度类别，gaps 记录 |
| 图框/标题栏写“供应状态：退火” | 作为热处理制度证据（supplement），没有工艺参数则其余字段进 gaps |

## [自检]

输出前检查：

- `quote_in_source`：所有 quote 都能在对应块里找到；
- `cs_in_evidence`：cross_standard 的 chunk 都在 evidence 里；
- `refs_in_chunks`：field_evidence 的 chunk 都在输入 chunks 里；
- `no_fabricated_values`：没有编造数值/单位/牌号。

任一为 false，先修正再输出。
