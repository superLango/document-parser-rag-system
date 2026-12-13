# B1 表格识别能力建设：语料分析与提示词工程落地方案

> 版本：v1 ｜ 日期：2026-12-12
> 语料：DGX01 `~/.mineru/doclib/parsed`（2,464 份文档，MinerU advanced + flash 两级缓存）
> 目标：用真实表格语料完善 B1 的表结构识别；用“规则包 + 示例库 + 确定性路由”管理提示词，避免污染与选错

---

## 1. 语料盘点（实测）

```text
文档数:              2,464（unique sha）
含表格文档:            855
表格总数:            8,335
去重后唯一 HTML:      6,689（约 20% 是模板复用）
tier:                advanced 5,722 / flash 2,613
```

### 1.1 表格类型分布（按表题/表头关键词）

| 类型 | 数量 | 占比 |
|---|---:|---:|
| other（未归类） | 5,035 | 60.4% |
| 化学成分 chem | 1,009 | 12.1% |
| 力学性能 mech | 873 | 10.5% |
| 热处理 heat | 620 | 7.4% |
| 尺寸 dim | 362 | 4.3% |
| 检验项目 inspect | 327 | 3.9% |
| 显微组织 micro | 78 | 0.9% |
| 无损 ndt | 31 | 0.4% |

> other 中抽样发现大量**非数据表**：修订记录、会签/审批、NCR 清单、版本历史、封面信息。
> 这类表应在 B1 候选阶段直接过滤（不应进入表计划）。

### 1.2 结构形态分布

| 形态 | 数量 | 占比 | 说明 |
|---|---:|---:|---|
| normal | 4,464 | 53.6% | 单层/双层表头普通表 |
| side_by_side | 2,451 | 29.4% | 存在 colspan≥3 的分组表头（多牌号/多条件并列） |
| long | 806 | 9.7% | 行多列少（清单/记录类） |
| record | 566 | 6.8% | 单数据行、列多（化学成分转置表） |
| wide | 48 | 0.6% | 列数 ≥25 |

### 1.3 结构复杂度

```text
合并表头（colspan>1）: 41.7%
多行表头（≥2 行）:     88.0%
含范围值（a~b）:       43.0%
行数: 中位 5，P90 18，最大 74
列数: 中位 5，P90 10，最大 192
重复模板: 单个模板最高复用 53 次（同一标准表格跨文档复用）
```

### 1.4 对 B1 的直接含义

1. **多行表头是常态**（88%），当前“header_map 逐列转写”方向正确，但需要按形态给出不同的展开策略；
2. **分组表头占 29%**，是“并列子表/双栏”误判的主要来源，必须有显式规则包；
3. **转置表（record）6.8%**，化学成分常见，S6 已支持；
4. **模板复用 20%**，示例库可以按模板去重，避免同类示例反复占 prompt；
5. **other 60% 里混有非数据表**，需要“可用性过滤”，否则 B1 会被修订记录类表干扰。

---

## 2. 分类体系（type × structure）

### 2.1 语义类型（type）

```text
chem      化学成分（元素×数值 / 牌号×元素）
mech      力学性能（拉伸/冲击/硬度/断裂/持久/蠕变）
heat      热处理制度（工序/温度/时间/冷却）
inspect   检验项目（项目/取样/方法/验收）
dim       尺寸规格（外径/壁厚/公差）
ndt       无损检测（超声/磁粉/射线）
micro     显微组织（晶粒度/夹杂/低倍/高倍）
meta      非数据表（修订记录/会签/封面）→ 过滤
```

### 2.2 结构形态（structure）

```text
grade_wide     行=牌号，列=属性（化学成分/力学性能最常见）
record         单数据行、列=项目（化学成分转置）
matrix         行=项目，列=条件（温度/状态/方向）
side_by_side   两段以上分组表头并列（双栏/多牌号）
multi_header   ≥2 行表头 + rowspan/colspan（多数表）
long_list      行多列少的清单
rotated        表头在首列（竖排）
nested         表体内部还有合并单元格
```

### 2.3 签名（signature）

每张表在运行时计算一个确定性签名，用于路由与示例检索：

```json
{"type":"chem","structure":"record",
 "n_rows":2,"n_cols":11,"header_rows":2,
 "max_colspan":1,"max_rowspan":1,
 "has_range":true,"has_leq":true,
 "caption_kw":["化学成分"]}
```

签名**只由 table_ir 与表题计算**，不调用模型。

---

## 3. 管理方案：规则包 + 示例库 + 确定性路由

### 3.1 目录结构

```text
s5_b1_tableplan/
  rules/
    chem.record.yaml
    chem.grade_wide.yaml
    mech.grade_wide.yaml
    mech.side_by_side.yaml
    heat.process_matrix.yaml
    inspect.item_table.yaml
    dim.spec_table.yaml
    _common.yaml              # 通用：表头展开、操作符、单位、空值
  examples_bank/
    chem.record/*.jsonl       # 每条带 type/structure/signature/why
    chem.grade_wide/*.jsonl
    mech.grade_wide/*.jsonl
    mech.side_by_side/*.jsonl
    heat.process_matrix/*.jsonl
    inspect.item_table/*.jsonl
  router.py                   # 签名 → rule pack + 示例检索（确定性）
  prompt_assembler.py         # 拼装 prompt（core + pack + few-shot + category）
  table_corpus/
    tables.jsonl              # 8,335 条离线语料（不入 prompt）
    signature_index.json      # 签名索引
  gold/
    tables/                   # 40–50 张人工标注表（分型分层）
    expected_plans/
```

### 3.2 路由规则（避免选错）

```text
1) 先过滤 meta 表：表题/表头命中“修订记录/版本/会签/审批/封面/NCR清单” → 丢弃，不进入 B1；
2) 计算签名；
3) 按 type 选主规则包（必须精确匹配 type）；
4) 按 structure 选结构修饰包（最多 1 个，如 side_by_side）；
5) 若 type=other 且表头无本类别关键词 → 不发 B1，返回 table_skipped；
6) 规则包内部再按条件列/合并层级选择子规则；
7) 任何情况下不加载与本类别无关的规则包。
```

### 3.3 示例检索（避免污染）

```text
候选池 = examples_bank/<type>.<structure>/
过滤:
  - 必须同 type 且同 structure（缺同 structure 时退化为同 type + normal）
  - hash 去重，且同一 doc/template 最多 1 条
  - 与当前表尺寸接近（|Δrows|≤3 且 |Δcols|≤3 优先）
排序: 结构相似度（header_rows/merged/range/leq 匹配数）
取 top-K: K=2（常规）/ 1（prompt 预算紧张时）
禁止:
  - 跨 type 借示例
  - 把“other”示例塞进具体类目
  - 同一示例在一次 prompt 中出现两次
```

### 3.4 Prompt 拼装（稳定前缀 + 动态尾部）

```text
[system preamble]                      # 固定
[B1 core prompt]                       # 固定（缓存友好）
[decision flow]                        # 固定
[rule pack: <type>.<structure>]        # 动态，≤1.5k tokens
[structure modifier]                   # 可选，≤300 tokens
[few-shot × 2]                         # 动态，按签名检索
[category snippet]                     # 固定（按类别）
[table grid + caption]                 # 动态
```

> 固定段在前、动态段在后，保证 vLLM prefix cache 命中；同一文档不同类别的固定前缀一致。

### 3.5 规则包内容模板

```yaml
id: chem.record
match: {type: chem, structure: record}
header:
  - 表头行可能含“元素/含量%”，元素名在列上
columns:
  - 每列一个元素，role=item，unit 取表头或“%”
operator:
  - “不大于/≤” → <=
items:
  - 基体元素/首列不得丢
validator:
  - CHEM_COL_MISSING（表头元素列未映射）
examples:
  - chem.record/138_Ti60_TBL_00010
```

---

## 4. 质量门禁（防污染、防回归）

```text
表级校验（B1 输出后，确定性）：
  - 每个数值列必须映射到 columns 或 item_groups，否则 UNMAPPED_COL
  - 表头有操作符 → 对应列必须有 value_operator，否则 MISSING_OPERATOR
  - 分组表头未展开 → MERGED_HEADER_UNEXPANDED
  - 转置表未用 record/columns-item → TRANSPOSE_MISDETECTED
  - 规则包与签名不匹配 → PACK_MISMATCH
示例库治理：
  - 新示例必须在其来源表上通过校验
  - 必须通过 40 张 gold 表的回归（不得使任一表精度下降 >2%）
  - 示例带版本号，registry.yaml 记录
```

---

## 5. 落地步骤

### Phase 1（1 周）：语料与签名

```text
1. 固化 tables.jsonl（已完成，8,335 条）
2. 补 type 分类器：caption 为空时用表头关键词；新增 meta 类
3. 抽样 100 张 other 人工标注，修正分类器
4. 计算 signature，产出 signature_index.json
5. 选 40 张 gold 表（按 type×structure 分层）
```

### Phase 2（1 周）：规则包 v1

```text
写 6 个高频包：
  chem.record / chem.grade_wide / mech.grade_wide /
  mech.side_by_side / heat.process_matrix / inspect.item_table
每包配 1–2 条示例，接入 router + assembler
在 gold 集上对比：现行 prompt vs 新路由
```

### Phase 3（1 周）：门禁与回归

```text
实现 5 个表级校验码
建立 gold→plan 的自动评测（列映射/项目覆盖/操作符/记录数）
接入 138/0Cr13/GH3230 端到端回归
```

### Phase 4（持续）：扩展

```text
dim / ndt / micro / long_list 包
按线上失败表反哺示例库（带 why 与签名）
每月重建一次语料统计与模板去重
```

---

## 6. 评测指标

```text
列映射准确率      mapped_cols / total_value_cols
项目覆盖率        expected_items ∩ output_items / expected_items
操作符正确率      有操作符列中正确继承的比例
表结构判定准确率   type+structure 与 gold 一致
记录数偏差        |n_out - n_gold| / n_gold
端到端            138 记录数/关键字段、0Cr13 类别覆盖
```

目标：Phase 2 结束时 gold 集列映射 ≥90%、操作符 ≥95%、结构判定 ≥85%。

---

## 7. 风险与对策

| 风险 | 对策 |
|---|---|
| 示例过拟合单文档 | 示例带签名+来源，检索按结构相似度；同一模板只取 1 条 |
| other 表污染 | meta 过滤 + type 精确匹配 + 不加载 other 示例 |
| flash 层质量低 | 训练/示例只取 advanced；flash 仅用于统计 |
| 规则包冲突 | 主包唯一 + 修饰包 ≤1；冲突时以主包为准 |
| prompt 变长 | 规则包 ≤1.5k tokens、示例 ≤2 条，固定段前置保缓存 |
| 新规则回归 | gold 集门禁，精度下降 >2% 拒绝合入 |

---

## 8. 立即可做（下一步）

```text
1. 抽样 100 张 other 表人工标注（半天）
2. 写 chem.record / chem.grade_wide 两个包 + 各 2 条示例（1 天）
3. 用 138 化学成分 + 0Cr13 化学成分做 A/B（半天）
4. 通过后再扩展到 mech/heat/inspect
```

---

## 9. 后-S2 结构统计（v2，2026-12-12 修正）

> 关键修正：B1 的输入不是 MinerU 原始 HTML，而是 **S2 拆分展开后的 `table_ir` + `grid_text`**。
> 结构分类必须在 S2 输出上做，否则“原始 HTML 看到的结构”与“B1 实际看到的结构”不一致。

### 9.1 方法

```text
MinerU table_body HTML
  → S2 table_ir_from_html（合并单元格展开、header_rows / header_paths）
  → S2 render_table_grid（grid_text）
  → 在 table_ir 上计算结构特征并分类
```

### 9.2 原始 HTML vs S2 输出（同一批 8,335 张表）

| 结构 | 原始 HTML | S2 输出 | 结论 |
|---|---:|---:|---|
| 表体嵌套合并 | 1,335 | **2,712** | 是修饰属性，不是独立结构 |
| 多行表头 | 2,669 | **315** | 被“合并”吞并，优先级需调整 |
| 项目行矩阵 | 293 | 950 | S2 展开后更准确 |
| 并列分组 | 495 | 618 | header_paths 更可靠 |
| 单行转置 | 1,364 | 844 | 下降 |
| 牌号宽表 | 290 | 415 | 上升 |
| 键值 | 698 | 518 | 下降 |
| 碎片/签名 | — | **439** | 新增，需过滤 |
| 多块堆叠 | — | **67** | 仅 S2 后可识别 |
| 单行宽表 | 44 | 326 | 上升 |
| 非数据表 | 514 | 549 | 持平 |
| 长清单 | 469 | 421 | 持平 |
| 续表 | 70 | 73 | 持平 |
| 竖排 | 60 | 54 | 持平 |
| 勾选 | 34 | 34 | 持平 |

### 9.3 结论

1. **“表体合并”是修饰属性，不是主类型**（2,712 张表都有跨行/跨列）；
2. **“多块堆叠”只有 S2 后才能识别**（同一表内 ≥2 组“元素/含量”行对）；
3. **分类优先级必须是“轴布局优先，合并只做 flag”**；
4. 分类特征与 B1 输入同源（都来自 table_ir），避免训练/推理偏差。

## 10. 修正后的后-S2 结构体系

### 10.1 主类型（决定规则包）

```text
P1  grade_wide          行=牌号、列=属性
P2  item_rows_matrix    行=项目、列=条件
P3  record_transposed   单数据行、列=项目
P4  side_by_side_groups 多段分组表头（header_paths 一级分组≥2）
P5  multi_block         多块堆叠（元素/含量行对≥2）
P6  long_list           长清单
P7  key_value           键值/参数
P8  rotated_header      竖排/转置
P9  flat_wide           单行表头宽表
P10 checklist           勾选/判定
P11 continuation        续表（先与主表合并）
P12 meta / fragment     过滤（修订/签名/封面）
```

### 10.2 修饰属性（只追加规则片段）

```text
M1 merged_body         表体存在 rowspan/colspan → 跨行值继承
M2 multi_level_header  表头层级≥2 → 逐列路径展开
M3 range_values        含 a~b 范围 → 范围保留
M4 two_direction       纵/横两值列 → 不拼成范围
```

### 10.3 路由顺序

```text
1. 过滤 P12（meta/fragment）
2. 合并 P11（续表→主表）
3. 判主类型 P1–P10（轴布局优先）
4. 挂修饰属性 M1–M4
5. 选规则包：P 主包（唯一）+ M 片段（可多个）
```

## 11. 最小可行性实验（3–5 个类型）

### 11.1 目标

```text
验证“同一主类型、小结构变化”能否用同一规则包 + 少量示例稳定解析，
不因表头行数、合并单元格、多一列序号等小差异频繁改规则。
```

### 11.2 类型与样本

| 主类型 | 样本数 | 小变化维度 |
|---|---:|---|
| P1 grade_wide | 3 | 2 行/3 行表头、有无“序号”列、有无合并单元格 |
| P2 item_rows_matrix | 3 | 行=项目/条件列数量、温度列合并 |
| P3 record_transposed | 3 | 表头 1/2 行、元素列数不同 |
| P4 side_by_side_groups | 3 | 分组数 2/3、组内子列数不同 |
| P9 flat_wide | 2 | 单行表头、列数 6–12 |

### 11.3 评测口径

```text
列映射覆盖率:   mapped_columns / total_value_columns
项目提取正确率: 输出 items 与人工 gold 的交集/并集
结构判定正确率: 主类型/修饰属性与人工一致
解析稳定性:     同类型不同变体是否共用同一规则包（不改规则）
```

### 11.4 判定标准

```text
同一主类型的 3 个变体，若共用同一规则包且列映射覆盖 ≥90%，
则路线可行；若需为每个变体单独加规则，则回到“结构再细分”。
```

### 11.5 首轮结果（2026-12-12）

```text
样本: 4 个主类型 × 6 张真实表（语料导出，S2 grid_text）
方式: 规则包 + 现有 B1 prompt，无额外 few-shot
```

| 探针 | 类型 | 结果 |
|---|---|---|
| idx2 表4 热稳定性 | P1 牌号×条件 | 列覆盖 5/5 = 100% |
| idx7 化学偏差双栏 | P4 并列 | 列覆盖 2/2 = 100% |
| idx8 元素\|含量 ×2 | P4 并列 | 列覆盖 2/2 = 100%（同一规则包） |
| idx9 检验项目表 | P2 | 模型判为“检验汇总表”并拒绝（类别不符，非解析失败） |
| idx0/1 取样/图号表 | P3 | 模型判为“非化学成分表”并拒绝（分类器选样错误） |

结论：

```text
1. 同一 P4 规则包稳定处理两种不同的并列化学表（小变化适配成立）；
2. P1 规则包对“牌号×条件×性能”表列覆盖 100%；
3. P2/P3 探针被结构分类器误标（选到了取样表/图号表），模型拒绝是正确行为，
   说明当前瓶颈在“样本选择/分类器校准”，不在提示词路线本身。
```

### 11.6 100 张人工标注结果（2026-12-12）

```text
方式: 逐张人工看 S2 grid 后标注（P1–P12 + M1–M4），脚本只导出/汇总，不参与标注
文件: eval/reports/annot_labels_001_020 / 021_040 / 041_060 / 061_080 / 081_100.json
```

人工分布：

| 主类型 | 数量 |
|---|---:|
| P2 item_rows_matrix | 33 |
| P3 record_transposed | 23 |
| P12 meta | 21 |
| P1 grade_wide | 13 |
| P7 key_value | 5 |
| P6 long_list | 3 |
| P5 multi_block | 2 |

与自动分类器对比（映射到 P 类型后）：

```text
一致率: 55/100 = 55%
主要混淆:
  S8(嵌套合并) → P12 meta 9、P3 record 7、P1 grade_wide 4
  S3(项目矩阵) → P3 record 6
  S13(单行宽表) → P2 3
  S6(长清单) → P2 3
  S4(并列) → P1 2
```

结论：

```text
1. S8“表体合并”必须降级为修饰 M1，不能作为主类型（否则吞掉 20+ 张）；
2. S13/S6 与 P2/P3 的边界要按“行轴语义”判断，而不是只看行列数；
3. S3 与 P3 的差异在“行是否重复项目 + 列是否是条件”，需用表头关键词辅助；
4. meta 仍需更强的签名（公司名/版本/编号/签署），当前漏判较多。
```

校准目标：分类器 v4 在 100 张标注上一致率 ≥85%，再进入规则包阶段。

### 11.7 分类器 v4 校准结果（2026-12-12）

```text
输入: 同一批 100 张表（S2 table_ir）
规则: 轴布局优先；合并单元格只作为修饰；meta/记录/矩阵边界按首列与表头语义
结果: 90/100 = 90%（v3 为 55%）
```

v4 主要修正：

```text
1. 取消 S8“表体合并”主类型（改为 M1 修饰）；
2. 牌号宽表判定提前到记录表之前（避免 3 行×6 列被误判 record）；
3. 增加“序号/工步/产品名称”首列 → 记录表规则；
4. meta 增加 更改内容/更改人/更改单号/revision/page 等签名；
5. 多块堆叠增加“文本行+数值行交替”通用判定（不依赖中文“元素/含量”）；
6. 长清单仅在首列为 序号/编号/名称/Title 时成立。
```

剩余 10 例为边界/歧义（勾选符号误判、单行宽表与清单、meta 与记录），不再针对性加规则，留待 gold 集与人工复核。

### 11.8 v4 修饰属性 + 模型参与的首轮 A/B（2026-12-12）

修饰属性（v4 在 100 张标注上）：

```text
M1 合并单元格: 59    M2 多级表头: 12
M3 范围值:    41    M4 纵/横方向: 8
```

模型参与的首轮验证（真实 B1 调用，DFlash2）：

| 类型 | 表 | 结果 |
|---|---|---|
| P1 | 22 牌号×元素 | 列覆盖 100% |
| P1 | 61 304/304L | 计划生成，范围为“1.002.00”（源 OCR 丢连接符） |
| P1 | 67 钢号×力学 | 2/3（冲击/硬度列被类别规则正确排除） |
| P2 | 60 温度×性能 | 100% |
| P2 | 88 部位×性能 | 2/3（冲击/硬度被排除） |
| P2 | 92 试验项目 | 100% |
| P3 | 18 元素偏差 | 100% |
| P3 | 21 允许偏差 | 100% |
| P3 | 25 缺陷级别 | 无数值列（非数值表），计划正常 |
| P7 | 97 温度-冲击 | 100% |

结论：

```text
1. 模型在规则包下能稳定产出合法计划，10/10 可解析；
2. 覆盖率 <100% 的两例是类别规则主动排除非本类别列，属正确行为；
3. 主要遗留：S2 header_rows 识别偏少（M2 仅 12/100，人工标注远多于此）；
4. 范围值损坏（1.002.00）来自源 PDF 两行数字，非本阶段问题。
```

### 11.9 S6 参与 + 人工逐表审核（2026-12-12，22 张真实表）

流程：B1 模型出计划 → 真实 S6 执行 → 人工对照 S2 grid 审核记录。

审核结论（按正确率）：

| 判定 | 数量 | 说明 |
|---|---:|---|
| 正确 | 9 | 值与条件均对（22/27/61/18/21/25/51/60/88 等） |
| 部分正确 | 6 | 值对但缺条件（温度/牌号）或范围被源 OCR 破坏 |
| 错误 | 3 | 跨行交叉（11）、算子被删（02 已修）、类别不匹配拒绝 |
| 拒绝（合理） | 4 | 检验/取样/标准号表不属于该类数据表 |

关键缺陷与修复：

```text
1. B1 模型输出 cell_value_replacements 把“不大于/不小于”替换为空 → 值丢算子；
   S6 已加守卫（禁止删除算子），并需在 B1 prompt 明确禁止；
2. 矩阵表（列=温度）记录未带试验温度 → 需要 B1 写 column_attrs、S6 逐列继承；
3. 持久表漏材料牌号/试验温度 → 类别条件列必须进 condition_columns；
4. “试验项目|温度|性能|规定值”类表实为逐行记录（P3），不是 P2 交叉；
   模型按 P2 输出导致 4×4 交叉（错误）；
5. 检验/取样/标准号表应新增 P13_supplement（供 B2 用），不进 B1 数据表。
```

正确率基线（22 张）：完全正确 9/22 ≈ 41%，含部分正确 15/22 ≈ 68%。

下一步：修 1–5 后重跑同一批 22 张，目标完全正确 ≥70%。
