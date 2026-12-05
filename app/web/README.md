# Hanson 标准拆分前端（new_app/web）

M7 重建的标准拆分核心工作台。视觉完全沿用现有产品（浅绿 + 白、系统中文字体、软阴影、侧边栏），不包含登录/用户/租户/工作区。

## 技术栈

- Vite 6 + React 19 + TypeScript（strict）
- Tailwind CSS 4（`@tailwindcss/vite`，Tokens 定义在 `src/styles.css`）
- TanStack Query 5（服务端状态）
- lucide-react 图标
- Playwright（E2E）

## 启动

```bash
cd new_app/web
npm install
npm run dev            # http://localhost:5173
```

Vite 代理：

- `/v1` → `http://localhost:18000`（api-gateway）
- `/internal` → `http://localhost:18001`（orchestration，调试用）

构建与检查：

```bash
npm run typecheck
npm run build
npm run test:e2e       # 需要 Compose 栈与 Chromium
```

环境变量：

| 变量 | 默认 | 说明 |
|---|---|---|
| `VITE_API_BASE` | `/v1` | API 前缀；跨域部署时可指向网关地址 |
| `API_BASE` | `http://localhost:18000` | E2E 直连网关 |
| `WEB_BASE_URL` | `http://127.0.0.1:5173` | E2E 页面地址 |

## 路由

| 路由 | 页面 |
|---|---|
| `/` | 文档库：上传、列表、删除、发起 V2 解析、最近运行（阶段 / 进度） |
| `/documents/:id` | 解析详情：V2结果 / 结果（旧引擎）/ 跨标准 / 反馈 / 时间线 / OCR |
| `/dictionary` | 词表：Profile 切换、类别 / 项目 / 方法词表、类别字段配置 |
| `/requirements` | 特殊要求：取证段 / 计划段 / 公共段 / 跨标准规则编辑与保存 |
| `/issues` | 问题台账：反馈与异常文档 |
| `/integration/task/:taskId` | 一站式入口：只转发 task_id，不渲染内容 |
| `/integration/review/:taskId` | 一站式审核页：兼容 task_id / document_id / run_id 传参 |

## 数据流

- 所有服务端状态由 TanStack Query 管理，查询键见 `src/api/*.ts` 与页面。
- 运行未结束时，列表与时间线按 1.5s 轮询；详情查询在运行进入终态后启用。
- 写操作统一带 `X-Operator: local` 与 `Idempotency-Key`。
- 详情页通过 `?run=<id>` 固定当前运行，便于分享与版本对比。

## 组件

```text
components/
  ui/             Button / Badge / Card / Dialog / Tabs / Table / Toast / Form
  result/         V2Result（标准信息 + 质量摘要 + 13 列类别表格 + JSON/CSV 导出）、
                  ResultTable（旧引擎）、ResultJson
  cross-standard/ CrossStandardPanel
  feedback/       FeedbackPanel、FeedbackDialog、VerificationDialog
  timeline/       RunTimeline（阶段耗时 + 事件流）
```

## API 依赖

V2 解析流程接口（`src/api/v2.ts`）：

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/v1/extraction-profiles` | 词表 Profile 列表 |
| GET | `/v1/extraction-profiles/{id}` | Profile 详情 |
| GET | `/v1/extraction-profiles/{id}/vocab` | 词表（type=category/item/method，q、limit） |
| GET | `/v1/extraction-profiles/{id}/requirements` | 特殊要求（type=evidence/plan/shared/cross） |
| PUT | `/v1/extraction-profiles/{id}/requirements` | 保存特殊要求条目 |
| GET | `/v1/runs/{id}/v2-result` | V2 结果（标准信息、类别记录、质量） |
| GET | `/v1/runs/{id}/quality` | 质量报告（断言 / 降级 / 溯源覆盖率） |
| POST | `/v1/documents/{id}/runs` | 创建运行，body `{engine:"v2", profile_id}` |

旧引擎接口（结果表、审核、OCR、时间线等）保留用于历史运行；V2 运行的结果接口 404/501 时前端降级显示「V2 结果暂不可用」。

## 视觉基线

Tokens 从现有产品 `legacy/apps/web/src/styles/globals.css` 提取到 `src/styles.css`：

- 主色 `#10b981` / 深绿 `#059669`；背景 `#ffffff`、柔和底 `#f7fcf9`
- 字体：PingFang SC / 微软雅黑 / 系统字体；等宽用于 ID 与数值
- 圆角 `0.625rem`；软阴影 `--shadow-soft`、抬升 `--shadow-lift`
- 侧边栏 240px、浅绿渐变；顶栏 56px 半透明模糊
- 动效仅保留 fade-up 与 pulse-dot，支持 `prefers-reduced-motion`

## 已知限制

- 生产静态托管与 Ingress 接入随 M8 切换；当前用 Vite dev/preview。
- 大结果表暂未启用虚拟滚动；1000 行以内可用。
- 版本对比按 `record_id + measure` 比较，不做字段级语义 diff。
- 词典数据为旧词典快照（用于页面查询），正式导入/对账在 M8。
