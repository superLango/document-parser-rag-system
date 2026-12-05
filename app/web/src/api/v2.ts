import { apiRequest, toQuery } from "./client";

/**
 * V2 解析流程接口：词表 Profile / 特殊要求 / V2 结果 / 质量报告。
 *
 * 统一走 apiRequest（自动带 X-Operator 与写操作 Idempotency-Key），
 * 与旧流程接口共用同一个 /v1 网关前缀（VITE_API_BASE）。
 */

/** ---------- 词表 Profile ---------- */

export type VocabStats = {
  categories: number;
  items: number;
  methods: number;
};

export type RequirementStats = {
  evidence: number;
  plan: number;
  shared: number;
  cross: number;
};

export type ExtractionProfile = {
  id: string;
  name: string;
  version: string;
  /** stable / candidate / draft … */
  status: string;
  created_at: string;
  vocab_stats: VocabStats;
  requirements_stats: RequirementStats;
  /** 详情接口可能返回的扩展字段。 */
  extra?: Record<string, unknown>;
};

/** 默认 Profile：优先 stable，其次列表第一个。 */
export function pickDefaultProfile(
  profiles: ExtractionProfile[]
): ExtractionProfile | null {
  const stable = profiles.find(
    (profile) => String(profile.status ?? "").toLowerCase() === "stable"
  );
  return stable ?? profiles[0] ?? null;
}

/** ---------- 词表 ---------- */

export type VocabType = "category" | "item" | "method";

export type CategoryFieldConfig = {
  required?: boolean;
  source_kinds?: string[];
  allow_common?: boolean;
};

export type CategoryVocabEntry = {
  category: string;
  canonical_name: string;
  aliases: string[];
  /** 字段名 → 字段配置；字段名为中文（与结果 12 字段一致）。 */
  fields: Record<string, CategoryFieldConfig>;
};

export type ItemVocabEntry = {
  category: string;
  categories?: string[];
  item: string;
  aliases: string[];
  unit?: string;
};

export type MethodVocabEntry = {
  method: string;
  aliases: string[];
  categories?: string[];
};

export type VocabEntry = CategoryVocabEntry | ItemVocabEntry | MethodVocabEntry;

export type VocabPayload<T extends VocabEntry = VocabEntry> = {
  entries: T[];
  total: number;
};

/** ---------- 特殊要求 ---------- */

export type RequirementType = "evidence" | "plan" | "shared" | "cross";

export type RequirementEntry = {
  rule_id: string;
  category: string;
  stage: string;
  kind: string;
  severity: string;
  text: string;
  enabled: boolean;
};

export type RequirementsPayload = {
  entries: RequirementEntry[];
};

export type SaveRequirementsResult = {
  updated: number;
};

/** ---------- V2 结果 ---------- */

/** 12 字段中文键 → 字符串值（空值保留为空字符串）。 */
export type V2Record = Record<string, string>;

export type V2QualityItem = {
  code: string;
  [key: string]: unknown;
};

export type V2CategoryQuality = {
  assertions?: V2QualityItem[];
  degradations?: V2QualityItem[];
};

export type V2CategoryResult = {
  /** 检测项目类别，如「化学成分」「室温拉伸」。 */
  feature: string;
  records: V2Record[];
  rejected: unknown[];
  missing_fields: string[];
  hit_count: number;
  quality?: V2CategoryQuality;
};

export type V2Quality = {
  assertions: V2QualityItem[];
  degradations: V2QualityItem[];
  provenance_coverage: number;
};

export type V2StandardInfo = {
  标准名称?: string;
  标准编号?: string;
  [key: string]: string | undefined;
};

export type V2Summary = {
  total_records: number;
  kept_categories: number;
  [key: string]: number;
};

export type V2Timing = {
  total_sec: number;
  [key: string]: number;
};

export type V2Result = {
  standard_info: V2StandardInfo;
  categories: V2CategoryResult[];
  summary: V2Summary;
  timing: V2Timing;
  version: string;
  profile_id?: string;
  quality?: V2Quality;
};

/** ---------- API ---------- */

function profilePath(profileId: string): string {
  return `/extraction-profiles/${encodeURIComponent(profileId)}`;
}

export const v2Api = {
  listProfiles: async () => {
    // Gateway may return a bare list or an {items:[...]} envelope; normalize both.
    const data = await apiRequest<ExtractionProfile[] | { items?: ExtractionProfile[] }>("/extraction-profiles");
    return Array.isArray(data) ? data : (data?.items ?? []);
  },
  getProfile: (profileId: string) =>
    apiRequest<ExtractionProfile>(profilePath(profileId)),
  vocab: <T extends VocabEntry = VocabEntry>(
    profileId: string,
    params: { type: VocabType; q?: string; limit?: number }
  ) =>
    apiRequest<VocabPayload<T>>(
      `${profilePath(profileId)}/vocab${toQuery({
        type: params.type,
        q: params.q,
        limit: params.limit
      })}`
    ),
  requirements: (profileId: string, type: RequirementType) =>
    apiRequest<RequirementsPayload>(
      `${profilePath(profileId)}/requirements${toQuery({ type })}`
    ),
  saveVocab: (
    profileId: string,
    type: VocabType,
    entries: Array<Record<string, unknown>>
  ) =>
    apiRequest<{ updated: number; type: string; digest?: string }>(
      `${profilePath(profileId)}/vocab`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ type, entries })
      }
    ),
  saveRequirements: (profileId: string, entries: RequirementEntry[]) =>
    apiRequest<SaveRequirementsResult>(`${profilePath(profileId)}/requirements`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entries })
    }),
  result: (runId: string) =>
    apiRequest<V2Result>(`/runs/${encodeURIComponent(runId)}/v2-result`),
  quality: (runId: string) =>
    apiRequest<V2Quality>(`/runs/${encodeURIComponent(runId)}/quality`)
};
