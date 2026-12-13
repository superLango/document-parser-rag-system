# R1–R41 迁移映射（prompt.md → 分层资产）

> 目标：prompt.md 只保留任务/输入/字段/输出/自检；规则迁入 core/schema/rules/示例。

| 规则 | 去向 | 处理 |
|---|---|---|
| R1–R2 只使用输入表/一表一对象 | prompt_core | 保留（L0） |
| R3 优先 s4_evidence | prompt_core | 改为“S4 data 优先，缺表可回退全表并标记” |
| R4 跨类别表不选 | category_requirements | 每类 forbid |
| R5–R6 header_rows/data_rows | table_types | 结构要求 |
| R7–R8 row_axis/record_columns | table_types | 结构要求 |
| R9/R18/R20 宽表与 row_axis=none | table_types P1/P2 | 合并 |
| R10/R24/R25 矩阵表 | table_types P2/P3 | 合并 |
| R11 牌号/温度/方向属性 | schema + table_types | column_attrs 约束 |
| R12 条件列 | schema + category_requirements | condition_columns |
| R13 最小/最大拆列 | table_types | range_pairs |
| R14/R22 单元格清洗/替换 | schema + 保留简短说明 | 禁止删算子 |
| R15/R19 热处理字段 | category_requirements（热处理） | schema=heat_treatment_v1 |
| R16 unresolved/gaps | prompt_core | 保留 |
| R17 检验项目表 | table_types P13 | 过滤 |
| R21 只取本类别列 | prompt_core + category | 保留 |
| R23 项目名归一 | prompt_core | 保留 |
| R26 空计划规则 | 删除（与空计划守卫冲突） | 删 |
| R27/R28 并列子表/分析类型 | table_types P4 + category | 条件列 |
| R29 格式判断说明 | 删除（模型输出不需要） | 删 |
| R30 基体元素 | category_requirements 化学成分 | keep |
| R31/R33/R35 算子/温度/条件 | schema + category | 强制 |
| R32 温度列 | schema column_attrs | 强制 |
| R34 项目归类 | category_requirements forbid | keep |
| R36 单位 | schema unit | 保留 |
| R37 禁止删算子 | schema/cleanup | 保留 |
| R38/R40/R41 算子/grade/去重 | schema + table_types | 已部分实现 |
| R39 单行列头即项目 | table_types P3 | keep |
