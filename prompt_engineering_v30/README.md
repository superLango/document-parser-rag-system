# prompt_engineering_v30

Route B × Qwen4-35B-A3B（关闭思考）× 128K 上下文的提示词工程目录。
**当前状态：只搭骨架，内容按阶段逐个填充。**

## 阶段边界（以正式路线为准）

| 阶段 | 目录 | 调用次数 | 输入 | 输出 | 状态 |
|---|---|---|---|---|---|
| S1 解析 | `s1_parse/` | 1 次/文档 | PDF / markdown | MinerU `content.json` + md/images | v1（外部 MinerU，规范见 README） |
| S2 块级索引 | `s2_index/` | 1 次/文档 | MinerU `content.json` | `structure_chunks.json`（table html + table_ir） | v1（`build_structure_chunks.py`） |
| S3 类别识别 | `s3_categories/` | 1 次/文档 | 全文 chunks + 类别词表 | categories + evidence 提示 | **v2.0 frozen**（模型输出即最终结果，见 `S3_SUMMARY.md` §11） |
| S4 类别取证 | `s4_evidence/` | 1 次/类别 | 全文 chunks（prefix cache） | evidence / field_evidence / cross_standard / gaps | v1.1 draft（总结见 `S4_SUMMARY.md`） |
| S5-B1 表计划 | `s5_b1_tableplan/` | 1 次/类别 | S4 category 文件 + 候选表；**不读 common.json** | table_plan / clause_plan / table_summary + shared_supplements + unresolved | v1.2 draft（总结见 `S5B1_SUMMARY.md`） |
| S5-B2 条款与支持字段补充 | `s5_b2_supplement/` | 1 次/类别 | 类别 + clauses + requests + method_clauses + support_tables + item_vocab + common | clause_records / supplements / heat_records / gaps | v2.4 draft（总结见 `S5B2_SUMMARY.md`） |
| S6 记录执行 | `scripts/run_s6_min.py` | 0 次（确定性） | B1 plan + B2 supplements | 12 字段记录 | v1（总结见 `S6_SUMMARY.md`） |

> 注意：B2 是**内容补充层**，不是表格结构化。表格结构化由 B1 表计划 + S6 执行器完成。
>
> 模型服务（FP8 / NVFP4 / MTP / DFlash2）的部署、启动命令、基准与对比见 [`MODEL_SERVING.md`](MODEL_SERVING.md)。

## 共享约定

- `_shared/system_preamble.md`：所有阶段共用的系统前缀（角色、输出纪律、禁止事项）。
- `_shared/doc_render.md`：文档渲染规范。**S3/S4/B1 必须逐字节一致**，否则 vLLM prefix cache 失效。
- `registry.yaml`：prompt 版本、模型参数、schema 路径、变更记录。
- 非思考模式：`enable_thinking=false`、`reasoning_effort=off`；抽取任务 `temperature=0`、`top_p=0.8`、`presence_penalty=0`。
- 模型默认：**Qwen4-35B-A3B-NVFP4（DFlash2 服务，`http://127.0.0.1:9989/v1`）**；回退 MTP 用 `9990`。详见 `MODEL_SERVING.md`。
- 输出纪律：只输出 JSON；不编造；证据不足进 `unresolved` / `gaps` / `not_found`。

## 目录

```text
prompt_engineering_v30/
  README.md                 # 本文件
  registry.yaml             # 版本注册表
  MODEL_SERVING.md          # 模型服务：FP8/NVFP4/MTP/DFlash2 部署与对比
  CONVENTIONS.md            # 输出纪律、字段枚举、命名约定
  _shared/
    system_preamble.md
    doc_render.md
  s3_categories/            # README + prompt + schema + examples + eval
  s4_evidence/
  s5_b1_tableplan/
  s5_b2_supplement/
  validators/               # 校验器骨架
  eval/                     # 评测脚本与指标
  scripts/                  # 渲染 / 调模型
```

## 工作方式

1. 每次只处理一个阶段：先补 `README.md` 的规格，再写 `prompt.md`，再定 `schema.json`。
2. 每阶段必须同时产出：prompt、schema、≥2 条 few-shot（`examples.jsonl`）、validator、eval 口径。
3. 改 prompt / schema / few-shot 都要升版本并记录到 `registry.yaml`。
4. 评测通过后才进入下一阶段。

## TODO（按顺序）

- [ ] S3：规格 + prompt + schema + few-shot + validator + eval
- [ ] S4：同上（复用现有 v0.5 规则，输入改为全文单遍）
- [ ] S5-B1：表计划 + shared_supplements 声明
- [ ] S5-B2：内容补充（查找/绑定 + 来源校验）
- [ ] 串 pipeline + prefix cache 压测
