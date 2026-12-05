# 当前运行路线核对

核对时间：2026-12-05

## 1. 当前前端 15173

容器：

```text
hanson-new-app-web-1
image: hanson-web:local
```

挂载：

```text
/mnt/f/hanson/doc_parse/extract_doc/V2/web/dist
→ /usr/share/nginx/html
```

也就是说当前 15173 实际运行的是：

```text
V2/web
```

不是：

```text
new_app/web
```

实际 bundle：

```text
assets/index-oSkGn6e1.js
sha256 = 5a04f25a1c4fb51535bc0a6f47edafb3c3fe2081b4c6d8abbf8542c6b73a931a
```

以 V2/web 源码重新构建后，bundle 哈希与线上完全一致。

## 2. 前端调用的后端

nginx：

```text
/  → V2 web 静态资源
/v1/* → api-gateway:8000
/api/* → api-gateway:8000
```

容器端口：

```text
web:                80  → 15173
api-gateway:        8000 → 18000
orchestration:      8001 → 18001
recipe-registry:    8005 → 18005
```

api-gateway：

```text
/v1/documents
/v1/runs
/v1/extraction-profiles
/v1/runs/{id}/v2-result
...
  → ORCHESTRATION_URL=http://orchestration:8001
```

## 3. 实际解析路线

orchestration 当前环境：

```text
PIPELINE_URL=http://192.168.188.75:18080
```

因此 15173 的解析链路是：

```text
V2/web
→ nginx
→ api-gateway:8000
→ orchestration:8001
→ 192.168.188.75:18080
→ route B
```

route B：

```text
S1 MinerU
→ S2 结构分块
→ S3 类别
→ S4 证据
→ S5 B1/B2
→ S6 执行
→ S7 聚合
```

不是：

```text
route C
route D
Agent 实验
旧 OCR / GLM 路线
```

## 4. 线上代码核对

api-gateway/orchestration 容器内关键文件哈希
与 `new_app` 当前工作区一致：

```text
services/api_gateway/main.py
services/orchestration/main.py
services/orchestration/config.py
services/orchestration/integration_api.py
services/orchestration/pipeline_v2/runner.py
```

说明当前线上后端代码不是旧版本。

唯一发现的旧配置：

```text
api-gateway 容器里仍有 PIPELINE_URL=192.168.1.35:18080
```

但 api-gateway 代码不读取该变量，实际解析由 orchestration 的
`PIPELINE_URL=192.168.188.75:18080` 决定。

## 5. 为什么页面看起来是旧结果

当前页面显示的是数据库里最近一次运行：

```text
document: MRSS7034.pdf
run_id: 9f36a33947b541e78e962d2d6d105d5b
created_at: 2026-12-05 14:56
status: STRUCTURED_READY
```

这是已有运行结果，不会因为页面刷新自动重跑。

页面本身不是旧前端：

```text
V2/web bundle 与当前源码构建结果完全一致
后端代码与当前工作区一致
```

要得到新结果，需要点击：

```text
重新解析
```

## 6. 解析质量问题的边界

当前 15173 调用的确实是 route B，
但 MRSS7034 的结果是旧运行结果。

解析质量差的原因在 route B 的抽取本身，
不在前端或路线走错。

已知问题：

```text
英文表结构
paired long / test requirement long
英文项目词表映射
材料号上下文继承
```

这些还没有完成通用修复。只重跑当前 route B，不会自动变成好结果。

## 7. 已修正独立工程

之前独立工程误用了：

```text
new_app/web
```

已替换为实际线上前端：

```text
V2/web
```

并加入：

```text
V2/web 的 pdfjs public 资源
V2/web nginx-mime.types
实际 nginx 配置
```

独立工程重建后的前端 bundle 与线上 15173 完全一致：

```text
5a04f25a1c4fb51535bc0a6f47edafb3c3fe2081b4c6d8abbf8542c6b73a931a
```

独立工程后端关键代码也与线上容器一致。

## 8. 结论

```text
15173 的路线是：
V2/web → gateway → orchestration → route B（192.168.188.75:18080）

不是旧前端
不是 route C/D
不是 Agent 路线

页面看到的是数据库里的旧运行结果
解析质量差来自 route B 对英文文档的抽取能力
```
