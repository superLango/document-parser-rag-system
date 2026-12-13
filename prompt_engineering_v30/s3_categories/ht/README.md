# HT 词表（hantang）接入说明

> 来源：`HT项目大类，检测项目，方法对照表.xlsx`（7,609 行）
> 生成：`scripts/build_ht_vocab.py`
> 清理报告：`s3_categories/ht/CLEANING_REPORT.md`

## 1. 清理结果

| 指标 | 原始 | 清理后 |
|---|---:|---:|
| 行 | 7,609 | 5,830 采用 |
| 类别（项目大类） | 75 | **34** |
| 检测项目 | 1,000+ | **191** |
| 方法 | 1,000+ | **792** |

```text
处理原则：
  1) 只保留“验收类检测项目”，去掉机加工、金相制样、失效分析、
     外形尺寸、外观质量、厚度、密度、导热、熔点、SEM/XRD/XPS/AFM、
     液压/缠绕/杯突/顶锻/压溃/铆接等非验收/服务类；
  2) 合并同义大类到 paike 类别（如 持久试验→高温光滑持久、
     冲击试验→夏比冲击、平面应变断裂韧度→断裂韧性）；
  3) 硬度按 HB/HR/HV 拆分到 布氏/洛氏/维氏硬度；
  4) 高倍按 非金属夹杂/晶粒度/铁素体/显微组织 拆分；
  5) 项目名归一：抗拉强度(Rm)、规定塑性延伸强度(Rp0.2)、
     断后伸长率(A)、断面收缩率(Z)、冲击吸收能量(KV2/KU2/KW2/KV8)、
     布氏/洛氏/维氏硬度 等；
  6) 去掉“试验温度/试样尺寸/应力/时间/结果评定”等参数行；
  7) 方法号统一格式，去掉“差减法/-/目视”等非标准方法。
```

## 2. 类别清单（34）

```text
低倍、低温拉伸、剪切强度、化学成分、压扁试验、压缩试验、均匀腐蚀、
塔形、夏比冲击、室温拉伸、布氏硬度、应力腐蚀、弯曲、弹性模量、
扩口试验、探伤、断裂韧性、显微组织、晶粒度、晶间腐蚀、气体分析、
泊松比、洛氏硬度、热膨胀、相变点、粉末检测、维氏硬度、蠕变、
裂纹扩展速率、铁素体、非金属夹杂、高倍组织、高温光滑持久、高温拉伸
```

## 3. 方法合理性（线上核对）

已核对常用方法为现行有效版本：

- [GB/T 228.1-2021 金属材料 拉伸试验 第1部分：室温试验方法](https://www.spc.org.cn/basicsearch?standclass=CN&text=GB/T+228&havepdf=2&status=%e5%85%a8%e9%83%a8&modidate=%e5%85%a8%e9%83%a8#1)（现行，2022-07-01 实施）
- [GB/T 2039-2024 金属材料 单轴拉伸蠕变试验方法](https://www.spc.org.cn/basicsearch?standclass=CN&text=GB/T+2039&havepdf=2&status=%e5%85%a8%e9%83%a8&modidate=%e5%85%a8%e9%83%a8#1)（现行，2024-12-01 实施）
- [GB/T 10561-2023 钢中非金属夹杂物含量的测定 标准评级图显微检验法](https://www.spc.org.cn/basicsearch?text=GB/T+10561#1)（现行）
- [GB/T 4334-2020 奥氏体及铁素体-奥氏体（双相）不锈钢晶间腐蚀试验方法](https://webstore.spc.net.cn/bwonline/a0a2f38ec6ea641613e386afc6c93910.html#1)（现行）
- [ASTM E8/E8M-24 金属材料拉伸试验](https://qa-store.astm.org/e0008_e0008m-24.html#1)（现行）
- [ASTM E1019-18 钢铁镍钴合金中碳硫氮氧测定](https://qa-store.astm.org/e1019-18.html#1)（现行）

```text
处理：以上方法保留；已废止/无标准号/纯计算方法（差减法）从词表移除；
      Q/HT 等企业内部标准保留（企业正式使用），但只作为方法名，不参与判定。
```

## 4. 特殊要求匹配

`s5_b1_tableplan/config/category_requirements.json` 已为 HT 类别补齐/复用现有规则：

| HT 类别 | 复用来源 |
|---|---|
| 气体分析 | 化学成分 |
| 低温拉伸、弹性模量、泊松比、压缩试验、剪切强度 | 室温拉伸 |
| 维氏硬度 | 布氏硬度 |
| 压扁试验、扩口试验 | 弯曲 |
| 塔形 | 低倍 |
| 粉末检测 | 非金属夹杂 |
| 裂纹扩展速率 | 断裂韧性 |
| 均匀腐蚀、应力腐蚀 | 晶间腐蚀 |
| 晶间腐蚀、铁素体、热膨胀 | 新增最小规则 |
| 其余同名类别 | 直接沿用现有 rules.yaml |

```text
B1 的 category_rules() 会合并该 overlay；保存后下一次运行生效。
```

## 5. 接入方式

词表文件：

```text
s3_categories/ht/
  category_items.json     # 类别→项目/单位/别名/线索
  category_cues.json      # 类别线索
  paike_vocab.json        # 类别/项目/方法（paike 同构）
```

按 profile 读取（默认 paike）：

```bash
export V30_VOCAB_PROFILE=ht
python scripts/run_s3_one.py --doc <slug> --index <index_root> --out s3.json
python scripts/run_full_pipeline_concurrent.py --doc <slug> --index <index_root> --out <out>
```

生产服务（Windows）：

```powershell
$env:V30_VOCAB_PROFILE = "ht"
.\service\start_pipeline.ps1
```

## 6. 联调结果（GBT 713.7，HT profile）

```text
S3 类别（10）：化学成分、室温拉伸、布氏硬度、洛氏硬度、维氏硬度、
              夏比冲击、弯曲、晶间腐蚀、晶粒度、铁素体
已完成并产出记录：
  室温拉伸 173 条（Rp0.2/Rm/A/Z）
  夏比冲击 28 条
  布氏硬度 74 条、洛氏硬度 72 条、维氏硬度 63 条
说明：项目名使用 HT 规范名（如 规定塑性延伸强度(Rp0.2)、布氏硬度(HBW)）。
```

```text
结论：词表读取、项目归一、特殊要求映射、S6 记录输出均正常。
```
