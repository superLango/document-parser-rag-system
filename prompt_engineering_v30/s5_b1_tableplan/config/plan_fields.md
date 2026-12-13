# plan 字段含义与填写方法（通用部分）

## 1. tables
每个候选表一个 table 对象；table_id 必须来自输入。

## 2. blocks（切块）
- header_rows：表头行绝对行号（多行表头全部列出）。
- data_rows：{"from","to"}，覆盖该块所有数据行。
- 一个表可多块：左右双栏、元素多块、分段性能，逐块拆。

## 3. row_axis（行轴）
- 行是牌号/钢号/材质 → {"role":"grade","col":牌号列,"field":"材料牌号"}
- 行是项目/元素 → {"role":"item","col":项目列,"field":"项目名称"}
- 行是温度/方向等条件 → {"role":"temperature|direction",...}
- 无行轴（单行记录/宽表列即项目）→ {"role":"none","col":-1,"field":""}

## 4. record_columns
取“数值/验收值”的列号数组；只取本类别列，其他类别列不列入。
单行表=全部项目列；宽表=性能列；矩阵表=牌号列。

## 5. columns
每个取值列一条：
{"col":c,"role":"value","field":"标准要求","name":"列头名","unit":"单位","value_operator":">=|<=|"}
- name 只写名称，不得含 ≤/≥/±；
- 表头有“不小于/不大于/≤/≥” → value_operator 必填。

## 6. item_groups
每行一个项目：{"name":"项目名","cols":[该项目的列]}；
宽表每列一个项目；矩阵表每行一个项目。cols 必须一对一，不得多列同名。
项目名优先用输入 `item_vocab` 中语义相同的规范名（含别名/符号，如 抗拉强度→抗拉强度(Rm)）；
`item_vocab` 中匹配不到时，保留原文项目名。

## 7. column_attrs
列级属性：{"col":c,"attr_kind":"grade|temperature|direction|level","attr_value":"值"}；
列头是固定温度/方向/牌号时写这里（如“350℃”整列、“室温”整列）。

## 8. condition_columns
条件列：{"col":c,"name":"温度|时间|冷却方式|应力|分析类型"}；
是否必须有条件列、要哪些条件，按 rules.yaml 的类别要求执行。
**行属性列（必须保留）**：品种/锻件类型/供应状态/试样状态/名义厚度/质量 等逐行属性，
必须写 condition_columns，name 分别用：锻件类型 / 供应状态 / 试样状态 / 尺寸厚度；
不同行即使性能值相同，也因这些属性不同而产出不同记录，不得丢行、不得合并行。
数据表有多少数据行，就产出对应行数的记录（每行至少一条）。
**温度判定**：同一列内逐行出现不同温度（如 350/400/480/500）时，
必须写 condition_columns（col + name=试验温度），由 S6 逐行读取；
不得把多个温度值挂成同一列的 column_attrs（否则记录会取最后一个值）。
**表头出现“试验温度/试样温度”列时**，必须在以下三者之一体现：
condition_columns（逐行）、column_attrs（整列固定）、row_axis=temperature；
三者都没有 = 漏映射，不允许。

## 9. 热处理表
table 级：schema="heat_treatment_v1"、fields=12 字段、
heat_treatment.field_bindings=[{"field":...,"col":...}]。

## 10. 结构速查
- 宽表（列=项目）：row_axis=grade/none，item_groups 每列一项。
- 矩阵表（列=牌号/温度）：row_axis=item，record_columns=各列，列属性写 column_attrs。
- 单行表（列头即项目）：record_columns=全部列，row_axis=none。
- 双栏/多块：逐块拆，每块独立 row_axis/record_columns。

## 11. 结构操作规则（R5–R16 / R24–R28 恢复）

- R5 header_rows 用绝对行号；多行表头全部列出。
- R6 data_rows 含端点；blocks 覆盖所有数据行、不重叠。
- R7 row_axis 必须给 role/col/field。
- R8 record_columns 非空；只取本类别列。
- R9 宽表：row_axis=grade，item_groups 每列一项。
- R10 矩阵表：orientation=matrix，row_axis=item，record_columns=牌号列，column_attrs.grade。
- R11 牌号/温度/方向/级别 → column_attrs（grade/temperature/direction/level）。
- R12 业务条件 → condition_columns（col+name）。
- R13 最小/最大拆列 → range_pairs；行轴 ≤/≥ → row_value_operators。
- R14 单元格粘连 → cell_value_regex / cell_value_replacements（不得删算子）。
- R15 热处理表 → schema=heat_treatment_v1 + fields + field_bindings。
- R16 无法确定 → 块级 unresolved / 类别级 gaps，不猜。
- R24 表头出现多个牌号/钢级 → 必须 matrix，禁止每列一个 item_groups。
- R25 item_groups[].cols 一对一；同名重复说明是矩阵表。
- R27 表头重复“元素”标签且子列相同（熔炼/成品）→ 分组拆 block，
  每组独立 row_axis/record_columns。
- R28 子列为“熔炼分析/成品分析” → condition_columns=[{col:取值列,name:"分析类型"}]。
- R29 行属性列（品种/锻件类型/供应状态/试样状态/名义厚度/质量）必须写
  condition_columns，name 用 锻件类型/供应状态/试样状态/尺寸厚度；
  不同行即使性能值相同也不得合并。
- R30 数据行完整性：data_rows 内每一行都必须产出记录；
  不得按“值相同”去重、过滤或合并行。
- R31 表头分组（纵向/横向/高向、主要成分/杂质）是列属性 → column_attrs，
  不得写成 condition_columns（否则方向会取到数值）。
- R32 方向必须落到列属性：columns_meta.header_path 含 纵向/横向/高向 时，
  为每条数值列写 column_attrs={"col":c,"attr_kind":"direction","attr_value":"纵向"}；
  S6 用它写“取样方向”，不得再从数据单元格取值。
- R33 duplicate_of：columns_meta 中 duplicate_of 非空的列（合并单元格展开的同值列）
  一律不进 item_groups / record_columns，只保留被指向的那一列。
- R34 矩阵判定：header_path 二层为牌号/钢级/合金牌号（列是牌号）且首列是元素/项目
  时，必须 orientation=matrix，row_axis=item，不得按宽表把每个元素当一列。
- R35 输入带 matrix_hint 的表必须按 hint 输出：
  orientation=matrix、row_axis={"role":"item","col":matrix_hint.row_axis_col}、
  record_columns=matrix_hint.record_columns；
  每列的层级（Min/Max、熔炼/成品）从 hint.column_levels 取，写 column_attrs(level)；
  禁止再把 Min/Max 写成 item_groups。
- R36 厚度子行：同一列内出现 S≤5mm / S>5mm 等子行标签、右侧列为数值时，
  标签列 → condition_columns（name=尺寸厚度），数值取右侧列；
  不得把标签列与数值列同时挂进 item_groups。
- R37 行轴列不得同时作为 item 列；行轴为等级/级别/尺寸
  （质量等级、验收等级、dimension）时，改为 condition_columns
  （质量等级/验收等级/尺寸厚度），row_axis=none。
- R38 同一 block 条件名唯一；子列（熔炼/成品、Min/Max）用 column_attrs(level) 区分，
  不得用两个同名 condition_columns。条件名白名单：
  试验温度/温度/时间/冷却方式/应力/分析类型/供应状态/试样状态/锻件类型/
  尺寸厚度/质量等级/验收等级/热稳定条件。
- R39 输入带 item_row_hint 的表必须按 hint 输出：
  首列是项目名（抗拉强度/屈服/伸长率/弯曲/硬度…）、其余列是条件（温度/状态）；
  用 row_axis=item、record_columns=hint.record_columns、column_attrs(level=列头)；
  不得把所有列压成同一个 item 的 col。
- R40 说明/汇总行（“按…降低比例”“注”“说明”“备注”“合计”）必须写进 row_filter，
  由 S6 排除，不得产成记录。
- R41 文本型技术条件表（单元格为长句/要求描述，非数值）：
  项目名称取列名或行标签，标准要求取文本列，value_mode=text；
  不得把长文本塞进项目名称，也不得套用数值比较。
- R42 长表（行=性能名，列=条件+规定值）：必须 matrix 输出：
  row_axis=item（性能列），record_columns=规定值列，
  检验/温度/厚度等列 → condition_columns，方向（纵向/横向）→ column_attrs(direction)；
  禁止把“性能/规定值”列头当成项目名。
- R43 弯曲表：牌号列入 row_axis=grade；弯曲角度列（180°/角度/弯曲）作项目名，
  值（D=2a 等）写标准要求；不得把弯曲列头当 row_axis。
- R44 状态表：表内含“状态/供应状态/热处理状态”列时，
  必须写 condition_columns（name=试样状态）；
  不同状态表的同项目值不得互相覆盖或看起来矛盾。

