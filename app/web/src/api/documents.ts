import { apiRequest, apiUpload } from "./client";
import type { DocumentItem, RunItem } from "./types";

export type CreateRunOptions = {
  /** 解析引擎：显式传 v2 时走新版证据 / 计划 / 执行流程（请求体 {engine, profile_id}）。 */
  engine?: "v2";
  /** V2 流程使用的词表 Profile ID；缺省由后端选择默认 Profile。 */
  profileId?: string;
};

export const documentsApi = {
  list: () => apiRequest<DocumentItem[]>("/documents"),
  get: (id: string) => apiRequest<DocumentItem>(`/documents/${id}`),
  fileUrl: (id: string) => `/v1/documents/${id}/file`,
  upload: (file: File) => apiUpload<DocumentItem>("/documents", file),
  remove: (id: string) => apiRequest<void>(`/documents/${id}`, { method: "DELETE" }),
  /**
   * 创建运行。
   * - 传 options.engine === "v2"：走 V2 流程，body 为 {engine:"v2", profile_id?}；
   * - 不传：保持旧流程 body（recipe_channel / parse_profile）。
   */
  createRun: (id: string, options: CreateRunOptions = {}) => {
    const body =
      options.engine === "v2"
        ? {
            engine: "v2",
            ...(options.profileId ? { profile_id: options.profileId } : {})
          }
        : { recipe_channel: "stable", parse_profile: "standard" };
    return apiRequest<RunItem>(`/documents/${id}/runs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
  }
};
