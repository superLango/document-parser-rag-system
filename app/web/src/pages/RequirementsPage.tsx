import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ListChecks, RefreshCcw, RotateCcw, Save } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import {
  pickDefaultProfile,
  v2Api,
  type RequirementEntry,
  type RequirementType
} from "../api/v2";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  PageHeader,
  Skeleton
} from "../components/ui/primitives";
import { Input, Select } from "../components/ui/form";
import { Tabs } from "../components/ui/tabs";
import { useToast } from "../components/ui/toast";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow
} from "../components/ui/table";
import { SEVERITY_META } from "../lib/status";

const TABS: Array<{ id: RequirementType; label: string }> = [
  { id: "evidence", label: "取证段" },
  { id: "plan", label: "计划段" },
  { id: "shared", label: "公共段" },
  { id: "cross", label: "跨标准" }
];

type RowRef = { entry: RequirementEntry; index: number };

function SeverityBadge({ severity }: { severity: string }) {
  const meta = SEVERITY_META[severity] ?? {
    label: severity || "—",
    tone: "neutral" as const
  };
  return <Badge tone={meta.tone}>{meta.label}</Badge>;
}

function EnabledSwitch({
  enabled,
  onChange
}: {
  enabled: boolean;
  onChange: (enabled: boolean) => void;
}) {
  return (
    <label className="flex items-center gap-2 pt-2 text-xs font-medium">
      <input
        type="checkbox"
        className="h-4 w-4 rounded border-border accent-emerald-600"
        checked={enabled}
        onChange={(event) => onChange(event.target.checked)}
      />
      {enabled ? "启用" : "停用"}
    </label>
  );
}

function CategoryGroup({
  category,
  rows,
  onUpdate
}: {
  category: string;
  rows: RowRef[];
  onUpdate: (index: number, patch: Partial<RequirementEntry>) => void;
}) {
  return (
    <Card>
      <CardHeader
        title={
          <span className="flex flex-wrap items-center gap-2">
            {category}
            <Badge tone="info">{rows.length} 条</Badge>
          </span>
        }
        description="编辑规则文本与启用状态，保存后写回当前 Profile"
      />
      <div className="divide-y divide-border">
        {rows.map(({ entry, index }) => (
          <div
            key={`${entry.rule_id}-${index}`}
            className="grid gap-3 px-5 py-3 lg:grid-cols-[16rem_minmax(0,1fr)_auto] lg:items-start"
          >
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-mono text-xs font-medium">{entry.rule_id}</span>
                <SeverityBadge severity={entry.severity} />
              </div>
              <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-muted-foreground">
                <span>阶段 {entry.stage || "—"}</span>
                <span>·</span>
                <span>类型 {entry.kind || "—"}</span>
              </div>
            </div>
            <Input
              value={entry.text ?? ""}
              onChange={(event) => onUpdate(index, { text: event.target.value })}
              placeholder="规则文本"
              aria-label={`${entry.rule_id} 规则文本`}
            />
            <EnabledSwitch
              enabled={Boolean(entry.enabled)}
              onChange={(enabled) => onUpdate(index, { enabled })}
            />
          </div>
        ))}
      </div>
    </Card>
  );
}

function CrossRequirementsTable({
  rows,
  onUpdate
}: {
  rows: RowRef[];
  onUpdate: (index: number, patch: Partial<RequirementEntry>) => void;
}) {
  return (
    <Table tableClassName="min-w-max">
      <TableHead>
        <TableRow>
          <TableHeaderCell>类别</TableHeaderCell>
          <TableHeaderCell>规则 ID</TableHeaderCell>
          <TableHeaderCell>阶段</TableHeaderCell>
          <TableHeaderCell>类型</TableHeaderCell>
          <TableHeaderCell>严重度</TableHeaderCell>
          <TableHeaderCell className="min-w-[360px]">规则文本</TableHeaderCell>
          <TableHeaderCell>启用</TableHeaderCell>
        </TableRow>
      </TableHead>
      <TableBody>
        {rows.map(({ entry, index }) => (
          <TableRow key={`${entry.rule_id}-${index}`}>
            <TableCell className="whitespace-nowrap font-medium">
              {entry.category || "—"}
            </TableCell>
            <TableCell className="whitespace-nowrap font-mono text-xs">
              {entry.rule_id}
            </TableCell>
            <TableCell className="whitespace-nowrap text-xs text-muted-foreground">
              {entry.stage || "—"}
            </TableCell>
            <TableCell className="whitespace-nowrap text-xs text-muted-foreground">
              {entry.kind || "—"}
            </TableCell>
            <TableCell>
              <SeverityBadge severity={entry.severity} />
            </TableCell>
            <TableCell>
              <Input
                value={entry.text ?? ""}
                onChange={(event) => onUpdate(index, { text: event.target.value })}
                placeholder="规则文本"
                aria-label={`${entry.rule_id} 规则文本`}
              />
            </TableCell>
            <TableCell>
              <input
                type="checkbox"
                className="h-4 w-4 rounded border-border accent-emerald-600"
                checked={Boolean(entry.enabled)}
                onChange={(event) =>
                  onUpdate(index, { enabled: event.target.checked })
                }
                aria-label={`${entry.rule_id} 启用`}
              />
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

export default function RequirementsPage() {
  const { push } = useToast();
  const queryClient = useQueryClient();
  const [profileId, setProfileId] = useState("");
  const [type, setType] = useState<RequirementType>("evidence");
  const [draft, setDraft] = useState<RequirementEntry[]>([]);
  const [original, setOriginal] = useState<RequirementEntry[]>([]);

  const profilesQuery = useQuery({
    queryKey: ["extraction-profiles"],
    queryFn: v2Api.listProfiles,
    staleTime: 60_000
  });
  const profiles = useMemo(() => profilesQuery.data ?? [], [profilesQuery.data]);
  const defaultProfile = useMemo(() => pickDefaultProfile(profiles), [profiles]);
  const activeProfile = useMemo(
    () => profiles.find((profile) => profile.id === profileId) ?? defaultProfile,
    [profiles, profileId, defaultProfile]
  );
  const activeProfileId = activeProfile?.id ?? "";

  const query = useQuery({
    queryKey: ["requirements", activeProfileId, type],
    queryFn: () => v2Api.requirements(activeProfileId, type),
    enabled: Boolean(activeProfileId),
    retry: false
  });

  useEffect(() => {
    const entries = query.data?.entries ?? [];
    const copy = entries.map((entry) => ({ ...entry }));
    setDraft(copy);
    setOriginal(copy.map((entry) => ({ ...entry })));
  }, [query.data]);

  const dirty = useMemo(
    () => JSON.stringify(draft) !== JSON.stringify(original),
    [draft, original]
  );

  const groups = useMemo(() => {
    const map = new Map<string, RowRef[]>();
    draft.forEach((entry, index) => {
      const category = entry.category || "未分类";
      const rows = map.get(category) ?? [];
      rows.push({ entry, index });
      map.set(category, rows);
    });
    return [...map.entries()];
  }, [draft]);

  const crossRows = useMemo(
    () => draft.map((entry, index) => ({ entry, index })),
    [draft]
  );

  function updateEntry(index: number, patch: Partial<RequirementEntry>) {
    setDraft((previous) =>
      previous.map((entry, current) =>
        current === index ? { ...entry, ...patch } : entry
      )
    );
  }

  const saveMutation = useMutation({
    mutationFn: () => v2Api.saveRequirements(activeProfileId, draft),
    onSuccess: (result) => {
      push("success", "特殊要求已保存", `更新 ${result.updated ?? draft.length} 条`);
      setOriginal(draft.map((entry) => ({ ...entry })));
      setDraft((previous) => previous.map((entry) => ({ ...entry })));
      void queryClient.invalidateQueries({
        queryKey: ["requirements", activeProfileId, type]
      });
      void queryClient.invalidateQueries({ queryKey: ["extraction-profiles"] });
    },
    onError: (error: Error) => push("error", "保存失败", error.message)
  });

  const activeTabLabel = TABS.find((item) => item.id === type)?.label ?? type;
  const stats = activeProfile?.requirements_stats;

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="规则"
        title="特殊要求"
        description={
          activeProfile
            ? `${activeProfile.name} · v${activeProfile.version} · 取证 ${
                stats?.evidence ?? 0
              } / 计划 ${stats?.plan ?? 0} / 公共 ${stats?.shared ?? 0} / 跨标准 ${
                stats?.cross ?? 0
              }`
            : profilesQuery.isError
              ? "特殊要求 Profile 加载失败"
              : "选择解析 Profile 查看并维护各阶段特殊要求"
        }
        actions={
          <>
            <Select
              value={activeProfileId}
              onChange={(event) => setProfileId(event.target.value)}
              className="w-72"
              aria-label="选择 Profile"
              disabled={profiles.length === 0}
            >
              {profiles.length === 0 ? (
                <option value="">
                  {profilesQuery.isLoading ? "Profile 加载中…" : "暂无 Profile"}
                </option>
              ) : null}
              {profiles.map((profile) => (
                <option key={profile.id} value={profile.id}>
                  {profile.name} · v{profile.version}
                  {profile.status ? ` · ${profile.status}` : ""}
                </option>
              ))}
            </Select>
            <Button
              variant="secondary"
              icon={<RefreshCcw className="h-4 w-4" />}
              loading={query.isFetching}
              onClick={() => {
                void query.refetch();
                if (profilesQuery.isError) void profilesQuery.refetch();
              }}
            >
              刷新
            </Button>
            <Button
              variant="secondary"
              icon={<RotateCcw className="h-4 w-4" />}
              disabled={!dirty || saveMutation.isPending}
              onClick={() => setDraft(original.map((entry) => ({ ...entry })))}
            >
              重置
            </Button>
            <Button
              icon={<Save className="h-4 w-4" />}
              loading={saveMutation.isPending}
              disabled={!activeProfileId || !dirty}
              onClick={() => saveMutation.mutate()}
            >
              保存
            </Button>
          </>
        }
      />

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-5 py-3">
          <Tabs
            items={TABS}
            active={type}
            onChange={(value) => setType(value as RequirementType)}
            className="border-b-0"
          />
          <span className="text-[11px] text-muted-foreground">
            {dirty ? "有未保存的修改" : `${draft.length} 条规则`}
          </span>
        </div>

        {!activeProfileId ? (
          <div className="p-5">
            <EmptyState
              title="暂无可用 Profile"
              description={
                profilesQuery.isError
                  ? profilesQuery.error.message
                  : "后端尚未提供 extraction-profile，特殊要求暂不可维护"
              }
              action={
                <Button variant="secondary" onClick={() => void profilesQuery.refetch()}>
                  重试
                </Button>
              }
            />
          </div>
        ) : query.isLoading ? (
          <div className="space-y-3 p-5">
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-2/3" />
          </div>
        ) : query.isError ? (
          <div className="p-5">
            <EmptyState
              title="特殊要求加载失败"
              description={query.error.message}
              action={
                <Button variant="secondary" onClick={() => void query.refetch()}>
                  重试
                </Button>
              }
            />
          </div>
        ) : draft.length === 0 ? (
          <div className="p-5">
            <EmptyState
              title="暂无特殊要求规则"
              description={`当前 Profile 没有${activeTabLabel}规则`}
              action={<ListChecks className="mx-auto h-8 w-8 text-muted-foreground" />}
            />
          </div>
        ) : type === "cross" ? (
          <CrossRequirementsTable rows={crossRows} onUpdate={updateEntry} />
        ) : (
          <div className="space-y-3 p-5">
            {groups.map(([category, rows]) => (
              <CategoryGroup
                key={category}
                category={category}
                rows={rows}
                onUpdate={updateEntry}
              />
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
