#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build s3_categories/category_cues.json.

Merges:
  - paike_vocab.json            : name + aliases
  - paike_category_fields.json  : look_for (项目词表样例) + units
  - cues_overrides.json         : hand-written cues / excludes (confusable pairs)
  - vocab_overrides.json        : categories missing from paike vocab (热处理制度)
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
PROFILE = os.path.join(REPO, "V2", "backend", "services", "orchestration", "data", "v2_profile")
OUT = os.path.join(ROOT, "s3_categories", "category_cues.json")

MAX_LOOKFOR = 3
MAX_CUES = 14
MAX_EXCLUDES = 4


def uniq(xs):
    seen, out = set(), []
    for x in xs:
        x = str(x).strip()
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def short_lookfor(s):
    s = str(s)
    for p in ("关注项目（词表样例）：", "常见单位：", "类别：", "别名："):
        s = s.replace(p, "")
    parts = [x for x in s.split("、") if x.strip()]
    return "、".join(parts[:3])[:60]


def main():
    vocab = json.load(open(os.path.join(PROFILE, "paike_vocab.json"), encoding="utf-8"))["categories"]
    fields = json.load(open(os.path.join(PROFILE, "paike_category_fields.json"), encoding="utf-8"))
    over = json.load(open(os.path.join(ROOT, "s3_categories", "cues_overrides.json"), encoding="utf-8"))
    vover = json.load(open(os.path.join(ROOT, "s3_categories", "vocab_overrides.json"), encoding="utf-8"))

    names = list(vocab) + [n for n in vover.get("add", {}) if n not in vocab]
    out = {}
    for name in names:
        v = vocab.get(name) or {}
        vo = vover.get("add", {}).get(name) or {}
        f = fields.get(name) or {}
        aliases = uniq(list(v.get("aliases") or []) + list(vo.get("aliases") or []) +
                       list(f.get("paike_aliases") or []))
        lookfor = []
        for x in f.get("look_for") or []:
            if str(x).startswith("类别：") or str(x).startswith("别名："):
                continue
            lf = short_lookfor(x)
            if lf:
                lookfor.append(lf)
        lookfor = uniq(lookfor)[:MAX_LOOKFOR]
        o = over.get(name) or {}
        hand = uniq(o.get("cues") or [])
        cues = hand[:MAX_CUES]
        if len(cues) < 5:
            cues = uniq(cues + lookfor)[:MAX_CUES]
        excludes = uniq(o.get("excludes") or [])[:MAX_EXCLUDES]
        out[name] = {"aliases": aliases, "cues": cues, "excludes": excludes,
                     "source": "paike+fields+overrides" if name in vocab else "vocab_override"}

    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("wrote", OUT, "categories", len(out))
    print("with cues", sum(1 for v in out.values() if v["cues"]),
          "with excludes", sum(1 for v in out.values() if v["excludes"]))
    print("chars", len(json.dumps(out, ensure_ascii=False)))
    print("热处理制度 cues:", out["热处理制度"]["cues"])


if __name__ == "__main__":
    main()
