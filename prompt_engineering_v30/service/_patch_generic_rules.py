# -*- coding: utf-8 -*-
"""Move category-specific guards from B1 code into rules.yaml-driven config."""
import io

B1 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
RULES = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\s5_b1_tableplan\config\rules.yaml"

s = io.open(B1, encoding="utf-8").read()

LOADER = '''_RULES_CACHE = None


def load_rules():
    global _RULES_CACHE
    if _RULES_CACHE is None:
        try:
            import yaml
            _RULES_CACHE = yaml.safe_load(open(os.path.join(
                ROOT, "s5_b1_tableplan", "config", "rules.yaml"), encoding="utf-8")) or {}
        except Exception:
            _RULES_CACHE = {}
    return _RULES_CACHE


def category_rules(category):
    return (load_rules().get("category_requirements") or {}).get(category) or {}


def sanitize(plan, category):'''

assert "def sanitize(plan, category):" in s
s = s.replace("def sanitize(plan, category):", LOADER, 1)

# inspection table: category-declared keep columns
old = '''            if category == "探伤" and not re.search(r"检验项目|取样数量|取样部位|章条|试验方法", _names):'''
new = '''            _keep = category_rules(category).get("inspection_keep") or []
            if _keep and not any(k in _names for k in _keep):'''
assert old in s
s = s.replace(old, new, 1)

# heat table: category-declared
old = '''        if category != "热处理制度" and (t.get("schema") == "heat_treatment_v1" or t.get("heat_treatment")):'''
new = '''        if not category_rules(category).get("heat_table") and (
                t.get("schema") == "heat_treatment_v1" or t.get("heat_treatment")):'''
assert old in s
s = s.replace(old, new, 1)

# temperature group preference
old = '''def fix_temperature_condition(plan, tables, category):
    if not any(k in category for k in ("持久", "蠕变")):
        return 0'''
new = '''def fix_temperature_condition(plan, tables, category):
    pref_group = category_rules(category).get("condition_group_prefer") or ""
    if not pref_group:
        return 0'''
assert old in s
s = s.replace(old, new, 1)
old = '''        pref = [int(c.get("col")) for c in (meta.get("columns_meta") or [])
                if "试验温度" in (c.get("header_path") or "")
                and ("持久" in (c.get("header_path") or "") or "蠕变" in (c.get("header_path") or ""))]'''
new = '''        pref = [int(c.get("col")) for c in (meta.get("columns_meta") or [])
                if "试验温度" in (c.get("header_path") or "")
                and pref_group in (c.get("header_path") or "")]'''
assert old in s
s = s.replace(old, new, 1)

# hardness columns from rules
old = '''    keys = {"布氏硬度": ("HRC", "HRB", "HRA", "洛氏", "IIRC"),
            "洛氏硬度": ("HBW", "HBS", "布氏")}.get(category)
    if not keys:
        return 0'''
new = '''    keys = tuple(category_rules(category).get("columns_deny") or [])
    if not keys:
        return 0'''
assert old in s
s = s.replace(old, new, 1)

io.open(B1, "w", encoding="utf-8", newline="\n").write(s)

r = io.open(RULES, encoding="utf-8").read()
r = r.replace('''  布氏硬度: {take: "HBW 列", need: ["unit=HBW"], forbid: ["HRC/HRB/HRA/洛氏硬度列", "IIRC（OCR 的 HRC）"]}''',
              '''  布氏硬度: {take: "HBW 列", need: ["unit=HBW"], forbid: ["HRC/HRB/HRA/洛氏硬度列", "IIRC（OCR 的 HRC）"],
             columns_deny: ["HRC", "HRB", "HRA", "洛氏", "IIRC"]}''')
r = r.replace('''  洛氏硬度: {take: "HRC/HRB/HRA 列", need: ["unit=HRC|HRB|HRA"], forbid: ["HBW/HBS/布氏硬度列"]}''',
              '''  洛氏硬度: {take: "HRC/HRB/HRA 列", need: ["unit=HRC|HRB|HRA"], forbid: ["HBW/HBS/布氏硬度列"],
             columns_deny: ["HBW", "HBS", "布氏"]}''')
r = r.replace('''    need: ["表头有“试验温度”列时必须映射：逐行变化 → condition_columns；固定 → column_attrs；不得留空",
           "condition_columns 至少包含试验温度列"]''',
              '''    need: ["表头有“试验温度”列时必须映射：逐行变化 → condition_columns；固定 → column_attrs；不得留空",
           "condition_columns 至少包含试验温度列"]
    condition_group_prefer: "持久"''')
r = r.replace('''  蠕变:
    take: "只取蠕变行"
    need: ["condition_columns: 温度/应力/时间"]''',
              '''  蠕变:
    take: "只取蠕变行"
    need: ["condition_columns: 温度/应力/时间"]
    condition_group_prefer: "蠕变"''')
r = r.replace('''  热处理制度:
    take: "按工序拆 heat_records"
    need: ["保温温度/保温时间/冷却介质"]''',
              '''  热处理制度:
    take: "按工序拆 heat_records"
    need: ["保温温度/保温时间/冷却介质"]
    heat_table: true''')
r = r.replace('''  探伤: {take: "超声/磁粉等具体验收值", forbid: ["只写‘逐根100%检验’的泛化行"]}''',
              '''  探伤: {take: "超声/磁粉等具体验收值", forbid: ["只写‘逐根100%检验’的泛化行"],
         inspection_keep: ["检验项目", "取样数量", "取样部位", "章条", "试验方法"]}''')
io.open(RULES, "w", encoding="utf-8", newline="\n").write(r)
print("patched")
