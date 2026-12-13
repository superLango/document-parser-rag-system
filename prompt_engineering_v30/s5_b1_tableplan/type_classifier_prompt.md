# 表格类型判定（前置模型调用）

> 用途：在 B1 之前判定候选表的类型与用途，用于选择 few-shot、过滤 meta/supplement。
> 一次调用处理一个类别的全部候选表（每批 ≤8 张）。

## 输入

```json
{"category": "室温拉伸",
 "tables": [{"table_id": "TBL_00014", "caption": "表2 力学性能", "grid_text": "..."}]}
```

## 类型定义

```text
P1 grade_wide          行=牌号/钢号/材质，列=属性（性能/成分）
P2 item_rows_matrix    行=项目（试验项目/元素），列=属性或条件
P3 record_transposed   单数据行或少量记录，列=项目（如元素×数值）
P4 side_by_side_groups 多段分组表头并列（双栏/多牌号）
P5 multi_block         多块堆叠（元素行/含量行成对出现 ≥2 组）
P6 long_list           长清单（行=条目，列=字段）
P7 key_value           两列键值/参数表
P8 rotated_header      竖排/转置表头
P9 flat_wide           单行表头宽表
P10 checklist          勾选/判定表
P11 continuation       续表（表题含“续”）
P12 meta               修订/版本/会签/封面/底页 → 不解析
P13 supplement         检验项目/取样/标准号/分类清单 → 交 B2
```

## 判定顺序

```text
1. 命中 meta/修订/会签/封面 → P12
2. 命中检验项目/取样/标准号/分类清单 → P13
3. 表题含“续” → P11（再判主类型）
4. 元素/含量成对出现 ≥2 组 → P5
5. 行首为牌号/钢号/材质 → P1
6. 行首为序号/工步/产品名称 → P3
7. 行首为试验项目/检验项目/元素 → P2
8. 两列且行少 → P7
9. 其余按列数与表头层级 → P9/P4/P6
```

## 输出

```json
{"tables": [
  {"table_id": "TBL_00014", "type": "P1_grade_wide", "role": "data",
   "confidence": 0.9, "reason": "行首为钢号，列头为 Rm/Rp0.2"}
]}
```

`role`：data / supplement / meta；只有 data 进入 B1 表计划。
