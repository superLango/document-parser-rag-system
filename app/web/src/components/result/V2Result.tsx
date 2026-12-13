import { ChevronDown, ChevronRight, Download } from "lucide-react";
import { useState } from "react";

import type {
  V2CategoryResult,
  V2Quality,
  V2Record,
  V2Result
} from "../../api/v2";
import {
  Badge,
  Button,
  Card,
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
import { documentsApi } from "../../api/documents";
import { downloadBlob, fileTimestamp } from "../../lib/resultExport";
import { formatPercent } from "../../lib/utils";
import { PdfPage } from "../ocr/OcrPanel";

/**
 * 展示列（13 列）：项目名称、材料牌号、标准要求、单位、试验方法、试验温度、位置、方向、
 * 尺寸厚度、试样状态、取样数量、取样说明、锻件类型。
 */
export const V2_COLUMNS: Array<{ label: string; key: string }> = [
  { label: "项目名称", key: "项目名称" },
  { label: "材料牌号", key: "材料牌号" },
  { label: "标准要求", key: "标准要求" },
  { label: "单位", key: "单位" },
  { label: "试验方法", key: "试验方法" },
  { label: "试验温度", key: "试验温度" },
  { label: "位置", key: "位置" },
  { label: "方向", key: "方向" },
  { label: "尺寸厚度", key: "尺寸厚度" },
  { label: "试样状态", key: "试样状态" },
  { label: "取样数量", key: "取样数量" },
  { label: "取样说明", key: "取样说明" },
  { label: "锻件类型", key: "锻件类型" }
];

/** 热处理制度专属 12 字段。 */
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

export type V2ExportPayload = {
  标准信息: Record<string, string>;
  检测项目: Record<string, Array<Record<string, string>>>;
};

function recordValue(record: V2Record, key: string): string {
  const value = record?.[key];
  if (value === null || value === undefined) return "";
  return String(value);
}

function toExportRow(
  record: V2Record,
  columns: Array<{ label: string; key: string }> = V2_COLUMNS
): Record<string, string> {
  const row: Record<string, string> = {};
  for (const column of columns) row[column.label] = recordValue(record, column.key);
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
    categories[category.feature] = (category.records ?? []).map((record) =>
      toExportRow(record, columnsFor(category))
    );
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
    ...V2_COLUMNS.map((column) => column.label),
    ...HEAT_EXTRA.map((column) => column.label)
  ];
  const lines = [headers.map(csvCell).join(",")];
  for (const category of result.categories ?? []) {
    for (const record of category.records ?? []) {
      lines.push(
        [
          String(info["标准名称"] ?? ""),
          String(info["标准编号"] ?? ""),
          category.feature,
          ...V2_COLUMNS.map((column) => recordValue(record, column.key)),
          ...HEAT_EXTRA.map((column) => recordValue(record, column.key))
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
      .trim() || "抽取结果"
  );
}

export function V2ResultView({
  result,
  filename = "",
  quality,
  documentId = ""
}: {
  result: V2Result;
  filename?: string;
  quality?: V2Quality;
  documentId?: string;
}) {
  const [pdfPage, setPdfPage] = useState(1);
  const standard = result.standard_info ?? {};
  const categories = (result.categories ?? []).filter(
    (category) => (category.records ?? []).length > 0
  );
  const summary = result.summary;
  const qualityData = quality ?? result.quality;
  const provenance = qualityData?.provenance_coverage;

  function exportJson() {
    const payload = buildV2Export(result);
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: "application/json;charset=utf-8"
    });
    downloadBlob(blob, `${exportBaseName(filename)}-${fileTimestamp(new Date())}.json`);
  }

  function exportCsv() {
    const blob = new Blob([buildV2Csv(result)], {
      type: "text/csv;charset=utf-8"
    });
    downloadBlob(blob, `${exportBaseName(filename)}-${fileTimestamp(new Date())}.csv`);
  }

  return (
    <div className="grid items-start gap-4 xl:grid-cols-[0.95fr_1.05fr]">
      <Card className="flex min-w-0 flex-col overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-2.5">
          <div>
            <h3 className="text-sm font-semibold">PDF 原文</h3>
            <p className="truncate text-xs text-muted-foreground">{filename || "标准原文"}</p>
          </div>
          {documentId ? (
            <a
              href={documentsApi.fileUrl(documentId)}
              target="_blank"
              rel="noreferrer"
              className="text-xs font-medium text-primary-strong hover:underline"
            >
              新窗口
            </a>
          ) : null}
        </div>
        {documentId ? (
          <PdfPage
            fileUrl={documentsApi.fileUrl(documentId)}
            pageNo={pdfPage}
            onPageChange={setPdfPage}
            bbox={null}
            label=""
          />
        ) : null}
      </Card>

      <div className="min-w-0 space-y-3">
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 px-4 py-2.5">
          <div className="min-w-0">
            <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-primary-strong">
              抽取结果
            </p>
            <div className="mt-0.5 flex min-w-0 items-baseline gap-2">
              <h3 className="truncate text-sm font-semibold text-foreground">
                {String(standard["标准名称"] ?? "") || "未识别标准名称"}
              </h3>
              <span className="shrink-0 font-mono text-[11px] text-muted-foreground">
                {String(standard["标准编号"] ?? "") || "—"}
              </span>
            </div>
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
            <span>
              记录 <b className="text-foreground">{summary?.total_records ?? 0}</b>
            </span>
            <span>
              类别 <b className="text-foreground">{categories.length}</b>
            </span>
            <span>
              溯源 <b className="text-foreground">{formatPercent(provenance)}</b>
            </span>
            <Button
              size="sm"
              variant="secondary"
              icon={<Download className="h-3.5 w-3.5" />}
              onClick={exportJson}
            >
              JSON
            </Button>
            <Button
              size="sm"
              variant="secondary"
              icon={<Download className="h-3.5 w-3.5" />}
              onClick={exportCsv}
            >
              CSV
            </Button>
          </div>
        </div>
      </Card>

      {categories.length === 0 ? (
        <Card>
          <EmptyState
            title="没有检测项目记录"
            description="抽取结果中没有任何类别记录"
          />
        </Card>
      ) : (
        categories.map((category) => (
          <CategoryCard key={category.feature} category={category} />
        ))
      )}
      </div>
    </div>
  );
}

function CategoryCard({ category }: { category: V2CategoryResult }) {
  const [open, setOpen] = useState(false);
  const records = category.records ?? [];
  const columns = columnsFor(category);

  return (
    <Card className="overflow-hidden">
      <button
        type="button"
        className="flex w-full flex-wrap items-center gap-2 px-4 py-2.5 text-left transition-colors hover:bg-muted/40"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
      >
        {open ? (
          <ChevronDown className="h-4 w-4 shrink-0 text-muted-foreground" />
        ) : (
          <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground" />
        )}
        <span className="text-sm font-medium">{category.feature}</span>
        <Badge tone="info">{records.length} 条记录</Badge>
        <Badge tone="neutral">命中 {category.hit_count ?? 0}</Badge>
      </button>
      {open ? (
        records.length === 0 ? (
          <p className="border-t border-border px-4 py-5 text-center text-xs text-muted-foreground">
            该类别没有可展示的记录
          </p>
        ) : (
          <Table className="max-h-[560px] overflow-auto" tableClassName="min-w-max">
            <TableHead>
              <TableRow>
                {columns.map((column) => (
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
                  {columns.map((column) => {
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
        )
      ) : null}
    </Card>
  );
}
