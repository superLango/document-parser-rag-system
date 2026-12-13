# V30 一站式对接文档

| 项 | 内容 |
|---|---|
| 版本 | v30（当前路线：S1 MinerU → S2 索引 → S3 类别 → S4 证据 → B1 计划 → B2 补充 → S6 执行 → S7 聚合） |
| 状态 | 已联调通过（2026-12-13） |
| 鉴权 | **当前不需要任何权限/Token**；无需 `Authorization`、Cookie 或内部签名头 |
| 基础地址 | `http://<host>:28000/api/v1/integration` |
| 审核页 | `http://<host>:25173/integration/review/{task_id}` |

---

## 1. 对接流程

```text
上传 PDF
  POST /upload?kb_id=&prompt_id=
      → { task_id, document_id, result_version=1, ocr_status, extract_status }

轮询状态（建议 2–5 秒）
  GET /tasks/{task_id}/status
      → ocr_status / extract_status / 进度 / 错误

完成后取结果
  GET /tasks/{task_id}/result
      → { categories: [...], summary, timing, version }

需要重跑
  POST /tasks/{task_id}/retrigger
      → result_version + 1，旧版本保留

需要人工审核页
  GET /tasks/{task_id}/session-token → path
  浏览器打开 path（或直接拼 /integration/review/{task_id}）
```

---

## 2. 通用约定

### 2.1 响应信封

```json
{
  "code": 0,
  "message": "success",
  "data": {},
  "trace_id": "0c5a17837c834ccdbc230f035546c7a6"
}
```

- `code=0` 成功；非 0 为失败，`data` 为 `null`。
- 每个响应带 `trace_id`，排查时提供该值。

### 2.2 错误码

| HTTP | code | 含义 |
|---:|---:|---|
| 400 | 10001 | 参数校验失败（如缺 `kb_id`/`prompt_id`、非 PDF、空文件、文件名过长、kb_id/prompt_id 非 UUID） |
| 404 | 30017 | 任务不存在 |
| 409 | 30019 | 状态冲突（解析中重复 retrigger） |
| 413 | 10001 | 文件超过大小限制（50 MB） |
| 429 | 10017 | 触发频率限制 |
| 500 | 50000 | 服务内部错误 |

> 当前**没有鉴权相关错误**（20001/20003 不会出现）。

---

## 3. 接口

### 3.1 上传并创建任务

```http
POST /api/v1/integration/upload?kb_id={uuid}&prompt_id={uuid}
Content-Type: multipart/form-data
file=@xxx.pdf
```

| 参数 | 位置 | 必填 | 说明 |
|---|---|---|---|
| `kb_id` | query | 是 | UUID；仅做格式校验，不查询知识库 |
| `prompt_id` | query | 是 | UUID；仅做格式校验 |
| `file` | form | 是 | PDF，≤50 MB，文件名 ≤255 字节 |

响应 `data`：

```json
{
  "task_id": "5c2fbc56-ed3f-4d96-a97d-c6cce9c43829",
  "kb_id": "11111111-1111-4111-8111-111111111111",
  "document_id": "d03c08ef-104d-4ceb-8a9d-c0d7d37f6be3",
  "prompt_id": "22222222-2222-4222-8222-222222222222",
  "schema_template_id": "6e2ad0d7-f92a-4663-b5cf-ae01c2378fa7",
  "filename": "input.pdf",
  "ocr_status": "pending",
  "ocr_progress": 0,
  "extract_status": "pending",
  "extract_progress": 0,
  "error": "",
  "result_version": 1,
  "created_at": "2026-12-13T12:50:03.973895+00:00",
  "updated_at": "2026-12-13T12:50:04.012162+00:00"
}
```

```bash
curl -X POST "http://127.0.0.1:28000/api/v1/integration/upload?kb_id=11111111-1111-4111-8111-111111111111&prompt_id=22222222-2222-4222-8222-222222222222" \
  -F "file=@./input.pdf"
```

### 3.2 查询状态

```http
GET /api/v1/integration/tasks/{task_id}/status
```

字段：

| 字段 | 取值 | 说明 |
|---|---|---|
| `ocr_status` | `pending` / `processing` / `completed` / `failed` | S1 OCR |
| `ocr_progress` | 0–100 | OCR 进度 |
| `extract_status` | `pending` / `running` / `completed` / `failed` | 结构化抽取（S2–S7） |
| `extract_progress` | 0–100 | 抽取进度 |
| `error` | 字符串 | 失败原因（成功为空） |
| `result_version` | 整数 | 重触发后递增 |

建议：`extract_status` 进入 `completed`/`failed` 后停止轮询。

### 3.3 获取结果

```http
GET /api/v1/integration/tasks/{task_id}/result
```

```json
{
  "schema_template_id": "6e2ad0d7-f92a-4663-b5cf-ae01c2378fa7",
  "schema_name": "产品标准抽取模板",
  "status": "completed",
  "progress": 100,
  "categories": [
    {
      "feature": "化学成分",
      "hit_count": 10,
      "records": [
        {
          "项目名称": "C",
          "材料牌号": "0Cr15Ni5Cu4Nb",
          "标准要求": "≤0.07",
          "单位": "",
          "试验方法": "",
          "试验温度": "",
          "位置": "",
          "方向": "",
          "尺寸厚度": "",
          "试样状态": "",
          "取样数量": "每批1个",
          "取样说明": "GB/T20066",
          "锻件类型": ""
        }
      ],
      "rejected": [],
      "missing_fields": []
    }
  ],
  "summary": { "total_records": 51, "kept_categories": 10 },
  "timing": { "total_sec": 265.18 },
  "version": 2,
  "error": null,
  "updated_at": "2026-12-13T13:01:10.224618+00:00"
}
```

说明：

- `categories[].feature` 为类别名；`标准信息` 也作为一类返回（键为 `标准名称`/`标准编号`）。
- 普通记录固定 13 列（见上）；热处理记录额外带 `工序名称/保温温度/保温时间/冷却介质` 等列。
- `summary.total_records` 为全部类别记录数。
- 未完成时 `data` 可能为 `null`，请先查 `/status`。

### 3.4 重触发（重跑）

```http
POST /api/v1/integration/tasks/{task_id}/retrigger
```

- 新建一次 run，`result_version` +1；
- 解析中调用返回 `409 / 30019`；
- 旧结果保留，可用 `version` 区分。

### 3.5 会话令牌（审核页）

```http
GET /api/v1/integration/tasks/{task_id}/session-token
```

```json
{
  "task_id": "5c2fbc56-…",
  "token": "8ba0162c9c7b5694659bf69734912b53",
  "document_id": "d03c08ef-…",
  "kb_id": "11111111-…",
  "expires_at": "2026-12-13T14:04:50.605088+00:00",
  "path": "/integration/review/5c2fbc56-…"
}
```

- 令牌有效期约 15 分钟；
- 审核页地址：`http://<host>:25173/integration/review/{task_id}`（也支持 `?task_id=`、`?document_id=&run_id=`）。

---

## 4. 审核页面

| 项 | 内容 |
|---|---|
| 路由 | `/integration/review/{task_id}` |
| 兼容参数 | `?task_id=` / `?document_id=&run_id=` |
| 页签 | 抽取结果、跨标准、OCR（MD 原文 + 坐标块对照）、时间线、反馈 |
| 数据来源 | 一站式任务 → document_id → `/v1` 文档/运行接口 |
| 权限 | 当前无鉴权，直接打开 |

---

## 5. 与 V20 的差异（当前 v30 路线）

```text
1) 引擎：S1 MinerU → S2 → S3 → S4 → B1/B2 → S6 → S7；
2) 结果：按类别返回 13 列记录，保留“标准信息”类别；
3) OCR 审核：新上传任务按需从 doc.structured.json 生成 MD+坐标；
4) 词表/特殊要求：以 v30 文件为真源，页面修改后下一次运行生效；
5) 回调：当前未实现终态回调，使用轮询（与 v20 文档口径一致）。
```

---

## 6. 已联调记录（2026-12-13）

```text
任务 5c2fbc56-ed3f-4d96-a97d-c6cce9c43829
  upload           → task_id/document_id/version=1
  status           → OCR processing→completed；extract 19→36→53→71→100
  result           → 10 类 / 51 条；化学成分、热处理等
  retrigger        → version 2，重跑成功
  session-token    → 签发成功（15 分钟）
  review page      → HTTP 200
  错误用例          → 缺 kb_id=400/10001，非 PDF=400/10001
```

---

## 7. 对接检查清单

```text
[ ] 能拿到 task_id / document_id
[ ] 轮询到 extract_status=completed
[ ] result.categories 非空、summary.total_records>0
[ ] records 含 13 列
[ ] retrigger 后 version 递增
[ ] session-token.path 能在浏览器打开审核页
[ ] 错误场景返回统一信封（code/message/trace_id）
```
