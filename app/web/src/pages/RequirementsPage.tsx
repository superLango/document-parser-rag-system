import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ListChecks, RefreshCcw, Save } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { apiRequest } from "../api/client";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  PageHeader,
  Skeleton
} from "../components/ui/primitives";
import { Select } from "../components/ui/form";
import { useToast } from "../components/ui/toast";

type Stage = "evidence" | "plan" | "supplement" | "execute";

const STAGES: Array<{ id: Stage; label: string; hint: string }> = [
  { id: "evidence", label: "取证（S4）", hint: "类别线索：aliases / cues / excludes" },
  { id: "plan", label: "计划（B1）", hint: "类别硬要求：take / need / forbid / 温度范围 / 关键词" },
  { id: "supplement", label: "补充（B2）", hint: "方法/字段补充覆盖（method_overrides）" },
  { id: "execute", label: "执行（S6）", hint: "执行层规则由代码统一约束，这里只读" }
];

type CategoryEntry = { category: string };
type RequirementResponse = { stage: string; category: string; value: Record<string, unknown> };

export function RequirementsPage() {
  const queryClient = useQueryClient();
  const { push } = useToast();
  const [stage, setStage] = useState<Stage>("plan");
  const [category, setCategory] = useState("化学成分");
  const [text, setText] = useState("");
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState("");

  const categoriesQuery = useQuery({
    queryKey: ["v30-vocab-categories"],
    queryFn: () =>
      apiRequest<{ entries: CategoryEntry[]; total: number }>(
        "/v30/vocab?type=category&limit=500"
      )
  });

  const requirementQuery = useQuery({
    queryKey: ["v30-requirement", stage, category],
    queryFn: () =>
      apiRequest<RequirementResponse>(
        `/v30/requirements?stage=${stage}&category=${encodeURIComponent(category)}`
      ),
    enabled: Boolean(category) && stage !== "execute",
    retry: false
  });

  useEffect(() => {
    if (!requirementQuery.data) return;
    setText(JSON.stringify(requirementQuery.data.value ?? {}, null, 2));
    setDirty(false);
    setError("");
  }, [requirementQuery.data]);

  useEffect(() => {
    if (!categoriesQuery.data?.entries?.length) return;
    if (!categoriesQuery.data.entries.some((item) => item.category === category)) {
      setCategory(categoriesQuery.data.entries[0].category);
    }
  }, [categoriesQuery.data, category]);

  const saveMutation = useMutation({
    mutationFn: async () => {
      let value: Record<string, unknown>;
      try {
        value = JSON.parse(text || "{}") as Record<string, unknown>;
      } catch (parseError) {
        throw new Error(`JSON 解析失败：${(parseError as Error).message}`);
      }
      return apiRequest<{ updated: number }>("/v30/requirements", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ stage, category, value })
      });
    },
    onSuccess: (result) => {
      setDirty(false);
      push("success", "特殊要求已保存", `更新 ${result.updated} 条，下一次运行即生效`);
      void queryClient.invalidateQueries({ queryKey: ["v30-requirement", stage, category] });
    },
    onError: (mutationError: Error) => {
      setError(mutationError.message);
      push("error", "保存失败", mutationError.message);
    }
  });

  const categories = categoriesQuery.data?.entries ?? [];
  const stageMeta = useMemo(() => STAGES.find((item) => item.id === stage), [stage]);

  return (
    <div className="animate-fade-up space-y-4">
      <PageHeader
        eyebrow="数据"
        title="特殊要求"
        description="按正式阶段与类别维护：取证 S4 / 计划 B1 / 补充 B2 / 执行 S6；保存后直接写入 v30 配置，下一次运行生效。"
        actions={
          <Button
            variant="secondary"
            onClick={() => void requirementQuery.refetch()}
            disabled={requirementQuery.isFetching}
          >
            <RefreshCcw className="h-4 w-4" />
            刷新
          </Button>
        }
      />

      <Card>
        <CardHeader
          title="阶段与类别"
          description={stageMeta?.hint}
          actions={
            requirementQuery.data ? (
              <Badge tone="neutral">{category}</Badge>
            ) : null
          }
        />
        <div className="flex flex-wrap items-end gap-3 px-5 py-4">
          <div className="min-w-[220px]">
            <label className="mb-1 block text-xs text-muted-foreground">类别</label>
            <Select
              value={category}
              onChange={(event) => setCategory(event.target.value)}
            >
              {categories.map((item) => (
                <option key={item.category} value={item.category}>
                  {item.category}
                </option>
              ))}
            </Select>
          </div>
          <div className="flex flex-wrap gap-1 rounded-lg border border-border bg-background-soft p-0.5">
            {STAGES.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setStage(item.id)}
                className={`rounded-md px-3 py-1.5 text-xs ${
                  stage === item.id ? "bg-card shadow-soft" : "text-muted-foreground"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>
      </Card>

      {stage === "execute" ? (
        <EmptyState
          title="执行层只读"
          description="S6 的过滤、算子、矩阵/长表行为由代码统一约束（维护文档 L6），不在前端改写。"
        />
      ) : requirementQuery.isLoading ? (
        <Skeleton className="h-48 w-full" />
      ) : requirementQuery.isError ? (
        <EmptyState
          title="加载失败"
          description={(requirementQuery.error as Error)?.message ?? "请稍后重试"}
        />
      ) : (
        <Card>
          <CardHeader
            title={`${category} · ${stageMeta?.label ?? stage}`}
            description="JSON 可直接编辑；保存后写入对应 v30 文件（category_cues / rules.yaml / method_overrides）。"
            actions={
              <div className="flex items-center gap-2">
                {dirty ? <Badge tone="warning">未保存</Badge> : null}
                <Button
                  onClick={() => saveMutation.mutate()}
                  disabled={saveMutation.isPending || !dirty}
                >
                  <Save className="h-4 w-4" />
                  保存
                </Button>
              </div>
            }
          />
          <div className="px-5 py-4">
            <textarea
              className="min-h-[320px] w-full rounded-lg border border-border bg-background-soft p-3 font-mono text-[12px] leading-relaxed"
              value={text}
              onChange={(event) => {
                setText(event.target.value);
                setDirty(true);
              }}
              spellCheck={false}
            />
            {error ? <p className="mt-2 text-xs text-danger">{error}</p> : null}
            <p className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
              <ListChecks className="h-3.5 w-3.5" />
              保存即写入文件；流程按文件 mtime 读取，下一次运行生效。
            </p>
          </div>
        </Card>
      )}
    </div>
  );
}

export default RequirementsPage;
