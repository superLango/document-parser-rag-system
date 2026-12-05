import { useQuery } from "@tanstack/react-query";
import { AlertCircle, FileSearch, Loader2, ShieldCheck } from "lucide-react";
import { useParams, useSearchParams } from "react-router-dom";

import { integrationApi, type IntegrationTaskView } from "../api/integration";
import { Badge, Card, CardContent } from "../components/ui/primitives";
import ExtractionPage from "./ExtractionPage";

function statusLabel(task: IntegrationTaskView): {
  text: string;
  tone: "neutral" | "info" | "success" | "warning" | "danger";
} {
  if (task.ocr_status === "failed") return { text: "OCR 失败", tone: "danger" };
  if (task.extract_status === "failed") return { text: "解析失败", tone: "danger" };
  if (task.extract_status === "completed") return { text: "解析完成", tone: "success" };
  if (task.extract_status === "running") return { text: "结构化解析中", tone: "info" };
  if (task.ocr_status === "processing") return { text: "OCR 解析中", tone: "info" };
  return { text: "排队中", tone: "warning" };
}

/**
 * 一站式审核页。
 *
 * 参数兼容一站式对接接口：
 * - /integration/review/:taskId
 * - /integration/review?task_id=...
 * - /integration/review?document_id=...&run_id=...
 *
 * task_id 存在时通过一站式接口解析出 document_id；
 * 只有 document_id/run_id 时直接进入审核详情。
 */
export default function IntegrationReviewPage() {
  const params = useParams<{ taskId?: string }>();
  const [searchParams] = useSearchParams();
  const taskId = params.taskId || searchParams.get("task_id") || "";
  const documentIdParam =
    searchParams.get("document_id") || searchParams.get("documentId") || "";
  const runId = searchParams.get("run_id") || searchParams.get("run") || "";

  const statusQuery = useQuery({
    queryKey: ["integration-review", taskId],
    queryFn: () => integrationApi.status(taskId),
    enabled: Boolean(taskId),
    retry: 1,
    refetchInterval: (query) => {
      const data = query.state.data as IntegrationTaskView | undefined;
      if (!data) return 2500;
      return data.ocr_status === "completed" && data.extract_status === "completed"
        ? false
        : 2500;
    }
  });

  const task = statusQuery.data;
  const documentId = task?.document_id || documentIdParam;
  const meta = task ? statusLabel(task) : null;

  return (
    <div className="h-dvh overflow-y-auto bg-background-soft">
      <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-border/80 bg-card/90 px-4 backdrop-blur-md sm:px-6">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500 to-teal-600 text-white shadow-soft">
            <FileSearch className="h-4.5 w-4.5" strokeWidth={1.8} />
          </div>
          <div className="min-w-0">
            <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-primary-strong">
              HansonDOC
            </p>
            <h1 className="truncate text-base font-semibold leading-tight">标准审核</h1>
          </div>
        </div>
        <div className="flex min-w-0 items-center gap-2">
          {task?.filename ? (
            <span className="hidden max-w-[360px] truncate text-xs text-muted-foreground md:inline">
              {task.filename}
            </span>
          ) : null}
          {meta ? <Badge tone={meta.tone}>{meta.text}</Badge> : null}
          <span className="hidden items-center gap-1 rounded-full border border-border bg-card px-2.5 py-1 text-[11px] text-muted-foreground sm:flex">
            <ShieldCheck className="h-3.5 w-3.5" />
            审核页面
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-[1680px] p-4 sm:p-6 lg:p-8">
        {!taskId && !documentIdParam ? (
          <Card>
            <CardContent className="space-y-2 py-16 text-center">
              <AlertCircle className="mx-auto h-8 w-8 text-muted-foreground" />
              <p className="text-sm font-medium text-foreground">缺少审核参数</p>
              <p className="text-xs text-muted-foreground">
                请传入 task_id，或 document_id / run_id。
              </p>
            </CardContent>
          </Card>
        ) : statusQuery.isError && !documentIdParam ? (
          <Card>
            <CardContent className="space-y-2 py-16 text-center">
              <AlertCircle className="mx-auto h-8 w-8 text-danger" />
              <p className="text-sm font-medium text-foreground">无法加载审核任务</p>
              <p className="text-xs text-muted-foreground">
                {(statusQuery.error as Error)?.message || "任务不存在或服务暂不可用"}
              </p>
            </CardContent>
          </Card>
        ) : documentId ? (
          <ExtractionPage documentIdOverride={documentId} runIdOverride={runId || undefined} />
        ) : (
          <Card>
            <CardContent className="flex items-center gap-3 py-16 text-sm text-muted-foreground">
              <Loader2 className="h-5 w-5 animate-spin" />
              正在准备审核页面…
            </CardContent>
          </Card>
        )}
      </main>
    </div>
  );
}
