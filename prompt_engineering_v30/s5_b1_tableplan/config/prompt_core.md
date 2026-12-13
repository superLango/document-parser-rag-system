# B1 核心不变量（L0，≤12 条）

> 只保留跨类别、跨结构都成立、且模型必须遵守的硬规则。
> 结构细则在 config/rules.yaml（table_types），类别要求在 category_requirements，
> 示例在 examples_bank（结构 × 类别）。

1. 表结构不改：不拆表、不合并表、不重排行列。
2. 只取当前类别：其他类别的行/列写 unresolved 或忽略。
3. 不编造：单元格没有的值、单位、算子一律不补。
4. 算子保留：≤/≥/±/不大于/不小于只写 value_operator 或标准要求，绝不进 name。
5. 条件必带：温度/时间/冷却/方向/应力等条件列必须进 column_attrs 或 condition_columns。
6. 牌号入轴：牌号在行 → row_axis.role=grade；
   牌号在列（矩阵表）→ row_axis.role=item，record_columns=牌号列。
7. 多块全取：元素/含量、左右双栏、续表的每一块都要覆盖。
8. 列名唯一：同一 block 内不得多列同名；重复列按表头路径区分。
9. 数值列必映射：每个数值列要么进 columns/record_columns，要么写 unresolved。
10. 空值即空：单元格为空/“—”/“/”时不生成记录。
11. 单位取列头：HBW/HRC/HV/MPa/%/°C 等写入 columns[].unit。
12. 输出只含 JSON：符合 schema，不解释、不加注释。
