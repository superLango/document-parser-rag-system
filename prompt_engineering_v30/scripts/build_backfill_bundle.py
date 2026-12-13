# -*- coding: utf-8 -*-
"""Build backfill bundle: slug/{meta.json, final_records.json, input.pdf}."""
import json
import os
import re
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = os.path.join(ROOT, "corpus100")
OUT = os.path.join(CORPUS, "out")
BUNDLE = os.path.join(CORPUS, "backfill_bundle")


def slugify(name, sha):
    s = re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", os.path.splitext(name)[0]).strip("_")
    return (s or "doc")[:60] + "_" + sha[:8]


def main():
    os.makedirs(BUNDLE, exist_ok=True)
    manifest = json.load(open(os.path.join(CORPUS, "manifest.json"), encoding="utf-8"))
    n = 0
    for m in manifest:
        sha = m["sha256"]
        slug = slugify(m["filename"], sha)
        final = os.path.join(OUT, slug, "final_records.json")
        pdf = os.path.join(CORPUS, sha, "input.pdf")
        if not os.path.exists(final) or not os.path.exists(pdf):
            print("skip", slug)
            continue
        d = os.path.join(BUNDLE, slug)
        os.makedirs(d, exist_ok=True)
        json.dump({"sha256": sha, "filename": m["filename"]},
                  open(os.path.join(d, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False)
        shutil.copy2(final, os.path.join(d, "final_records.json"))
        shutil.copy2(pdf, os.path.join(d, "input.pdf"))
        n += 1
    print("bundled", n)


if __name__ == "__main__":
    main()
