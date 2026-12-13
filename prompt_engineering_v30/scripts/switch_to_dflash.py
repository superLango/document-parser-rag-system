#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Point all pipeline scripts at the DFlash2 service (DGX02:9988 via tunnel 9989)."""
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(ROOT, "scripts")

REPL = {
    "run_s3_one.py": [('default="http://127.0.0.1:9988/v1"', 'default="http://127.0.0.1:9989/v1"'),
                      ('default="Qwen3.6-35B-A3B-NVFP4"', 'default="Qwen4-35B-A3B-NVFP4"')],
    "run_s3_batch.py": [('default="http://127.0.0.1:9988/v1"', 'default="http://127.0.0.1:9989/v1"'),
                        ('default="Qwen3.6-35B-A3B-NVFP4"', 'default="Qwen4-35B-A3B-NVFP4"')],
    "run_s4_one.py": [('default="Qwen4-35B-A3B-FP8"', 'default="Qwen4-35B-A3B-NVFP4"')],
    "run_s5_b1_one.py": [('default="Qwen4-35B-A3B-FP8"', 'default="Qwen4-35B-A3B-NVFP4"')],
    "run_s5_b2_one.py": [('default="Qwen4-35B-A3B-FP8"', 'default="Qwen4-35B-A3B-NVFP4"')],
    "run_full_pipeline_concurrent.py": [('default="Qwen4-35B-A3B-FP8"', 'default="Qwen4-35B-A3B-NVFP4"')],
    "run_pipeline_0cr13.py": [('MODEL = "Qwen4-35B-A3B-FP8"', 'MODEL = "Qwen4-35B-A3B-NVFP4"')],
    "run_b1_s6_5cases.py": [('MODEL = "Qwen4-35B-A3B-FP8"', 'MODEL = "Qwen4-35B-A3B-NVFP4"')],
    "call_model.py": [('"http://127.0.0.1:8000/v1"', '"http://127.0.0.1:9989/v1"'),
                      ('"qwen4-35b-a3b-fp8"', '"Qwen4-35B-A3B-NVFP4"')],
}

for name, pairs in REPL.items():
    p = os.path.join(S, name)
    s = io.open(p, encoding="utf-8").read()
    for old, new in pairs:
        if old not in s:
            print("MISS", name, old)
            continue
        s = s.replace(old, new)
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)
    print("patched", name)
