# 路线 B 解析服务

## 结构

```text
pipeline/server.py                  HTTP 流水线服务
pipeline/steps/                     S2/S3/S4/S6
route_b/                            S5 B1/B2 计划生成
fanout/                             类别约束/词表
skills/category-detection/SKILL.md  S3 类别判定
v2/export_structured.py             MinerU structured 导出
```

## 依赖

```text
Python 3.10+
requests
MinerU CLI（S1，需单独安装）
Qwen OpenAI 兼容接口（S3/S4/S5）
```

## 启动

```bash
export EXTRACT_BASE="$PWD"
export EXTRACT_LLM_URL="http://192.168.188.75:9988/v1/chat/completions"
export PIPELINE_BASE="$PWD"
export PIPELINE_ROUTE_B=1
export PIPELINE_ROUTE_B_DIR="$PWD/route_b"
export PIPELINE_MINERU="$HOME/mineru4/venv/bin/mineru"
bash scripts/start-pipeline.sh
```

默认端口：

```text
18080
```

接口：

```text
GET  /health
POST /upload
GET  /tasks/<task_id>/status
GET  /tasks/<task_id>/result
```

## 缓存

S1 支持 MinerU doclib 缓存和应用层 OCR 缓存：

```text
pipeline/ocr_cache/<pdf_sha256>/
  markdown.md
  structured.json
  meta.json
```

默认不强制重新解析；需要强制时：

```bash
PIPELINE_MINERU_FORCE=1
```

## 说明

本工程只保留路线 B。

不包含：

```text
route_c
route_d
agent 实验
```
