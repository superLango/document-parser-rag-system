# Extract Doc v20

当前生产解析路线独立工程。

```text
Web (React/Vite)
  └─ /v1 nginx → api-gateway
                   └─ orchestration
                        ├─ PostgreSQL
                        ├─ MinIO
                        ├─ Redis
                        └─ PIPELINE_URL
                             └─ 路线 B 解析服务（pipeline/）
                                  ├─ MinerU
                                  └─ Qwen LLM
```

## 目录

```text
app/
  web/                   前端源码
  services/api_gateway/  对外 API
  services/orchestration/ 解析任务编排/数据库
  services/recipe_registry/ 配方/词表服务
  services/shared/       共享存储
  packages/              观测/契约/领域包
  tests/                 后端测试
  deploy/compose/        Dockerfile / nginx

pipeline/                路线 B 解析代码
  server.py
  steps/
  ocr_cache/
  tasks/
route_b/                 B1/B2 计划生成与提示词
fanout/                  类别约束/词表/字段
skills/                  S3 类别判定
v2/                      MinerU structured 导出

docker-compose.yml
```

## 启动

```bash
cp .env.example .env
docker compose up -d --build
```

默认入口：

```text
Web              http://127.0.0.1:25173
API Gateway      http://127.0.0.1:28000
Orchestration    http://127.0.0.1:28001
Recipe Registry  http://127.0.0.1:28005
PostgreSQL       localhost:25432
MinIO            localhost:29000 / console 29001
Redis            localhost:26379
```

默认 `PIPELINE_URL` 指向：

```text
http://192.168.188.75:18080
```

部署自己的解析服务时：

```bash
bash scripts/start-pipeline.sh
```

并设置：

```text
EXTRACT_LLM_URL
PIPELINE_MINERU
PIPELINE_BASE
```

## 功能验证

上传：

```bash
curl -F "file=@document.pdf" http://127.0.0.1:28000/v1/documents
```

创建 V2 运行：

```bash
curl -X POST http://127.0.0.1:28000/v1/documents/<document_id>/runs \
  -H 'Content-Type: application/json' \
  -d '{"engine":"v2"}'
```

结果：

```bash
curl http://127.0.0.1:28000/v1/runs/<run_id>/v2-result
```

## 约束

只保留当前生产路线：

```text
route B
```

不包含：

```text
route C
route D
Agent 实验
旧 app_v3 / legacy
旧 GLM-OCR 路线
```

## WSL 拉取与运行

```bash
git clone --branch extract_doc_v20 --single-branch   git@github.com:superLango/document-parser-rag-system.git   ~/projects/extract_doc_v20
cd ~/projects/extract_doc_v20
docker compose up -d --build
```

验收记录：

[docs/TEST_REPORT.md](docs/TEST_REPORT.md)

