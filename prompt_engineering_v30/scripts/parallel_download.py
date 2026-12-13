#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Multi-part parallel downloader for ModelScope shards (resume-friendly)."""
import os
import sys
import time
import threading
import requests
from concurrent.futures import ThreadPoolExecutor

BASE = "https://www.modelscope.cn/models/RadixArk/Qwen4-35B-A3B-NVFP4/resolve/master/"
OUT = sys.argv[3] if len(sys.argv) > 3 else "/home/grainuser/models/Qwen4-35B-A3B-NVFP4"
FILES = ["model-%05d-of-00011.safetensors" % i for i in range(1, 12)]
PARTS = int(sys.argv[1]) if len(sys.argv) > 1 else 4
WORKERS = int(sys.argv[2]) if len(sys.argv) > 2 else 44

os.makedirs(OUT, exist_ok=True)
lock = threading.Lock()
done_bytes = [0]
total_bytes = [0]


def head_size(url):
    r = requests.get(url, headers={"Range": "bytes=0-0"}, stream=True, timeout=30)
    try:
        cr = r.headers.get("Content-Range") or ""
        if "/" in cr:
            return int(cr.split("/")[-1])
        cl = r.headers.get("Content-Length")
        if cl:
            return int(cl)
    finally:
        r.close()
    raise RuntimeError("no size for " + url)


def fetch_part(url, path, start, end):
    have = os.path.getsize(path) if os.path.exists(path) else 0
    expected = end - start + 1
    if have >= expected:
        with lock:
            done_bytes[0] += have
        return
    headers = {"Range": "bytes=%d-%d" % (start + have, end)}
    for attempt in range(5):
        try:
            with requests.get(url, headers=headers, stream=True, timeout=60) as r:
                r.raise_for_status()
                mode = "ab" if have else "wb"
                with open(path, mode) as f:
                    for chunk in r.iter_content(1024 * 256):
                        if chunk:
                            f.write(chunk)
                            with lock:
                                done_bytes[0] += len(chunk)
            return
        except Exception as e:
            time.sleep(3)
    raise RuntimeError("part failed: %s %s" % (path, url))


def progress():
    while True:
        time.sleep(10)
        with lock:
            d, t = done_bytes[0], total_bytes[0]
        print("progress %.1f/%.1f GB (%.1f MB/s)" % (
            d / 1e9, t / 1e9, (d / 1e6) / 10), flush=True)


def main():
    sizes = {}
    for f in FILES:
        sizes[f] = head_size(BASE + f)
    total_bytes[0] = sum(sizes.values())
    print("total %.1f GB, parts=%d workers=%d" % (total_bytes[0] / 1e9, PARTS, WORKERS), flush=True)
    threading.Thread(target=progress, daemon=True).start()
    jobs = []
    for f in FILES:
        url = BASE + f
        size = sizes[f]
        n = PARTS
        step = (size + n - 1) // n
        path = os.path.join(OUT, f)
        if os.path.exists(path) and os.path.getsize(path) == size:
            with lock:
                done_bytes[0] += size
            continue
        parts = []
        for i in range(n):
            s = i * step
            e = min(size - 1, s + step - 1)
            parts.append((s, e, path + ".part%d" % i))
        for s, e, p in parts:
            jobs.append((url, p, s, e))
        # keep mapping for concat
        setattr(main, "concat_" + f, (path, [p for _, _, p in parts]))
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        list(ex.map(lambda j: fetch_part(*j), jobs))
    for f in FILES:
        path = os.path.join(OUT, f)
        parts = getattr(main, "concat_" + f, None)
        if not parts:
            continue
        with open(path, "wb") as out:
            for p in parts[1]:
                with open(p, "rb") as src:
                    while True:
                        b = src.read(1024 * 1024 * 4)
                        if not b:
                            break
                        out.write(b)
                os.remove(p)
        print("assembled", f, os.path.getsize(path), flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
