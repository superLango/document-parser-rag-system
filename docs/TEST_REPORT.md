# WSL 功能验收记录

## 分支

```text
extract_doc_v20
commit f226fe3
```

远程分支：

```text
origin/extract_doc_v20
```

## WSL 拉取位置

```text
/home/lango/projects/extract_doc_v20
```

拉取方式：

```bash
git clone --branch extract_doc_v20 --single-branch \
  git@github.com:superLango/document-parser-rag-system.git \
  ~/projects/extract_doc_v20
```

## 启动

```bash
cd ~/projects/extract_doc_v20
docker compose up -d --build
```

## 服务状态

```text
api-gateway       http://127.0.0.1:28000  ok
orchestration     http://127.0.0.1:28001  ready
recipe-registry   http://127.0.0.1:28005  ok
web               http://127.0.0.1:25173  200
postgres          localhost:25432         healthy
minio             localhost:29000         up
redis             localhost:26379         healthy
```

orchestration readiness：

```json
{
  "status": "ready",
  "database": "ok",
  "object_store": "ok",
  "recipe_registry": "ok"
}
```

## 功能测试

上传：

```text
POST /v1/documents
document_id=90e0aba3-951d-4994-bd7b-9e3c3ff4853e
```

创建 V2 运行：

```text
POST /v1/documents/90e0aba3-951d-4994-bd7b-9e3c3ff4853e/runs
run_id=78a3e9ee66c04a7bada1e25b6bf0369a
```

状态变化：

```text
S3_CATEGORY
S4_EVIDENCE
S5_PACK
S5_PLAN
S7_AGGREGATE
STRUCTURED_READY
```

获取结果：

```text
GET /v1/runs/78a3e9ee66c04a7bada1e25b6bf0369a/v2-result
```

返回正常：

```text
standard_info
categories
records
```

## 解析服务

独立 WSL 工程中的 app 默认连接：

```text
http://192.168.188.75:18080
```

独立 pipeline 代码位于：

```text
pipeline/
route_b/
fanout/
skills/
v2/
```

启动解析服务需要：

```text
MinerU CLI
Qwen OpenAI 兼容服务
```

## 数据库

首次启动自动执行 Alembic 迁移：

```text
0001_initial
...
0015_v2_vocab_categories
```

数据库：

```text
PostgreSQL 16
```

对象存储：

```text
MinIO
```
