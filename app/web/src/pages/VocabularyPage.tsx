import { useQuery } from "@tanstack/react-query";
import { BookOpen, ChevronDown, ChevronRight, RefreshCcw, Search } from "lucide-react";
import { Fragment, useDeferredValue, useMemo, useState } from "react";

import {
  pickDefaultProfile,
  v2Api,
  type CategoryVocabEntry,
  type ItemVocabEntry,
  type MethodVocabEntry,
  type VocabEntry,
  type VocabType
} from "../api/v2";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  PageHeader,
  Skeleton
} from "../components/ui/primitives";
import { Input, Select } from "../components/ui/form";
import { Pagination } from "../components/ui/pagination";
import { Tabs } from "../components/ui/tabs";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow
} from "../components/ui/table";

const TABS: Array<{ id: VocabType; label: string }> = [
  { id: "category", label: "类别" },
  { id: "item", label: "项目" },
  { id: "method", label: "方法" }
];

const LIMIT_OPTIONS = [100, 200, 500, 1000, 2000];
const PAGE_SIZE = 20;

function isCategoryEntry(entry: VocabEntry): entry is CategoryVocabEntry {
  return "canonical_name" in entry;
}

function isItemEntry(entry: VocabEntry): entry is ItemVocabEntry {
  return "item" in entry;
}

function isMethodEntry(entry: VocabEntry): entry is MethodVocabEntry {
  return "method" in entry;
}

export default function VocabularyPage() {
  const profilesQuery = useQuery({
    queryKey: ["extraction-profiles"],
    queryFn: v2Api.listProfiles,
    staleTime: 60_000
  });
  const profiles = useMemo(() => profilesQuery.data ?? [], [profilesQuery.data]);
  const defaultProfile = useMemo(() => pickDefaultProfile(profiles), [profiles]);
  const [profileId, setProfileId] = useState("");
  const activeProfile = useMemo(
    () => profiles.find((profile) => profile.id === profileId) ?? defaultProfile,
    [profiles, profileId, defaultProfile]
  );
  const activeProfileId = activeProfile?.id ?? "";

  const [tab, setTab] = useState<VocabType>("category");
  const [keyword, setKeyword] = useState("");
  const [limit, setLimit] = useState(500);
  const [page, setPage] = useState(1);
  const [expanded, setExpanded] = useState("");
  const deferredKeyword = useDeferredValue(keyword);

  const vocabQuery = useQuery({
    queryKey: ["extraction-vocab", activeProfileId, tab, deferredKeyword, limit],
    queryFn: () =>
      v2Api.vocab(activeProfileId, {
        type: tab,
        q: deferredKeyword || undefined,
        limit
      }),
    enabled: Boolean(activeProfileId),
    retry: false
  });

  const loadedEntries = useMemo(
    () => vocabQuery.data?.entries ?? [],
    [vocabQuery.data]
  );

  // 接口不支持 q 时也能在已加载结果里做一次本地过滤，避免搜索看起来失效。
  const entries = useMemo(() => {
    const search = deferredKeyword.trim().toLowerCase();
    if (!search) return loadedEntries;
    return loadedEntries.filter((entry) =>
      JSON.stringify(entry).toLowerCase().includes(search)
    );
  }, [loadedEntries, deferredKeyword]);

  const total = vocabQuery.data?.total ?? entries.length;
  const pageCount = Math.max(1, Math.ceil(entries.length / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount);
  const pageItems = entries.slice(
    (currentPage - 1) * PAGE_SIZE,
    currentPage * PAGE_SIZE
  );
  const stats = activeProfile?.vocab_stats;
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [saveTip, setSaveTip] = useState("");

  async function loadAll(type: VocabType): Promise<Array<Record<string, unknown>>> {
    const data = await v2Api.vocab(activeProfileId, { type, limit: 5000 });
    return (data.entries ?? []) as unknown as Array<Record<string, unknown>>;
  }

  async function saveAll(type: VocabType, entries: Array<Record<string, unknown>>) {
    setSaving(true);
    setSaveError("");
    setSaveTip("");
    try {
      const result = await v2Api.saveVocab(activeProfileId, type, entries);
      setSaveTip(`已保存 ${result.updated} 条${type === "item" ? "项目" : type === "method" ? "方法" : "类别"}词表`);
      await Promise.all([vocabQuery.refetch(), profilesQuery.refetch()]);
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  }

  function splitAliases(value: string): string[] {
    return value
      .split(/[,，、;；\n]/)
      .map((x) => x.trim())
      .filter(Boolean);
  }

  async function editEntry(type: VocabType, entry: VocabEntry) {
    const current = "aliases" in entry ? (entry.aliases ?? []) : [];
    const input = window.prompt("别名（逗号分隔）", current.join("，"));
    if (input === null) return;
    const aliases = splitAliases(input);
    let unit = "";
    if (isItemEntry(entry)) {
      const unitInput = window.prompt("单位（可留空）", entry.unit ?? "");
      if (unitInput === null) return;
      unit = unitInput.trim();
    }
    const entries = await loadAll(type);
    const updated = entries.map((item) => {
      if (type === "category" && item.category === (entry as CategoryVocabEntry).category) {
        return { ...item, aliases };
      }
      if (
        type === "item" &&
        item.item === (entry as ItemVocabEntry).item &&
        item.category === (entry as ItemVocabEntry).category
      ) {
        return { ...item, aliases, unit };
      }
      if (type === "method" && item.method === (entry as MethodVocabEntry).method) {
        return { ...item, aliases };
      }
      return item;
    });
    await saveAll(type, updated);
  }

  async function addEntry() {
    const entries = await loadAll(tab);
    if (tab === "item") {
      const category = window.prompt("所属类别（需已存在）", "");
      if (category === null) return;
      const name = window.prompt("项目名称", "");
      if (name === null || !name.trim()) return;
      const aliasesInput = window.prompt("别名（逗号分隔，可留空）", "");
      if (aliasesInput === null) return;
      const unit = window.prompt("单位（可留空）", "") ?? "";
      entries.push({
        category: category.trim(),
        item: name.trim(),
        aliases: splitAliases(aliasesInput),
        unit: unit.trim()
      });
    } else if (tab === "method") {
      const name = window.prompt("方法名称（建议含标准号+年代）", "");
      if (name === null || !name.trim()) return;
      const aliasesInput = window.prompt("别名（逗号分隔，可留空）", "");
      if (aliasesInput === null) return;
      entries.push({ method: name.trim(), aliases: splitAliases(aliasesInput) });
    } else {
      const name = window.prompt("类别名称", "");
      if (name === null || !name.trim()) return;
      const aliasesInput = window.prompt("别名（逗号分隔，可留空）", "");
      if (aliasesInput === null) return;
      entries.push({
        category: name.trim(),
        canonical_name: name.trim(),
        family: "",
        aliases: splitAliases(aliasesInput),
        fields: {}
      });
    }
    await saveAll(tab, entries);
  }

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="数据"
        title="词表"
        description={
          activeProfile
            ? `${activeProfile.name} · v${activeProfile.version} · ${
                activeProfile.status || "—"
              } · 类别 ${stats?.categories ?? 0} / 项目 ${stats?.items ?? 0} / 方法 ${
                stats?.methods ?? 0
              }`
            : profilesQuery.isError
              ? "词表 Profile 加载失败，无法查询词表"
              : "选择解析 Profile 查看类别、项目与方法配置"
        }
        actions={
          <>
            <Select
              value={activeProfileId}
              onChange={(event) => {
                setProfileId(event.target.value);
                setPage(1);
                setExpanded("");
              }}
              className="w-72"
              aria-label="选择词表 Profile"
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
              loading={profilesQuery.isFetching || vocabQuery.isFetching || saving}
              onClick={() => {
                void profilesQuery.refetch();
                void vocabQuery.refetch();
              }}
            >
              刷新
            </Button>
            <Button
              variant="primary"
              loading={saving}
              onClick={() => void addEntry()}
              disabled={!activeProfileId}
            >
              新增
            </Button>
          </>
        }
      />

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-5 py-3">
          <Tabs
            items={TABS}
            active={tab}
            onChange={(value) => {
              setTab(value as VocabType);
              setPage(1);
              setExpanded("");
            }}
            className="border-b-0"
          />
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative w-64">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={keyword}
                onChange={(event) => {
                  setKeyword(event.target.value);
                  setPage(1);
                }}
                placeholder="搜索类别 / 项目 / 方法 / 别名"
                className="pl-8"
              />
            </div>
            <Select
              value={String(limit)}
              onChange={(event) => {
                setLimit(Number(event.target.value));
                setPage(1);
              }}
              className="w-36"
              aria-label="加载条数"
            >
              {LIMIT_OPTIONS.map((value) => (
                <option key={value} value={value}>
                  加载前 {value} 条
                </option>
              ))}
            </Select>
          </div>
        </div>

        {activeProfile ? (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-border bg-background-soft px-5 py-2 text-[11px] text-muted-foreground">
            <span className="font-mono">Profile {activeProfile.id}</span>
            <span>·</span>
            <span>
              本次加载 {loadedEntries.length} / {total} 条
            </span>
            {profilesQuery.isError ? <Badge tone="warning">Profile 刷新失败</Badge> : null}
            {saveTip ? <Badge tone="success">{saveTip}</Badge> : null}
            {saveError ? <Badge tone="danger">{saveError}</Badge> : null}
          </div>
        ) : null}

        {!activeProfileId ? (
          <div className="p-5">
            <EmptyState
              title="暂无可用 Profile"
              description={
                profilesQuery.isError
                  ? profilesQuery.error.message
                  : "后端尚未提供 extraction-profile，词表暂不可查询"
              }
              action={
                <Button variant="secondary" onClick={() => void profilesQuery.refetch()}>
                  重试
                </Button>
              }
            />
          </div>
        ) : vocabQuery.isLoading ? (
          <div className="space-y-3 p-5">
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-2/3" />
          </div>
        ) : vocabQuery.isError ? (
          <div className="p-5">
            <EmptyState
              title="词表加载失败"
              description={vocabQuery.error.message}
              action={
                <Button variant="secondary" onClick={() => void vocabQuery.refetch()}>
                  重试
                </Button>
              }
            />
          </div>
        ) : pageItems.length === 0 ? (
          <div className="p-5">
            <EmptyState
              title="没有匹配的词表条目"
              description="尝试更换关键词或清空搜索"
              action={<BookOpen className="mx-auto h-8 w-8 text-muted-foreground" />}
            />
          </div>
        ) : (
          <>
            {tab === "category" ? (
              <CategoryTable
                entries={pageItems.filter(isCategoryEntry)}
                expanded={expanded}
                onToggle={(key) => setExpanded(expanded === key ? "" : key)}
                onEdit={(entry) => void editEntry("category", entry)}
              />
            ) : tab === "item" ? (
              <ItemTable
                entries={pageItems.filter(isItemEntry)}
                onEdit={(entry) => void editEntry("item", entry)}
              />
            ) : (
              <MethodTable
                entries={pageItems.filter(isMethodEntry)}
                onEdit={(entry) => void editEntry("method", entry)}
              />
            )}
            <Pagination
              page={currentPage}
              pageCount={pageCount}
              total={total}
              pageSize={PAGE_SIZE}
              onPageChange={setPage}
            />
          </>
        )}
      </Card>
    </div>
  );
}

function AliasChips({ aliases }: { aliases?: string[] }) {
  const list = aliases ?? [];
  if (list.length === 0) {
    return <span className="text-xs text-muted-foreground">—</span>;
  }
  return (
    <div className="flex max-w-md flex-wrap gap-1">
      {list.slice(0, 6).map((alias) => (
        <span
          key={alias}
          className="rounded bg-muted px-1.5 py-0.5 text-[11px] text-slate-600"
        >
          {alias}
        </span>
      ))}
      {list.length > 6 ? (
        <span className="text-[11px] text-muted-foreground">+{list.length - 6}</span>
      ) : null}
    </div>
  );
}

function CategoryTable({
  entries,
  expanded,
  onToggle,
  onEdit
}: {
  entries: CategoryVocabEntry[];
  expanded: string;
  onToggle: (key: string) => void;
  onEdit: (entry: CategoryVocabEntry) => void;
}) {
  return (
    <Table tableClassName="min-w-max">
      <TableHead>
        <TableRow>
          <TableHeaderCell>类别</TableHeaderCell>
          <TableHeaderCell>类别编码</TableHeaderCell>
          <TableHeaderCell>别名</TableHeaderCell>
          <TableHeaderCell>字段配置</TableHeaderCell>
          <TableHeaderCell>操作</TableHeaderCell>
        </TableRow>
      </TableHead>
      <TableBody>
        {entries.map((entry) => {
          const key = `${entry.category}::${entry.canonical_name}`;
          const fields = Object.entries(entry.fields ?? {});
          const open = expanded === key;
          return (
            <Fragment key={key}>
              <TableRow>
                <TableCell className="font-medium">{entry.canonical_name}</TableCell>
                <TableCell className="font-mono text-xs text-muted-foreground">
                  {entry.category}
                </TableCell>
                <TableCell>
                  <AliasChips aliases={entry.aliases} />
                </TableCell>
                <TableCell>
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 text-xs font-medium text-primary-strong hover:underline"
                    onClick={() => onToggle(key)}
                    aria-expanded={open}
                  >
                    {open ? (
                      <ChevronDown className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronRight className="h-3.5 w-3.5" />
                    )}
                    {fields.length} 个字段
                  </button>
                </TableCell>
                <TableCell>
                  <Button variant="ghost" size="sm" onClick={() => onEdit(entry)}>
                    编辑别名
                  </Button>
                </TableCell>
              </TableRow>
              {open ? (
                <TableRow>
                  <TableCell colSpan={5} className="bg-background-soft">
                    {fields.length === 0 ? (
                      <p className="px-1 py-2 text-xs text-muted-foreground">
                        该类别未配置字段
                      </p>
                    ) : (
                      <div className="grid gap-2 py-1 sm:grid-cols-2 lg:grid-cols-3">
                        {fields.map(([name, config]) => (
                          <div
                            key={name}
                            className="rounded-lg border border-border bg-card px-3 py-2"
                          >
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-xs font-semibold">{name}</span>
                              <Badge tone={config.required ? "success" : "neutral"}>
                                {config.required ? "必填" : "可选"}
                              </Badge>
                              {config.allow_common ? (
                                <Badge tone="info">允许通用</Badge>
                              ) : null}
                            </div>
                            <p className="mt-1 text-[11px] text-muted-foreground">
                              来源：
                              {(config.source_kinds ?? []).join(" / ") || "—"}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}
                  </TableCell>
                </TableRow>
              ) : null}
            </Fragment>
          );
        })}
      </TableBody>
    </Table>
  );
}

function ItemTable({
  entries,
  onEdit
}: {
  entries: ItemVocabEntry[];
  onEdit: (entry: ItemVocabEntry) => void;
}) {
  return (
    <Table tableClassName="min-w-max">
      <TableHead>
        <TableRow>
          <TableHeaderCell>类别</TableHeaderCell>
          <TableHeaderCell>项目</TableHeaderCell>
          <TableHeaderCell>单位</TableHeaderCell>
          <TableHeaderCell>别名</TableHeaderCell>
          <TableHeaderCell>操作</TableHeaderCell>
        </TableRow>
      </TableHead>
      <TableBody>
        {entries.map((entry) => (
          <TableRow key={`${entry.category}-${entry.item}`}>
            <TableCell className="text-muted-foreground">
              {entry.categories && entry.categories.length > 0
                ? entry.categories.join("、")
                : entry.category}
            </TableCell>
            <TableCell className="font-medium">{entry.item}</TableCell>
            <TableCell className="text-muted-foreground">{entry.unit || "—"}</TableCell>
            <TableCell>
              <AliasChips aliases={entry.aliases} />
            </TableCell>
            <TableCell>
              <Button variant="ghost" size="sm" onClick={() => onEdit(entry)}>
                编辑
              </Button>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function MethodTable({
  entries,
  onEdit
}: {
  entries: MethodVocabEntry[];
  onEdit: (entry: MethodVocabEntry) => void;
}) {
  return (
    <Table tableClassName="min-w-max">
      <TableHead>
        <TableRow>
          <TableHeaderCell>方法</TableHeaderCell>
          <TableHeaderCell>类别</TableHeaderCell>
          <TableHeaderCell>别名</TableHeaderCell>
          <TableHeaderCell>操作</TableHeaderCell>
        </TableRow>
      </TableHead>
      <TableBody>
        {entries.map((entry) => (
          <TableRow key={entry.method}>
            <TableCell className="font-medium">{entry.method}</TableCell>
            <TableCell className="text-muted-foreground">
              {(entry.categories ?? []).join("、") || "—"}
            </TableCell>
            <TableCell>
              <AliasChips aliases={entry.aliases} />
            </TableCell>
            <TableCell>
              <Button variant="ghost" size="sm" onClick={() => onEdit(entry)}>
                编辑
              </Button>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
