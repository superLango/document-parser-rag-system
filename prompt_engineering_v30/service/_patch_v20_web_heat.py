# -*- coding: utf-8 -*-
"""Patch v20 web V2Result: heat category uses its own 12 columns."""
import io

P = "/home/lango/projects/extract_doc_v20/app/web/src/components/result/V2Result.tsx"
s = io.open(P, encoding="utf-8").read()

old_cols = '''export type V2ExportPayload = {'''
new_cols = '''/** 热处理制度专属 12 字段。 */
export const HEAT_COLUMNS: Array<{ label: string; key: string }> = [
  { label: "材料牌号", key: "材料牌号" },
  { label: "工序名称", key: "工序名称" },
  { label: "工艺名称", key: "工艺名称" },
  { label: "项目大类", key: "项目大类" },
  { label: "保温温度", key: "保温温度" },
  { label: "保温时间", key: "保温时间" },
  { label: "升温速率", key: "升温速率" },
  { label: "降温速率", key: "降温速率" },
  { label: "装炉温度", key: "装炉温度" },
  { label: "出炉温度", key: "出炉温度" },
  { label: "冷却介质", key: "冷却介质" },
  { label: "介质温度", key: "介质温度" }
];

/** 非热处理列里不存在的热处理字段（CSV 并集用）。 */
const HEAT_EXTRA = HEAT_COLUMNS.filter(
  (h) => !V2_COLUMNS.some((v) => v.label === h.label)
);

function isHeatCategory(category: V2CategoryResult): boolean {
  if ((category.feature ?? "").includes("热处理")) return true;
  const first = (category.records ?? [])[0] as Record<string, unknown> | undefined;
  return Boolean(first && (first["保温温度"] || first["工序名称"]));
}

function columnsFor(category: V2CategoryResult): Array<{ label: string; key: string }> {
  return isHeatCategory(category) ? HEAT_COLUMNS : V2_COLUMNS;
}

export type V2ExportPayload = {'''
assert old_cols in s
s = s.replace(old_cols, new_cols, 1)

old_row = '''function toExportRow(record: V2Record): Record<string, string> {
  const row: Record<string, string> = {};
  for (const column of V2_COLUMNS) row[column.label] = recordValue(record, column.key);
  return row;
}'''
new_row = '''function toExportRow(
  record: V2Record,
  columns: Array<{ label: string; key: string }> = V2_COLUMNS
): Record<string, string> {
  const row: Record<string, string> = {};
  for (const column of columns) row[column.label] = recordValue(record, column.key);
  return row;
}'''
assert old_row in s
s = s.replace(old_row, new_row, 1)

old_exp = '''    categories[category.feature] = (category.records ?? []).map(toExportRow);'''
new_exp = '''    categories[category.feature] = (category.records ?? []).map((record) =>
      toExportRow(record, columnsFor(category))
    );'''
assert old_exp in s
s = s.replace(old_exp, new_exp, 1)

old_csv = '''  const headers = [
    "标准名称",
    "标准编号",
    "项目大类",
    ...V2_COLUMNS.map((column) => column.label)
  ];'''
new_csv = '''  const headers = [
    "标准名称",
    "标准编号",
    "项目大类",
    ...V2_COLUMNS.map((column) => column.label),
    ...HEAT_EXTRA.map((column) => column.label)
  ];'''
assert old_csv in s
s = s.replace(old_csv, new_csv, 1)

old_csvrow = '''          category.feature,
          ...V2_COLUMNS.map((column) => recordValue(record, column.key))
        ]'''
new_csvrow = '''          category.feature,
          ...V2_COLUMNS.map((column) => recordValue(record, column.key)),
          ...HEAT_EXTRA.map((column) => recordValue(record, column.key))
        ]'''
assert old_csvrow in s
s = s.replace(old_csvrow, new_csvrow, 1)

old_card = '''function CategoryCard({ category }: { category: V2CategoryResult }) {
  const [open, setOpen] = useState(false);
  const records = category.records ?? [];'''
new_card = '''function CategoryCard({ category }: { category: V2CategoryResult }) {
  const [open, setOpen] = useState(false);
  const records = category.records ?? [];
  const columns = columnsFor(category);'''
assert old_card in s
s = s.replace(old_card, new_card, 1)

old_head = '''                {V2_COLUMNS.map((column) => (
                  <TableHeaderCell'''
new_head = '''                {columns.map((column) => (
                  <TableHeaderCell'''
assert old_head in s
s = s.replace(old_head, new_head, 1)

old_body = '''                  {V2_COLUMNS.map((column) => {
                    const value = recordValue(record, column.key);'''
new_body = '''                  {columns.map((column) => {
                    const value = recordValue(record, column.key);'''
assert old_body in s
s = s.replace(old_body, new_body, 1)

io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched", len(s))
