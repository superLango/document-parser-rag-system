# S4 类别取证

> 状态：draft v1（2026-12-11）。输入=全文单遍（128K）+ 单个类别；输出=evidence / field_evidence / cross_standard / gaps。
> 规则沿用 `V2/S4_TRAINING_IO_SPEC.md` v0.5，输入侧改为「S3 冻结输出版」。

## 职责

给定文档全文 + 一个类别（来自 S3），选出该类别证据，绑定字段证据，记录跨标准委托与缺口。
不做表计划（B1）、不做公共证据补充（B2）。

## 输入

```json
{
  "doc_meta": {"doc_id": "...", "title": "...", "standard_no": "...", "scope": "..."},
  "category": {"name": "室温拉伸", "aliases": [], "items": ["抗拉强度(Rm)", "..."],
               "units": ["MPa"], "cues": ["室温拉伸", "tensile"], "excludes": []},
  "s3": {"evidence": ["TBL_00016"], "cross_standard": []},
  "chunks": [{"chunk_id": "TBL_00016", "type": "table", "title": "...", "section_path": "3.4", "text": "...", "html": "..."}]
}
```

- `category` 来自 `category_items.json` + `category_cues.json`；
- `s3` 是 S3 冻结输出的提示（可为空），只作先验，不强制采纳；
- `chunks` 是全文（128K 内不分块）。

## 输出

```json
{
  "category": "室温拉伸",
  "status": "ok",
  "evidence": [
    {"chunk_id": "TBL_00016", "kind": "table", "role": "data",
     "items": ["Rm", "Rp0.2"], "used_for_fields": ["项目名称","标准要求","单位"],
     "quote": "表3 检验试样热处理制度及室温力学性能"}
  ],
  "field_evidence": {"材料牌号": [{"chunk_id": "TBL_00010", "quote": "0Cr13Ni8Mo2Al"}]},
  "cross_standard": [{"chunk_id": "SEC_00046", "quote": "应符合 Q/1SM 1004 中 BASCA 态性能要求", "standard": "Q/1SM 1004"}],
  "gaps": ["尺寸厚度"],
  "checks": {"quote_in_source": true, "cs_in_evidence": true, "refs_in_chunks": true, "no_fabricated_values": true}
}
```

## 规则

```text
R1  只从输入 chunks 选；chunk_id 必须存在
R2  数据表/续表/附录表必选；方法/取样/检验条款作 supplement
R3  跨类别数据表不进 evidence，但 field_evidence 可直接指向（refs ⊆ chunks）
R4  引用条款自带参数时 role=data，不因引用外部标准降级
R5  quote ≤120 字，且必须是该块 title/text/html 的原文子串
R6  field_evidence 只写文档实际给出证据的字段；没有的进 gaps
R7  cross_standard 仅当「无本地标准要求 + 明确按/应符合 XXX」；chunk 必须在 evidence 内
R8  status=ok ⇒ evidence 非空；status=not_found ⇒ evidence=[]
R9  证据不足写 gaps，不编造数值/单位/牌号
R10 只输出 JSON；items 优先用 category.items 的规范名
R11 供应状态/交货状态中的热处理状态（退火/正火/固溶+时效/淬火+回火）算热处理制度证据（role=supplement），即使只出现在图框/标题栏/图纸说明里
```

## 选择顺序

1. 先找本类别的数据表（表标题/表头命中 `category.cues` 或 `items`）；
2. 再看表附近的条款（续表说明、试样状态、取样方向、试验温度）；
3. 材料牌号/标准号等来源，优先放 `field_evidence`，不硬塞进 evidence；
4. 跨类别表（如化学成分表）只用于字段证据；
5. 最后检查 gaps：应有而缺的字段。

## 跨标准口径（与 S3 一致）

- 只记「验收要求被委托」，不记方法引用（GB/T 228.1、GB/T 229 等）；
- `standard` 用原文标准号，不补版本；
- `chunk_id` 必须在 `evidence` 内；
- 引用条款带参数时，role 仍是 `data`。

## 校验（validators/validate.py --stage s4）

- chunk 存在、quote 子串、kind/role 枚举、used_for_fields ⊆ 12 字段
- `cross_standard.chunk_id ⊆ evidence`
- `field_evidence.refs ⊆ chunks`
- `status` 与 `evidence` 一致

## 运行

```bash
python scripts/run_s4_one.py --doc <doc_id> --category 室温拉伸 \
  --base-url http://127.0.0.1:9989/v1 --model Qwen4-35B-A3B-FP8 \
  --out out/s4/<doc>/<category>.json
```

## 与 S3/S5 的衔接

```text
S3（冻结）→ 类别列表
S4（本阶段）→ 每类别 evidence/field_evidence/cross_standard/gaps
S5-B1 → 只读 S4 category 文件，生成表计划 + shared_supplements
S5-B2 → 读 common.json + 公共表，补充字段
```
