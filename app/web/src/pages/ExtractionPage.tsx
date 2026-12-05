import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Ban,
  Download,
  FileText,
  MessageSquarePlus,
  RefreshCcw,
  RotateCcw,
  ShieldCheck
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";

import { ApiError } from "../api/client";
import { documentsApi } from "../api/documents";
import { runsApi } from "../api/runs";
import type { OcrPayload, RecordItem, SandboxResult } from "../api/types";
import { pickDefaultProfile, v2Api } from "../api/v2";
import { CrossStandardPanel } from "../components/cross-standard/CrossStandardPanel";
import { FeedbackPanel } from "../components/feedback/FeedbackPanel";
import { FeedbackDialog } from "../components/feedback/FeedbackDialog";
import { ResultJson } from "../components/result/ResultJson";
import { ResultTable } from "../components/result/ResultTable";
import { V2ResultView } from "../components/result/V2Result";
import { RunTimelineView } from "../components/timeline/RunTimeline";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  EmptyState,
  PageHeader,
  Skeleton
} from "../components/ui/primitives";
import { Select } from "../components/ui/form";
import { Tabs, type TabItem } from "../components/ui/tabs";
import { useToast } from "../components/ui/toast";
import { RUN_TERMINAL, runStatusMeta } from "../lib/status";
import { formatBytes, formatDateTime, formatPercent } from "../lib/utils";
import {
  buildResultCsv,
  downloadBlob,
  resultCsvFilename
} from "../lib/resultExport";

type ExtractionPageProps = {
  /** 一站式解析页从对接任务解析出 document_id 后复用同一套解析详情。 */
  documentIdOverride?: string;
  /** 审核页可直接指定 run；不传时沿用最新一次 run。 */
  runIdOverride?: string;
};

export default function ExtractionPage({ documentIdOverride, runIdOverride }: ExtractionPageProps = {}) {
  const { documentId: routeDocumentId = "" } = useParams();
  const documentId = documentIdOverride || routeDocumentId;
  const [searchParams, setSearchParams] = useSearchParams();
  const { push } = useToast();
  const queryClient = useQueryClient();

  const [tab, setTab] = useState("v2");
  const [view, setView] = useState<"table" | "json">("table");
  const [selectedRunId, setSelectedRunId] = useState(
    runIdOverride || searchParams.get("run") || ""
  );
  const [feedbackSeed, setFeedbackSeed] = useState<{
    measure: string;
    description: string;
  } | null>(null);
  const [manualFeedbackOpen, setManualFeedbackOpen] = useState(false);
  const [exporting, setExporting] = useState(false);

  const documentQuery = useQuery({
    queryKey: ["document", documentId],
    queryFn: () => documentsApi.get(documentId),
    enabled: Boolean(documentId)
  });

  const runsQuery = useQuery({
    queryKey: ["runs", documentId],
    queryFn: async () => {
      const all = await runsApi.list();
      return all.filter((run) => run.document_id === documentId);
    },
    enabled: Boolean(documentId),
    refetchInterval: (query) => {
      const data = query.state.data as { status: string }[] | undefined;
      return data?.some((run) => !RUN_TERMINAL.has(run.status)) ? 1500 : false;
    }
  });

  const profilesQuery = useQuery({
    queryKey: ["extraction-profiles"],
    queryFn: v2Api.listProfiles,
    staleTime: 60_000
  });

  const runs = useMemo(() => runsQuery.data ?? [], [runsQuery.data]);
  const runVersions = useMemo(() => {
    const ascending = [...runs].sort(
      (left, right) =>
        new Date(left.created_at).getTime() - new Date(right.created_at).getTime()
    );
    return new Map(ascending.map((run, index) => [run.id, index + 1]));
  }, [runs]);

  useEffect(() => {
    if (runs.length === 0) return;
    if (!selectedRunId || !runs.some((run) => run.id === selectedRunId)) {
      setSelectedRunId(runs[0].id);
    }
  }, [runs, selectedRunId]);

  const selectedRun = runs.find((run) => run.id === selectedRunId) ?? null;
  const runId = selectedRun?.id ?? "";
  const terminal = selectedRun ? RUN_TERMINAL.has(selectedRun.status) : false;
  const ocrReady =
    selectedRun !== null &&
    selectedRun.status !== "RECEIVED" &&
    selectedRun.status !== "OCR_RUNNING";

  // V2 结果：仅终态运行查询；404/501 时按「暂不可用」降级，不阻塞页面。
  const v2Query = useQuery({
    queryKey: ["v2-result", runId],
    queryFn: () => v2Api.result(runId),
    enabled: Boolean(runId) && terminal,
    retry: false
  });
  // v2-result 未内嵌 quality 时才单独请求质量接口。
  const qualityQuery = useQuery({
    queryKey: ["v2-quality", runId],
    queryFn: () => v2Api.quality(runId),
    enabled:
      Boolean(runId) &&
      terminal &&
      Boolean(v2Query.data) &&
      !v2Query.data?.quality,
    retry: false
  });

  const tabs = useMemo<TabItem[]>(() => {
    const items: TabItem[] = [{ id: "v2", label: "V2结果" }];
    if (!v2Query.data) items.push({ id: "result", label: "结果" });
    items.push(
      { id: "cross", label: "跨标准" },
      { id: "feedback", label: "反馈" },
      { id: "timeline", label: "时间线" },
      { id: "ocr", label: "OCR" }
    );
    return items;
  }, [v2Query.data]);

  // GET v2-result 成功时默认切到 V2 结果页签（只自动切换一次，不覆盖用户手动选择）。
  const v2AutoSelected = useRef(false);
  useEffect(() => {
    if (!v2Query.data || v2AutoSelected.current) return;
    v2AutoSelected.current = true;
    setTab("v2");
  }, [v2Query.data]);

  const v2Unavailable =
    v2Query.error instanceof ApiError &&
    (v2Query.error.status === 404 || v2Query.error.status === 501);

  const resultQuery = useQuery({
    queryKey: ["result", runId],
    queryFn: () => runsApi.result(runId),
    enabled: Boolean(runId) && terminal && !v2Query.data
  });
  const recordsQuery = useQuery({
    queryKey: ["records", runId],
    queryFn: () => runsApi.records(runId),
    enabled: Boolean(runId) && terminal && !v2Query.data,
    retry: false
  });
  const ocrQuery = useQuery({
    queryKey: ["ocr", runId],
    queryFn: () => runsApi.ocr(runId),
    enabled: Boolean(runId) && ocrReady,
    retry: false
  });
  const timelineQuery = useQuery({
    queryKey: ["timeline", runId],
    queryFn: () => runsApi.timeline(runId),
    enabled: Boolean(runId),
    // SSE 为主，轮询仅作为连接失败时的兜底。
    refetchInterval: terminal ? false : 5000
  });

  useEffect(() => {
    if (!runId || terminal) return;
    let timer: number | undefined;
    const stop = runsApi.subscribeEvents(runId, 0, () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        void queryClient.invalidateQueries({ queryKey: ["timeline", runId] });
        void queryClient.invalidateQueries({ queryKey: ["runs", documentId] });
      }, 150);
    });
    return () => {
      window.clearTimeout(timer);
      stop();
    };
  }, [runId, terminal, documentId, queryClient]);

  const runMutation = useMutation({
    mutationFn: () =>
      documentsApi.createRun(documentId, {
        engine: "v2",
        profileId: pickDefaultProfile(profilesQuery.data ?? [])?.id
      }),
    onSuccess: (run) => {
      push("success", "V2 解析已开始", `运行 ${run.id.slice(0, 8)}`);
      setSelectedRunId(run.id);
      setSearchParams({ run: run.id }, { replace: true });
      void queryClient.invalidateQueries({ queryKey: ["runs", documentId] });
    },
    onError: (error: Error) => push("error", "发起解析失败", error.message)
  });

  const cancelMutation = useMutation({
    mutationFn: () => runsApi.cancel(runId),
    onSuccess: () => {
      push("info", "已请求取消");
      void queryClient.invalidateQueries({ queryKey: ["runs", documentId] });
    },
    onError: (error: Error) => push("error", "取消失败", error.message)
  });

  const approveMutation = useMutation({
    mutationFn: () => runsApi.approve(runId),
    onSuccess: () => {
      push("success", "已确认结果");
      void queryClient.invalidateQueries({ queryKey: ["runs", documentId] });
    },
    onError: (error: Error) => push("error", "确认失败", error.message)
  });

  function selectRun(value: string) {
    setSelectedRunId(value);
    setSearchParams({ run: value }, { replace: true });
  }

  function feedbackFor(record: RecordItem, measure: string) {
    setFeedbackSeed({
      measure,
      description: `${record.grade} 的 ${measure} 抽取有误`
    });
    setTab("feedback");
  }

  async function exportResult(currentRecords: RecordItem[]) {
    if (!currentRecords.length) {
      push("error", "暂无可导出的结构化结果");
      return;
    }
    const filename = documentQuery.data?.filename || "解析结果";
    setExporting(true);
    try {
      const csv = buildResultCsv(
        currentRecords,
        filename,
        ocrQuery.data?.markdown ?? ""
      );
      const target = resultCsvFilename(filename);
      downloadBlob(new Blob([csv], { type: "text/csv;charset=utf-8" }), target);
      push("success", "导出完成", target);
    } finally {
      setExporting(false);
    }
  }

  const result = resultQuery.data?.result ?? null;
  const records = recordsQuery.data?.records ?? [];
  // V2 运行没有配方绑定；旧版结果也不再向反馈模块暴露配方相关字段。
  const recipeId = "";
  const statusMeta = selectedRun ? runStatusMeta(selectedRun.status) : null;

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="标准拆分"
        title={documentQuery.data?.filename ?? "解析详情"}
        description={
          documentQuery.data
            ? `${formatBytes(documentQuery.data.size)} · 上传于 ${formatDateTime(
                documentQuery.data.created_at
              )}`
            : undefined
        }
        actions={
          <>
            <Select
              value={selectedRunId}
              onChange={(event) => selectRun(event.target.value)}
              className="w-56"
              aria-label="选择运行"
            >
              {runs.length === 0 ? <option value="">暂无运行</option> : null}
              {runs.map((run) => (
                <option key={run.id} value={run.id}>
                  v{runVersions.get(run.id) ?? "?"} · {formatDateTime(run.created_at)}
                </option>
              ))}
            </Select>
            <Button
              variant="secondary"
              icon={<Download className="h-4 w-4" />}
              loading={exporting}
              disabled={!terminal || records.length === 0}
              onClick={() => void exportResult(records)}
            >
              导出
            </Button>
            <Button
              variant="secondary"
              icon={<RotateCcw className="h-4 w-4" />}
              loading={runMutation.isPending}
              onClick={() => runMutation.mutate()}
            >
              重新解析
            </Button>
            {selectedRun?.status === "HUMAN_REVIEW" ? (
              <Button
                icon={<ShieldCheck className="h-4 w-4" />}
                loading={approveMutation.isPending}
                onClick={() => approveMutation.mutate()}
              >
                确认结果
              </Button>
            ) : null}
            {selectedRun && !terminal ? (
              <Button
                variant="secondary"
                icon={<Ban className="h-4 w-4" />}
                loading={cancelMutation.isPending}
                onClick={() => cancelMutation.mutate()}
              >
                取消
              </Button>
            ) : null}
          </>
        }
      />

      {selectedRun ? (
        <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
          {statusMeta ? (
            <Badge tone={statusMeta.tone} dot>
              {statusMeta.label}
            </Badge>
          ) : null}
          <span>v{runVersions.get(selectedRun.id) ?? "?"}</span>
          <span>阶段 {selectedRun.stage}</span>
          {selectedRun.started_at && selectedRun.finished_at ? (
            <span>
              耗时{" "}
              {(
                (new Date(selectedRun.finished_at).getTime() -
                  new Date(selectedRun.started_at).getTime()) /
                1000
              ).toFixed(1)}{" "}
              s
            </span>
          ) : null}
          {selectedRun.error_code ? (
            <Badge tone="danger">{selectedRun.error_code}</Badge>
          ) : null}
        </div>
      ) : null}

      <Tabs items={tabs} active={tab} onChange={setTab} className="mb-4" />

      {!selectedRun ? (
        <Card>
          <EmptyState
            title="还没有运行"
            description="点击「重新解析」创建第一个运行"
            action={
              <Button onClick={() => runMutation.mutate()} loading={runMutation.isPending}>
                发起解析
              </Button>
            }
          />
        </Card>
      ) : null}

      {tab === "v2" && selectedRun ? (
        !terminal ? (
          <Card>
            <EmptyState
              title="解析进行中"
              description="V2 运行完成后自动展示检测项目结果"
              action={<FileText className="mx-auto h-8 w-8 text-primary" />}
            />
          </Card>
        ) : v2Query.isLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-64 w-full" />
          </div>
        ) : v2Query.isError ? (
          <Card>
            <EmptyState
              title={v2Unavailable ? "V2 结果暂不可用" : "V2 结果加载失败"}
              description={
                v2Unavailable
                  ? "当前运行没有 V2 结果（接口返回 404/501）。可切换到「结果」页签查看旧版结果，或等待后端 V2 接口就绪。"
                  : v2Query.error.message
              }
              action={
                <Button
                  variant="secondary"
                  icon={<RefreshCcw className="h-4 w-4" />}
                  onClick={() => void v2Query.refetch()}
                >
                  重试
                </Button>
              }
            />
          </Card>
        ) : v2Query.data ? (
          <V2ResultView
            result={v2Query.data}
            filename={documentQuery.data?.filename ?? ""}
            quality={v2Query.data.quality ?? qualityQuery.data}
          />
        ) : null
      ) : null}

      {tab === "result" && selectedRun && !v2Query.data ? (
        <ResultTab
          documentId={documentId}
          view={view}
          onView={setView}
          terminal={terminal}
          records={records}
          loading={recordsQuery.isLoading}
          error={recordsQuery.isError ? recordsQuery.error.message : ""}
          result={result}
          filename={documentQuery.data?.filename ?? ""}
          markdown={ocrQuery.data?.markdown ?? ""}
          onFeedback={feedbackFor}
          onNewFeedback={() => setManualFeedbackOpen(true)}
          onRetry={() => void recordsQuery.refetch()}
        />
      ) : null}

      {tab === "cross" && selectedRun ? (
        <CrossStandardPanel documentId={documentId} runId={selectedRun.id} />
      ) : null}

      {tab === "feedback" && selectedRun ? (
        <FeedbackPanel
          documentId={documentId}
          runId={selectedRun.id}
          recipeId={recipeId}
          seed={feedbackSeed}
          onSeedConsumed={() => setFeedbackSeed(null)}
        />
      ) : null}

      {tab === "timeline" && selectedRun ? (
        timelineQuery.isLoading ? (
          <Skeleton className="h-64 w-full" />
        ) : timelineQuery.isError || !timelineQuery.data ? (
          <Card>
            <EmptyState
              title="时间线加载失败"
              description={timelineQuery.error?.message}
            />
          </Card>
        ) : (
          <RunTimelineView timeline={timelineQuery.data} />
        )
      ) : null}

      {tab === "ocr" && selectedRun ? (
        ocrQuery.isLoading ? (
          <Skeleton className="h-64 w-full" />
        ) : ocrQuery.isError || !ocrQuery.data ? (
          <Card>
            <EmptyState
              title="OCR 结果加载失败"
              description={ocrQuery.error?.message}
              action={
                <Button variant="secondary" onClick={() => void ocrQuery.refetch()}>
                  重试
                </Button>
              }
            />
          </Card>
        ) : (
          <OcrTab payload={ocrQuery.data} />
        )
      ) : null}

      {selectedRun ? (
        <FeedbackDialog
          open={manualFeedbackOpen}
          runId={runId}
          recipeId={recipeId}
          onClose={() => setManualFeedbackOpen(false)}
          onCreated={() => {
            void queryClient.invalidateQueries({
              queryKey: ["feedback", documentId]
            });
            setTab("feedback");
          }}
        />
      ) : null}
    </div>
  );
}

function ResultTab({
  documentId,
  view,
  onView,
  terminal,
  records,
  loading,
  error,
  result,
  filename,
  markdown,
  onFeedback,
  onNewFeedback,
  onRetry
}: {
  documentId: string;
  view: "table" | "json";
  onView: (value: "table" | "json") => void;
  terminal: boolean;
  records: RecordItem[];
  loading: boolean;
  error: string;
  result: SandboxResult | null;
  filename: string;
  markdown: string;
  onFeedback: (record: RecordItem, measure: string) => void;
  onNewFeedback: () => void;
  onRetry: () => void;
}) {
  return (
    <div className="grid items-start gap-4 xl:grid-cols-2">
      <Card className="min-w-0 overflow-hidden xl:sticky xl:top-20">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-5 py-3">
          <div>
            <h3 className="text-sm font-semibold">原文</h3>
            <p className="text-xs text-muted-foreground">{filename || "标准原文"}</p>
          </div>
          <a
            href={documentsApi.fileUrl(documentId)}
            target="_blank"
            rel="noreferrer"
            className="text-xs font-medium text-primary-strong hover:underline"
          >
            新窗口打开
          </a>
        </div>
        <iframe
          src={`${documentsApi.fileUrl(documentId)}#navpanes=0`}
          title="标准原文"
          className="h-[calc(100vh-260px)] min-h-[520px] w-full bg-white"
        />
      </Card>

      <Card className="min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-5 py-3">
          <div>
            <h3 className="text-sm font-semibold">结构化结果</h3>
            <p className="text-xs text-muted-foreground">
              {terminal ? `${records.length} 条记录` : "解析进行中"}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="secondary"
              icon={<MessageSquarePlus className="h-3.5 w-3.5" />}
              onClick={onNewFeedback}
            >
              新建反馈
            </Button>
            <div className="flex items-center gap-1 rounded-lg border border-border bg-background-soft p-0.5">
              <button
                type="button"
                className={`rounded-md px-2.5 py-1 text-xs ${
                  view === "table" ? "bg-card shadow-soft" : "text-muted-foreground"
                }`}
                onClick={() => onView("table")}
              >
                表格
              </button>
              <button
                type="button"
                className={`rounded-md px-2.5 py-1 text-xs ${
                  view === "json" ? "bg-card shadow-soft" : "text-muted-foreground"
                }`}
                onClick={() => onView("json")}
              >
                JSON
              </button>
            </div>
          </div>
        </div>
        {!terminal ? (
          <div className="p-5">
            <EmptyState
              title="解析进行中"
              description="运行完成后自动展示结果，无需刷新页面"
              action={<FileText className="mx-auto h-8 w-8 text-primary" />}
            />
          </div>
        ) : loading ? (
          <div className="space-y-3 p-5">
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-2/3" />
          </div>
        ) : error ? (
          <div className="p-5">
            <EmptyState
              title="结果加载失败"
              description={error}
              action={
                <Button
                  variant="secondary"
                  icon={<RefreshCcw className="h-4 w-4" />}
                  onClick={onRetry}
                >
                  重试
                </Button>
              }
            />
          </div>
        ) : view === "table" ? (
          <ResultTable
            records={records}
            filename={filename}
            markdown={markdown}
            onFeedback={onFeedback}
          />
        ) : (
          <div className="p-4">
            <ResultJson value={{ result, records }} />
          </div>
        )}
      </Card>
    </div>
  );
}

function OcrTab({ payload }: { payload: OcrPayload }) {
  const pages = payload.pages ?? [];
  const warnings = payload.warnings ?? [];
  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3 text-xs text-muted-foreground">
          <Badge tone="info">{payload.backend || "OCR"}</Badge>
          <span>{pages.length} 页</span>
          <span>质量 {formatPercent(payload.quality)}</span>
          {warnings.length ? (
            <Badge tone="warning">{warnings.length} 条警告</Badge>
          ) : null}
        </CardContent>
      </Card>
      <Card className="overflow-hidden">
        <CardHeader
          title="OCR Markdown"
          description="页级识别文本，可用于核对原文与表格结构"
        />
        <pre className="max-h-[640px] overflow-auto whitespace-pre-wrap px-5 py-4 font-mono text-[12px] leading-relaxed text-foreground">
          {payload.markdown || "（无 OCR 文本）"}
        </pre>
      </Card>
    </div>
  );
}
