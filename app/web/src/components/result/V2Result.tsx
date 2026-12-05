import { ChevronDown, ChevronRight, Download } from "lucide-react";
import { useState, type ReactNode } from "react";

import type {
  V2CategoryResult,
  V2Quality,
  V2QualityItem,
  V2Record,
  V2Result
} from "../../api/v2";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  EmptyState
} from "../ui/primitives";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow
} from "../ui/table";
import { downloadBlob, fileTimestamp } from "../../lib/resultExport";
import { formatPercent } from "../../lib/utils";

/**
 * 展示列（13 列）：项目名称、材料牌号、标准要求、单位、试验方法、试验温度、位置、方向、
 * 尺寸厚度、试样状态、取样数量、取样说明、锻件类型。
 * 「位置 / 方向」分别对应结果记录里的「取样位置 / 取样方向」；「锻件类型」缺失时为空字符串。
 */
export const V2_COLUMNS: Array<{ label: string; key: string }> = [
  { label: "项目名称", key: "项目名称" },
  { label: "材料牌号", key: "材料牌号" },
  { label: "标准要求", key: "标准要求" },
  { label: "单位", key: "单位" },
  { label: "试验方法", key: "试验方法" },
  { label: "试验温度", key: "试验温度" },
  { label: "位置", key: "取样位置" },
  { label: "方向", key: "取样方向" },
  { label: "尺寸厚度", key: "尺寸厚度" },
  { label: "试样状态", key: "试样状态" },
  { label: "取样数量", key: "取样数量" },
  { label: "取样说明", key: "取样说明" },
  { label: "锻件类型", key: "锻件类型" }
];

export type V2ExportPayload = {
  标准信息: Record<string, string>;
  检测项目: Record<string, Array<Record<string, string>>>;
};

function recordValue(record: V2Record, key: string): string {
  const value = record?.[key];
  if (value === null || value === undefined) return "";
  return String(value);
}

function toExportRow(record: V2Record): Record<string, string> {
  const row: Record<string, string> = {};
  for (const column of V2_COLUMNS) row[column.label] = recordValue(record, column.key);
  return row;
}

/** 导出 JSON：{标准信息, 检测项目: {类别: [13 列行]}}。 */
export function buildV2Export(result: V2Result): V2ExportPayload {
  const info = result.standard_info ?? {};
  const standard: Record<string, string> = {
    标准名称: String(info["标准名称"] ?? ""),
    标准编号: String(info["标准编号"] ?? "")
  };
  if (result.profile_id) standard.profile_id = result.profile_id;
  if (result.version) standard.version = result.version;
  const categories: Record<string, Array<Record<string, string>>> = {};
  for (const category of result.categories ?? []) {
    categories[category.feature] = (category.records ?? []).map(toExportRow);
  }
  return { 标准信息: standard, 检测项目: categories };
}

function csvCell(value: unknown): string {
  return `"${String(value ?? "").replace(/"/g, '""')}"`;
}

/** 导出 CSV：标准信息 + 项目大类 + 13 列。 */
export function buildV2Csv(result: V2Result): string {
  const info = result.standard_info ?? {};
  const headers = [
    "标准名称",
    "标准编号",
    "项目大类",
    ...V2_COLUMNS.map((column) => column.label)
  ];
  const lines = [headers.map(csvCell).join(",")];
  for (const category of result.categories ?? []) {
    for (const record of category.records ?? []) {
      lines.push(
        [
          String(info["标准名称"] ?? ""),
          String(info["标准编号"] ?? ""),
          category.feature,
          ...V2_COLUMNS.map((column) => recordValue(record, column.key))
        ]
          .map(csvCell)
          .join(",")
      );
    }
  }
  return `\ufeff${lines.join("\n")}`;
}

function exportBaseName(filename: string): string {
  return (
    filename
      .replace(/\.(pdf|md|markdown|txt)$/i, "")
      .replace(/[\\/:*?"<>|]/g, "_")
      .trim() || "V2结果"
  );
}

function qualityValue(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

export function V2ResultView({
  result,
  filename = "",
  quality
}: {
  result: V2Result;
  filename?: string;
  quality?: V2Quality;
}) {
  const standard = result.standard_info ?? {};
  const categories = result.categories ?? [];
  const summary = result.summary;
  const timing = result.timing;
  const qualityData = quality ?? result.quality;
  const assertions = qualityData?.assertions ?? [];
  const degradations = qualityData?.degradations ?? [];
  const provenance = qualityData?.provenance_coverage;

  function exportJson() {
    const payload = buildV2Export(result);
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: "application/json;charset=utf-8"
    });
    downloadBlob(
      blob,
      `${exportBaseName(filename)}-V2-${fileTimestamp(new Date())}.json`
    );
  }

  function exportCsv() {
    const blob = new Blob([buildV2Csv(result)], {
      type: "text/csv;charset=utf-8"
    });
    downloadBlob(
      blob,
      `${exportBaseName(filename)}-V2-${fileTimestamp(new Date())}.csv`
    );
  }

  return (
    <div className="space-y-4">
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-start justify-between gap-3 bg-gradient-to-r from-emerald-50/80 via-white to-white px-5 py-4">
          <div className="min-w-0">
            <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-primary-strong">
              V2 解析结果
            </p>
            <h3 className="mt-1 text-base font-semibold text-foreground">
              {String(standard["标准名称"] ?? "") || "未识别标准名称"}
            </h3>
            <div className="mt-2 flex flex-wrap items-center gap-1.5">
              <Badge tone="neutral">
                <span className="font-mono">
                  标准编号 {String(standard["标准编号"] ?? "") || "—"}
                </span>
              </Badge>
              {result.profile_id ? (
                <Badge tone="success">Profile {result.profile_id}</Badge>
              ) : null}
              {result.version ? <Badge tone="info">版本 {result.version}</Badge> : null}
              {timing ? (
                <Badge tone="neutral">
                  耗时 {Number(timing.total_sec ?? 0).toFixed(1)} s
                </Badge>
              ) : null}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant="secondary"
              icon={<Download className="h-3.5 w-3.5" />}
              onClick={exportJson}
            >
              导出 JSON
            </Button>
            <Button
              size="sm"
              variant="secondary"
              icon={<Download className="h-3.5 w-3.5" />}
              onClick={exportCsv}
            >
              导出 CSV
            </Button>
          </div>
        </div>
        <div className="grid gap-3 border-t border-border px-5 py-3 sm:grid-cols-3">
          <SummaryStat label="记录总数" value={summary?.total_records ?? 0} />
          <SummaryStat
            label="保留类别"
            value={summary?.kept_categories ?? categories.length}
          />
          <SummaryStat label="检测项目类别" value={categories.length} />
        </div>
      </Card>

      <Card>
        <CardHeader
          title="质量摘要"
          description="断言、降级、溯源覆盖率与各类别命中数"
        />
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <SummaryStat label="断言" value={assertions.length} />
            <SummaryStat label="降级" value={degradations.length} />
            <SummaryStat label="溯源覆盖率" value={formatPercent(provenance)} />
            <SummaryStat label="检测项目类别" value={categories.length} />
          </div>
          {categories.length ? (
            <div className="flex flex-wrap gap-1.5">
              {categories.map((category) => (
                <span
                  key={category.feature}
                  className="inline-flex items-center gap-1 rounded-full border border-border bg-background-soft px-2.5 py-1 text-[11px] text-muted-foreground"
                >
                  {category.feature}
                  <span className="font-medium text-foreground">
                    {category.hit_count ?? 0}
                  </span>
                  命中
                  <span className="text-border">·</span>
                  {(category.records ?? []).length} 条记录
                </span>
              ))}
            </div>
          ) : null}
          <div className="grid gap-2 lg:grid-cols-2">
            <Collapsible
              title="断言明细"
              count={assertions.length}
              emptyText="没有断言"
            >
              <QualityList items={assertions} />
            </Collapsible>
            <Collapsible
              title="降级明细"
              count={degradations.length}
              emptyText="没有降级"
            >
              <QualityList items={degradations} />
            </Collapsible>
          </div>
        </CardContent>
      </Card>

      {categories.length === 0 ? (
        <Card>
          <CardContent>
            <EmptyState
              title="没有检测项目记录"
              description="V2 结果中没有任何类别记录"
            />
          </CardContent>
        </Card>
      ) : (
        categories.map((category) => (
          <CategoryCard key={category.feature} category={category} />
        ))
      )}
    </div>
  );
}

function SummaryStat({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="rounded-xl border border-border bg-background-soft px-4 py-3">
      <p className="text-[11px] text-muted-foreground">{label}</p>
      <p className="mt-1 text-lg font-semibold text-foreground">{value}</p>
    </div>
  );
}

function Collapsible({
  title,
  count,
  emptyText,
  children
}: {
  title: string;
  count: number;
  emptyText: string;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <section className="rounded-xl border border-border">
      <button
        type="button"
        className="flex w-full items-center gap-2 px-3 py-2.5 text-left transition-colors hover:bg-muted/50"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
      >
        {open ? (
          <ChevronDown className="h-4 w-4 text-muted-foreground" />
        ) : (
          <ChevronRight className="h-4 w-4 text-muted-foreground" />
        )}
        <span className="text-sm font-medium">{title}</span>
        <Badge tone={count ? "warning" : "neutral"}>{count}</Badge>
      </button>
      {open ? (
        <div className="border-t border-border px-3 py-2">
          {count ? (
            children
          ) : (
            <p className="py-2 text-xs text-muted-foreground">{emptyText}</p>
          )}
        </div>
      ) : null}
    </section>
  );
}

function QualityList({ items }: { items: V2QualityItem[] }) {
  return (
    <ul className="divide-y divide-border">
      {items.map((item, index) => {
        const extra = Object.entries(item).filter(([key]) => key !== "code");
        return (
          <li
            key={`${String(item.code ?? "item")}-${index}`}
            className="flex flex-wrap items-center gap-2 py-2 text-xs"
          >
            <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-[11px] text-slate-700">
              {String(item.code ?? "—")}
            </span>
            {extra.map(([key, value]) => (
              <span key={key} className="text-muted-foreground">
                {key}={qualityValue(value)}
              </span>
            ))}
          </li>
        );
      })}
    </ul>
  );
}

function CategoryCard({ category }: { category: V2CategoryResult }) {
  const records = category.records ?? [];
  const missing = Array.isArray(category.missing_fields)
    ? category.missing_fields
    : [];
  const rejected = Array.isArray(category.rejected) ? category.rejected : [];
  const assertions = category.quality?.assertions?.length ?? 0;
  const degradations = category.quality?.degradations?.length ?? 0;
  const description = [
    `命中 ${category.hit_count ?? 0}`,
    `记录 ${records.length}`,
    missing.length ? `缺失字段 ${missing.join("、")}` : "",
    rejected.length ? `拒绝 ${rejected.length}` : "",
    assertions ? `断言 ${assertions}` : "",
    degradations ? `降级 ${degradations}` : ""
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <Card className="overflow-hidden">
      <CardHeader
        title={
          <span className="flex flex-wrap items-center gap-2">
            {category.feature}
            <Badge tone="info">{records.length} 条记录</Badge>
            <Badge tone="neutral">命中 {category.hit_count ?? 0}</Badge>
          </span>
        }
        description={description}
      />
      {records.length === 0 ? (
        <p className="px-5 py-6 text-center text-xs text-muted-foreground">
          该类别没有可展示的记录
        </p>
      ) : (
        <Table className="max-h-[560px] overflow-auto" tableClassName="min-w-max">
          <TableHead>
            <TableRow>
              {V2_COLUMNS.map((column) => (
                <TableHeaderCell
                  key={column.label}
                  className="sticky top-0 z-10 bg-background-soft"
                >
                  {column.label}
                </TableHeaderCell>
              ))}
            </TableRow>
          </TableHead>
          <TableBody>
            {records.map((record, index) => (
              <TableRow key={`${category.feature}-${index}`}>
                {V2_COLUMNS.map((column) => {
                  const value = recordValue(record, column.key);
                  return (
                    <TableCell
                      key={column.label}
                      className={
                        column.label === "标准要求"
                          ? "max-w-[360px] align-top"
                          : "max-w-[240px] align-top"
                      }
                    >
                      <span
                        className={
                          column.label === "标准要求"
                            ? "block whitespace-pre-wrap break-words font-mono text-[12px]"
                            : "block whitespace-pre-wrap break-words"
                        }
                        title={value}
                      >
                        {value}
                      </span>
                    </TableCell>
                  );
                })}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </Card>
  );
}
