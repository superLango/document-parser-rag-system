#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate S5-B2 few-shot expected outputs against the 0Cr13 document."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(ROOT, "validators"))
from validate_s5_b2 import check_b2  # noqa: E402

DOC = os.path.join(REPO, "V2", "data", "b1_183_index", "0Cr13Ni8Mo2Al技术条件", "structure_chunks.json")
EX = os.path.join(ROOT, "s5_b2_supplement", "examples.jsonl")

chunks = json.load(open(DOC, encoding="utf-8"))["chunks"]
for line in open(EX, encoding="utf-8"):
    e = json.loads(line)
    errs = check_b2(e["expected"], chunks)
    print(e["id"], "errors", len(errs), errs[:2])
